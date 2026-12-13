"""Centralized logging configuration.

Logs are written to these sinks so problems are both visible live and
recoverable after the fact:

* ``stderr`` — the familiar console stream while the server runs.
* ``dashboard.log`` under :attr:`Settings.resolved_log_dir` — everything at the
  root level, rotated by size (``log_max_bytes``); rolled-over files are gzipped
  to ``dashboard.log.1.gz`` .. ``.N.gz`` (``log_backup_count``).
* ``warnings.log`` beside it — WARNING and above from *every* logger (module
  loggers outside the activity subjects included), rotated at midnight UTC,
  gzipped and kept ``warnings_log_retention_days`` days, with a per-day size cap.
  Problems stay findable for weeks even when ``dashboard.log`` has turned over.

All sinks share the secret-redacting filter so nothing sensitive is ever
written to disk. The server is one process (``uvicorn.run`` with no workers),
so the stdlib rotating handlers are safe; CLI tools only open the activity files.

A third, non-file handler (:class:`_RuntimeStatusHandler`) mirrors every
``WARNING``/``ERROR`` record into
:mod:`investment_dashboard.services.runtime_status`, so any logged problem also
surfaces in the browser (a toast plus the Data Health page) — vital now that the
app runs with no console window to watch.
"""

from __future__ import annotations

import gzip
import logging
import os
import re
import shutil
import sys
from logging.handlers import BaseRotatingHandler, RotatingFileHandler, TimedRotatingFileHandler
from pathlib import Path

from investment_dashboard.config import Settings, get_settings
from investment_dashboard.redaction import SecretRedactingFilter, register_secrets

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s — %(message)s"
_DATEFMT = "%Y-%m-%d %H:%M:%S"


class _RuntimeStatusHandler(logging.Handler):
    """Funnel ``WARNING``/``ERROR`` log records into the in-app error tracker.

    The app runs with no console window, so anything that only reaches the log
    used to be invisible. Mirroring every warning/error into
    :mod:`investment_dashboard.services.runtime_status` makes *all* of them show
    up in the browser (a toast plus the Data Health page), not just the two
    hand-wired background tasks that called ``record_error`` directly.

    A record can opt out by setting ``extra={"runtime_status_skip": True}`` (used
    by callers that record into the tracker themselves, to avoid double entries),
    and can override the displayed label with ``extra={"runtime_status_source"}``.
    """

    def emit(self, record: logging.LogRecord) -> None:
        if getattr(record, "runtime_status_skip", False):
            return
        # Defer the import so this module stays importable very early in boot and
        # to avoid any import cycle through the services package.
        try:
            from investment_dashboard.services import runtime_status  # noqa: PLC0415

            source = getattr(record, "runtime_status_source", None) or record.name
            severity = (
                runtime_status.SEVERITY_WARNING
                if record.levelno < logging.ERROR
                else runtime_status.SEVERITY_ERROR
            )
            runtime_status.record_error(str(source), record.getMessage(), severity=severity)
        except Exception:  # pragma: no cover - logging must never crash callers
            self.handleError(record)


def gzip_namer(name: str) -> str:
    """Rotated files get a ``.gz`` suffix (``dashboard.log.1.gz``)."""
    return name + ".gz"


def gzip_rotator(source: str, dest: str) -> None:
    """Compress the just-closed log file into ``dest`` and remove it.

    Text logs shrink about 8-10x. A failure (disk full) leaves ``source`` in
    place; the handler reports it through ``handleError`` and keeps logging.
    """
    with open(source, "rb") as f_in, gzip.open(dest, "wb", compresslevel=6) as f_out:
        shutil.copyfileobj(f_in, f_out)
    os.remove(source)


def _use_gzip(handler: BaseRotatingHandler) -> None:
    handler.namer = gzip_namer
    handler.rotator = gzip_rotator


_LEGACY_BACKUP_RE = re.compile(r"^dashboard\.log\.(\d+)$")


def _compress_legacy_backups(log_file: Path, backup_count: int) -> None:
    """Gzip plain ``dashboard.log.N`` files left by releases before 7.5.1.

    Their names would never rotate again once the handler writes ``.N.gz``, so
    they are compressed in place (same number, same meaning: 1 is the newest) or
    removed when beyond ``backup_count``. Best effort; never blocks boot.
    """
    try:
        names = os.listdir(log_file.parent)
    except OSError:
        return
    for name in names:
        m = _LEGACY_BACKUP_RE.match(name)
        if not m:
            continue
        plain = log_file.parent / name
        try:
            if int(m.group(1)) > backup_count or (log_file.parent / f"{name}.gz").exists():
                plain.unlink()
            else:
                gzip_rotator(str(plain), str(log_file.parent / f"{name}.gz"))
        except OSError:
            continue


def _build_file_handler(
    settings: Settings, formatter: logging.Formatter, redactor: logging.Filter
) -> RotatingFileHandler | None:
    """Best-effort rotating file handler; returns ``None`` if it can't open.

    File logging must never stop the app from booting — a read-only data dir or
    a locked file falls back to console-only logging instead of crashing.
    """
    try:
        log_dir = settings.resolved_log_dir
        log_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            settings.log_file_path,
            maxBytes=settings.log_max_bytes,
            backupCount=settings.log_backup_count,
            encoding="utf-8",
            delay=True,
        )
    except OSError:
        return None
    _use_gzip(handler)
    _compress_legacy_backups(settings.log_file_path, settings.log_backup_count)
    handler.setFormatter(formatter)
    handler.addFilter(redactor)
    return handler


class DailyCappedFileHandler(TimedRotatingFileHandler):
    """Rotates at midnight UTC and writes at most ``max_bytes_per_day`` per day.

    Past the cap it writes one notice line and drops further records until the
    next rotation, so a warning storm cannot fill the disk; every record still
    reaches ``dashboard.log`` through its own handler.
    """

    def __init__(self, filename: Path, *, retention_days: int, max_bytes_per_day: int) -> None:
        super().__init__(
            filename,
            when="midnight",
            backupCount=retention_days,
            encoding="utf-8",
            delay=True,
            utc=True,
        )
        self.max_bytes_per_day = max_bytes_per_day
        self._capped = False

    def doRollover(self) -> None:  # noqa: N802 - stdlib name
        super().doRollover()
        self._capped = False

    def _size(self) -> int:
        try:
            return os.path.getsize(self.baseFilename)
        except OSError:
            return 0

    def emit(self, record: logging.LogRecord) -> None:
        try:
            if self.shouldRollover(record):
                self.doRollover()
            if self.max_bytes_per_day > 0 and self._size() >= self.max_bytes_per_day:
                if not self._capped:
                    self._capped = True
                    notice = logging.LogRecord(
                        __name__,
                        logging.WARNING,
                        __file__,
                        0,
                        "warnings.log reached its daily cap of %d bytes; further "
                        "warnings today are only in dashboard.log",
                        (self.max_bytes_per_day,),
                        None,
                    )
                    logging.FileHandler.emit(self, notice)
                return
            logging.FileHandler.emit(self, record)
        except Exception:
            self.handleError(record)


def _build_warnings_handler(
    settings: Settings, formatter: logging.Formatter, redactor: logging.Filter
) -> DailyCappedFileHandler | None:
    """``warnings.log``: WARNING+ from every logger, kept long. ``None`` when off."""
    if settings.warnings_log_retention_days <= 0:
        return None
    try:
        settings.resolved_log_dir.mkdir(parents=True, exist_ok=True)
        handler = DailyCappedFileHandler(
            settings.warnings_log_path,
            retention_days=settings.warnings_log_retention_days,
            max_bytes_per_day=settings.warnings_log_max_bytes_per_day,
        )
    except OSError:
        return None
    _use_gzip(handler)
    handler.setLevel(logging.WARNING)
    handler.setFormatter(formatter)
    handler.addFilter(redactor)
    return handler


#: Third-party loggers that are harmless but noisy, and the level they are held at.
#: ``bs4.dammit`` (BeautifulSoup inside yfinance) warns "Some characters could not
#: be decoded" whenever Yahoo serves a page with odd encoding.
_QUIET_LOGGERS: dict[str, int] = {
    "bs4": logging.ERROR,
    "bs4.dammit": logging.ERROR,
    "charset_normalizer": logging.WARNING,
    # HTTP client internals (connection, TLS, header and body-chunk DEBUG lines for
    # every provider call) filled dashboard.log whenever the log level was DEBUG
    # (the Settings log-level switch is persisted), rotating the file at 2 MB every
    # 3-4 days and pushing out the real warnings. Nothing relies on them: the
    # provider traffic the owner needs is narrated by ``adapters.pull_log`` and
    # ``provider_status`` (symbols, provider, outcome) in market_data.log, and these
    # loggers are not routed into any activity file. httpx's INFO "HTTP Request:"
    # line is dropped too, it repeated what the pull log already says per call.
    "httpcore": logging.WARNING,
    "httpx": logging.WARNING,
    "urllib3": logging.WARNING,
    "hpack": logging.WARNING,
}


def quiet_third_party_loggers() -> None:
    """Hold known-noisy third-party loggers at a higher level."""
    for name, level in _QUIET_LOGGERS.items():
        logging.getLogger(name).setLevel(level)


def configure_logging() -> None:
    settings = get_settings()
    root = logging.getLogger()
    if root.handlers:
        return
    formatter = logging.Formatter(fmt=_FORMAT, datefmt=_DATEFMT)
    # Defence-in-depth: scrub secret-shaped strings from every record so an
    # accidental ``log.exception(resp.text)`` can't leak a credential — to the
    # console *or* the on-disk log file.
    redactor = SecretRedactingFilter()
    register_secrets(
        settings.db_passphrase,
        settings.api_token,
        settings.tiingo_token,
        os.environ.get("INV_DASHBOARD_BACKUP_PASSPHRASE"),
    )

    stream_handler = logging.StreamHandler(stream=sys.stderr)
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(redactor)
    root.addHandler(stream_handler)

    file_handler = _build_file_handler(settings, formatter, redactor)
    if file_handler is not None:
        root.addHandler(file_handler)

    warnings_handler = _build_warnings_handler(settings, formatter, redactor)
    if warnings_handler is not None:
        root.addHandler(warnings_handler)

    # Mirror warnings/errors into the in-app tracker so they surface in the
    # browser (toast + Data Health), not just on disk. It only needs the
    # redactor — it stores messages, not formatted lines — and is capped at
    # WARNING so routine info/debug chatter never toasts.
    status_handler = _RuntimeStatusHandler(level=logging.WARNING)
    status_handler.addFilter(redactor)
    root.addHandler(status_handler)

    root.setLevel(settings.log_level)
    quiet_third_party_loggers()

    # Per-subject activity files (auth, market data, imports, ...), kept 90 days.
    from investment_dashboard.activity_log import configure_activity_logs  # noqa: PLC0415

    configure_activity_logs(settings.resolved_log_dir)

    if file_handler is not None:
        logging.getLogger(__name__).info("Logging to %s", settings.log_file_path)
    else:
        logging.getLogger(__name__).warning(
            "File logging unavailable (could not open %s); logging to console only.",
            settings.log_file_path,
        )
