"""Short-lived in-memory cache for the expensive read endpoints.

Every Overview, graph, holdings or periods request used to recompute from the
database (100 ms to several seconds on the encrypted server DB). Most of the
time nothing changed in between: the owner flips between pages and graph
ranges. This keeps the last result per endpoint + parameters for at most
:data:`TTL_SECONDS` and drops **everything** the moment data may have changed:

* any live event (price tick, FX update, end-of-day refresh, graph reload),
  via :func:`investment_dashboard.services.live_bus.LiveBus.publish`;
* any successful write request (``api/app.py`` middleware).

The decorator wraps the endpoint function itself, so FastAPI has already run
the router's ``require_auth`` dependency before a cached value is returned:
the cache never answers an unauthenticated request. Only plain parameter
values (``ccy``, ``range_key``, ``group_by``...) form the key; injected objects
such as the DB session are ignored.
"""

from __future__ import annotations

import contextvars
import functools
import hashlib
import logging
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

#: Upper bound on how old a cached answer can be, even without any event.
TTL_SECONDS = 60.0
#: Entries kept (LRU); a few KB to ~60 KB each.
MAX_ENTRIES = 64

#: What a cached answer can depend on. Each has its own generation counter.
LEDGER = "ledger"
PRICES = "prices"
FX = "fx"
ALL_DEPS: tuple[str, ...] = (LEDGER, PRICES, FX)
#: The Daily Brief's own key (the acknowledgement marker). Not in ``ALL_DEPS``: only
#: ``POST /brief/ack`` bumps it, so a general ``invalidate()`` does not need to.
BRIEF = "brief"

_lock = threading.Lock()
#: key -> (generations of the dependencies it read, expiry, value)
_entries: OrderedDict[tuple[Any, ...], tuple[tuple[tuple[str, int], ...], float, Any]] = (
    OrderedDict()
)
#: Per-dependency generation; bumped by :func:`invalidate`. An answer computed
#: across a bump of a dependency it reads is not stored.
_gens: dict[str, int] = dict.fromkeys((*ALL_DEPS, BRIEF), 0)
#: (key, generations) -> Event set when the thread computing it finished (single flight).
_inflight: dict[tuple[Any, ...], threading.Event] = {}
#: Keys a client request read (computed or hit) since they were stored. A warm-up
#: computes without marking, so a read nobody looks at is not re-warmed forever.
_touched: set[tuple[Any, ...]] = set()
#: Client-read keys an :func:`invalidate` dropped since the last :func:`warm`.
_cleared: set[tuple[Any, ...]] = set()
#: Set while :func:`warm` runs a warmer: collects the cache keys it reads.
_warming: contextvars.ContextVar[set[tuple[Any, ...]] | None] = contextvars.ContextVar(
    "read_cache_warming", default=None
)
#: Longest a waiter sits behind another thread's computation before computing itself.
_WAIT_SECONDS = 30.0
_KEYABLE = (str, int, float, bool, Decimal, Enum, type(None))


def invalidate(*deps: str) -> None:
    """Forget cached answers that read any of ``deps`` (default: every dependency).

    Writes bump ``LEDGER``; a live tick bumps ``PRICES`` and ``FX`` only, so an
    answer that declared it reads just the ledger survives it.
    """
    targets = deps or ALL_DEPS
    with _lock:
        for dep in targets:
            _gens[dep] += 1
        for key in [
            k for k, (snap, _, _) in _entries.items() if any(d in targets for d, _ in snap)
        ]:
            del _entries[key]
            if key in _touched:
                _touched.discard(key)
                _cleared.add(key)


#: Events that never change a cached read (restart notices).
_NEUTRAL_EVENTS = frozenset({"server"})
#: Settings no server read depends on (every /both route answers both currencies;
#: the theme and chart scaling preference are client-only). Switching them must not throw the cache away.
PRESENTATION_SETTINGS = frozenset(
    {
        "display_currency",
        "theme",
        "display.holding_chart_cost_scale",
        "display.market_chip_countdown",
        "display.market_sessions",
    }
)


def invalidate_for_event(
    event_type: str,
    *,
    unchanged: bool = False,
    status: str | None = None,
    keys: frozenset[str] | None = None,
) -> None:
    """Bump what a live event of ``event_type`` changed (see ``live_bus``).

    ``unchanged`` (a tick / FX check that found nothing new) bumps nothing. A
    ``job`` event bumps only when the job finished (its writes are done then). A
    ``settings`` event whose ``keys`` are all presentation-only bumps nothing.
    """
    if unchanged or event_type in _NEUTRAL_EVENTS:
        return
    if event_type == "settings" and keys is not None and keys <= PRESENTATION_SETTINGS:
        return
    if event_type == "job":
        if status in ("succeeded", "failed"):
            invalidate()
        return
    if event_type == "tick":
        invalidate(PRICES, FX)
    elif event_type == "fx":
        invalidate(FX)
    elif event_type == "graphs":
        invalidate(PRICES)
    else:  # refresh*, settings, job, unknown: be conservative (freshness caption etc.)
        invalidate()


def _store(
    key: tuple[Any, ...],
    snap: tuple[tuple[str, int], ...],
    expires: float,
    value: Any,
    *,
    by_client: bool,
) -> None:
    """Keep one computed answer (caller holds ``_lock``); evict past :data:`MAX_ENTRIES`."""
    _entries[key] = (snap, expires, value)
    _entries.move_to_end(key)
    if by_client:
        _touched.add(key)
    else:
        _touched.discard(key)
    while len(_entries) > MAX_ENTRIES:
        evicted, _ = _entries.popitem(last=False)
        _touched.discard(evicted)


def cached_read[**P, R](
    fn: Callable[P, R] | None = None, *, deps: tuple[str, ...] = ALL_DEPS
) -> Any:
    """Cache ``fn``'s result per call parameters until a dependency bump or the TTL.

    ``deps`` names what the answer reads (default: all); use it bare
    (``@cached_read``) or as ``@cached_read(deps=(LEDGER,))``.
    """
    if fn is None:
        return functools.partial(cached_read, deps=deps)
    name = f"{fn.__module__}.{fn.__qualname__}"
    func = fn

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        key = (name, *sorted((k, v) for k, v in kwargs.items() if isinstance(v, _KEYABLE)))
        warming = _warming.get()
        if warming is not None:
            warming.add(key)
        while True:
            now = time.monotonic()
            with _lock:
                snap = tuple((d, _gens[d]) for d in deps)
                hit = _entries.get(key)
                if hit is not None and hit[0] == snap and hit[1] > now:
                    _entries.move_to_end(key)
                    if warming is None:
                        _touched.add(key)
                    return hit[2]  # type: ignore[no-any-return]
                flight = (key, snap)
                pending = _inflight.get(flight)
                if pending is None:
                    _inflight[flight] = done = threading.Event()
            if pending is None:
                break
            # Single flight: another thread computes this key at this generation.
            pending.wait(timeout=_WAIT_SECONDS)
            with _lock:
                if _inflight.get(flight) is pending:  # stuck: stop waiting, compute
                    pending = None
            if pending is None:
                done = threading.Event()
                break
        try:
            value = func(*args, **kwargs)
            with _lock:
                # Something it reads changed while computing: don't store a stale answer.
                if snap == tuple((d, _gens[d]) for d in deps):
                    _store(key, snap, now + TTL_SECONDS, value, by_client=warming is None)
            return value
        finally:
            with _lock:
                if _inflight.get(flight) is done:
                    del _inflight[flight]
            done.set()

    return wrapper


_warmers: list[Callable[[Any], None]] = []
#: The cache keys each warmer read the last time it ran.
_warmer_keys: dict[Callable[[Any], None], frozenset[tuple[Any, ...]]] = {}


def register_warmer(fn: Callable[[Any], None]) -> None:
    """Register ``fn(session)`` to pre-compute a read after a tick (see :func:`warm`)."""
    if fn not in _warmers:
        _warmers.append(fn)


def _due_warmers() -> list[Callable[[Any], None]]:
    """The warmers whose reads a client used and the last invalidation dropped.

    A warmer that never ran yet always runs (that is how its keys are learnt).
    Takes the dropped set, so the next warm-up starts from a clean slate.
    """
    with _lock:
        cleared = set(_cleared)
        _cleared.clear()
    return [
        fn
        for fn in _warmers
        if (learnt := _warmer_keys.get(fn)) is None or not learnt.isdisjoint(cleared)
    ]


def warm() -> None:
    """Compute the registered reads sequentially on one session; never raises.

    Each warmer calls the same cached function the API route uses, so the cache keys
    match. Only the reads the last invalidation actually dropped, and that a client
    had read, are recomputed: a page nobody has open is not rebuilt every minute.
    A failure is logged and the next warmer still runs.
    """
    if not _warmers:
        return
    started = time.perf_counter()
    due = _due_warmers()
    if not due:
        return
    try:
        from investment_dashboard.db import ledger_session_scope  # noqa: PLC0415

        with ledger_session_scope() as session:
            for fn in due:
                keys: set[tuple[Any, ...]] = set()
                token = _warming.set(keys)
                try:
                    fn(session)
                except Exception:
                    log.warning("read cache warmer %s failed", fn, exc_info=True)
                finally:
                    _warming.reset(token)
                    if keys:
                        _warmer_keys[fn] = frozenset(keys)
                    else:  # it failed before reading anything: try it again next time
                        _warmer_keys.pop(fn, None)
    except Exception:
        log.warning("read cache warm-up failed", exc_info=True)
    log.debug(
        "read cache warmed %d/%d read(s) in %.2fs",
        len(due),
        len(_warmers),
        time.perf_counter() - started,
    )


#: Changes on every process start so a restarted server (generations back at 0)
#: never matches an ETag a client got from the previous process.
_BOOT_NONCE = secrets.token_hex(4)


def boot_id() -> str:
    """This process's boot id (``GET /api/live``; a new value means a restart)."""
    return _BOOT_NONCE


def generations(deps: tuple[str, ...] = ALL_DEPS) -> tuple[tuple[str, int], ...]:
    """Current generation counters of ``deps``."""
    with _lock:
        return tuple((d, _gens[d]) for d in deps)


def time_component(now: float | None = None) -> str:
    """Coarse clock part of an ETag: exchange date, market state, TTL bucket.

    The payloads carry time-dependent wording ("live", "today", ``as_of``), so a
    ``304`` must never outlive the server-side TTL even when no generation moved.
    """
    from investment_dashboard.domain import market_hours  # noqa: PLC0415
    from investment_dashboard.services import live_bus  # noqa: PLC0415

    wall = datetime.now(UTC) if now is None else datetime.fromtimestamp(now, UTC)
    bucket = int(wall.timestamp() // TTL_SECONDS)
    return f"{market_hours.exchange_today(wall).isoformat()}/{live_bus.market_state(wall)}/{bucket}"


# --- Side effects that must wait for the commit (B-001) -----------------------


class DeferredEffects(list[Callable[[], None]]):
    """Live-event publishes (and their cache bumps) held back until the commit."""

    def __init__(self) -> None:
        super().__init__()
        self.open = True


_deferral: contextvars.ContextVar[DeferredEffects | None] = contextvars.ContextVar(
    "read_cache_deferral", default=None
)


def begin_deferral() -> tuple[DeferredEffects, contextvars.Token[DeferredEffects | None]]:
    """Start collecting effects for this request (the write middleware calls this)."""
    effects = DeferredEffects()
    return effects, _deferral.set(effects)


def end_deferral(token: contextvars.Token[DeferredEffects | None]) -> None:
    _deferral.reset(token)


def current_deferral() -> DeferredEffects | None:
    """The request's collector, or ``None`` outside a write request."""
    return _deferral.get()


def defer(fn: Callable[[], None]) -> bool:
    """Hold ``fn`` until the request's commit; ``False`` means: run it now."""
    effects = _deferral.get()
    if effects is None or not effects.open:
        return False
    effects.append(fn)
    return True


def fire(effects: DeferredEffects) -> None:
    """Run the collected effects once (after a successful commit)."""
    pending = list(effects)
    effects.clear()
    effects.open = False  # anything published later in this request goes out at once
    for fn in pending:
        try:
            fn()
        except Exception:
            log.warning("deferred live effect failed", exc_info=True)


def discard(effects: DeferredEffects) -> None:
    """Drop the collected effects (the write did not commit)."""
    effects.clear()


def _on_after_commit(session: Session) -> None:
    effects = session.info.get("after_commit")
    if isinstance(effects, DeferredEffects):
        fire(effects)


def _on_after_rollback(session: Session) -> None:
    effects = session.info.get("after_commit")
    if isinstance(effects, DeferredEffects):
        discard(effects)


event.listen(Session, "after_commit", _on_after_commit)
event.listen(Session, "after_rollback", _on_after_rollback)


def conditional_both[**P, R](route: str, *, deps: tuple[str, ...] = ALL_DEPS) -> Any:
    """Weak-ETag conditional GET for the ``/both`` routes.

    The ETag is built from the route name, its plain parameters and the generations
    of ``deps``. On a matching ``If-None-Match`` the wrapper answers 304 **without**
    calling the endpoint. The endpoint must take ``request: Request`` and
    ``response: Response`` (so the ETag header is set on a fresh answer); put this
    decorator outside :func:`cached_read`.
    """

    def decorate(func: Callable[P, R]) -> Callable[P, Any]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> Any:
            from fastapi import Response  # noqa: PLC0415

            request = kwargs["request"]
            plain = sorted((k, str(v)) for k, v in kwargs.items() if isinstance(v, _KEYABLE))
            gens = ",".join(f"{d}={g}" for d, g in generations(deps))
            digest = hashlib.sha1(
                f"{_BOOT_NONCE}|{route}|{plain}|{gens}|{time_component()}".encode(),
                usedforsecurity=False,
            ).hexdigest()[:20]
            etag = f'W/"{digest}"'
            sent = request.headers.get("if-none-match", "")  # type: ignore[attr-defined]
            candidates = {c.strip() for c in sent.split(",")}
            if etag in candidates or "*" in candidates:
                return Response(status_code=304, headers={"ETag": etag})
            value = func(*args, **kwargs)
            kwargs["response"].headers["ETag"] = etag  # type: ignore[attr-defined]
            return value

        return wrapper

    return decorate


def size() -> int:
    """Number of cached answers (tests, diagnostics)."""
    with _lock:
        return len(_entries)
