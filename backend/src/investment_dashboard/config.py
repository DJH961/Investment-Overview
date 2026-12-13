"""Application configuration loaded from env vars and optional .env file."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "inv-dashboard"


def _default_db_path() -> Path:
    """Legacy single-file path. Retained for back-compat."""
    return _default_data_dir() / "db.sqlite"


class Settings(BaseSettings):
    """Top-level app settings.

    Storage tier paths (rework v2.0):
      * ``ledger_path`` — accounts, instruments, transactions, target
        allocations. Source of truth; safe to sync to the cloud (with
        encryption — see Phase 4).
      * ``config_path`` — user-overridable display/UX settings
        (``instrument_overrides``, ``app_config``). Small, syncable.
      * ``cache_path`` — derived data (prices, FX, snapshots,
        ``price_cache_metadata``). Local-only by default; cheap to
        rebuild.

    Back-compat: ``db_path`` and the legacy ``INV_DASHBOARD_DB_PATH``
    env var continue to work — they seed a single shared file used by
    all three tiers when individual tier paths aren't set.
    """

    model_config = SettingsConfigDict(
        env_prefix="INV_DASHBOARD_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    db_path: Path = Field(default_factory=_default_db_path)
    ledger_path: Path | None = None
    config_path: Path | None = None
    cache_path: Path | None = None
    host: str = "0.0.0.0"
    port: int = 8080
    #: Seconds the end-of-day job waits after the closing bell before it settles the
    #: closes (the closing auction prints at the bell; the official closes follow).
    eod_grace_seconds: int = 60
    #: Minutes after the bell for one quiet re-pull of the day's closes (0 = off).
    close_repull_minutes: int = 5
    log_level: str = "INFO"

    #: Optional override for where rotating log files are written. When
    #: ``None`` (default) logs land in a ``logs/`` folder beside the active
    #: database file so they're easy to find and share. Set via
    #: ``INV_DASHBOARD_LOG_DIR`` to relocate them.
    log_dir: Path | None = None
    #: Max size of the active ``dashboard.log`` before it rolls over (bytes).
    log_max_bytes: int = 10_000_000
    #: How many rolled-over ``dashboard.log.N.gz`` files to keep (gzip-compressed).
    #: Default budget: 10 MB active + 10 compressed backups (about 1-2 MB each).
    log_backup_count: int = 10
    #: Days of ``warnings.log`` (WARNING and above from every logger) to keep; it
    #: rotates at midnight UTC and old days are gzipped. ``0`` turns the file off.
    warnings_log_retention_days: int = 90
    #: Most bytes ``warnings.log`` takes in one day; a warning storm past it goes
    #: on in ``dashboard.log`` only (one notice line marks the cut). ``0`` = no cap.
    warnings_log_max_bytes_per_day: int = 2_000_000

    #: Encryption passphrase for the ledger/config tiers. Normally
    #: ``None`` (driver fetches it from the OS keyring); set via the
    #: ``INV_DASHBOARD_DB_PASSPHRASE`` env var for CI/test only.
    db_passphrase: str | None = None
    #: When ``True``, the ledger and config tiers are expected to be
    #: SQLCipher-encrypted (``sqlite+pysqlcipher://``). Without the
    #: driver installed, boot fails fast with a clear message.
    encrypt_synced_tiers: bool = False

    #: Optional bearer token guarding every ``/api`` route. When ``None``
    #: the API is unauthenticated (acceptable on a trusted LAN); set it
    #: the moment the server is reachable beyond the LAN (e.g. via a VPN
    #: or reverse proxy). Compared in constant time.
    api_token: str | None = None

    #: Tiingo API token for the secondary-provider fallback (behind yfinance).
    #: Normally ``None`` — resolved from the OS keyring (or the encrypted blob);
    #: set via ``INV_DASHBOARD_TIINGO_TOKEN`` for CI/test only. Never committed.
    tiingo_token: str | None = None

    # --- v6 hosted server ------------------------------------------------
    #: ``True`` on the hosted v6 server: skips desktop-only boot steps (cloud
    #: folder detection, keyring, single-writer lock prompts).
    server_mode: bool = False
    #: A session ends after this many idle minutes ...
    session_idle_minutes: int = 30
    #: ... and at the latest after this many days.
    session_max_age_days: int = 30
    #: ``Secure`` cookie flag; only switch off for plain-http local dev.
    cookie_secure: bool = True
    #: Failed password/passkey logins allowed per client IP per minute.
    login_rate_limit_per_minute: int = 5
    #: WebAuthn relying party: the bare host name (no scheme/port).
    webauthn_rp_id: str = "localhost"
    webauthn_rp_name: str = "Investment Overview"
    #: Exact browser origin passkeys are bound to.
    webauthn_origin: str = "http://localhost:5173"
    #: Built React app (``frontend/dist``); served at ``/`` when set.
    frontend_dist: Path | None = None
    #: Run the market-hours poller / intraday sampler / EOD jobs in-process.
    scheduler_enabled: bool = False
    #: Dev-only CORS origins (production is same-origin: leave empty).
    dev_cors_origins: list[str] = Field(default_factory=list)
    #: Serve ``/docs``, ``/redoc`` and ``/openapi.json``. Always on outside server
    #: mode; in server mode only when this is ``True``.
    expose_api_docs: bool = False
    #: Proxies whose ``X-Forwarded-For``/``-Proto`` headers uvicorn trusts
    #: (comma-separated IPs/CIDRs). Set it to the reverse proxy's network.
    forwarded_allow_ips: str = "127.0.0.1"
    #: Max concurrent connections/tasks uvicorn accepts before answering 503.
    limit_concurrency: int = Field(default=64, ge=4)
    #: Largest request body accepted by default (bytes); larger gets 413.
    max_body_bytes: int = Field(default=64 * 1024, ge=1024)
    #: Largest request body for ``POST /api/imports`` (a file upload).
    max_upload_body_bytes: int = Field(default=11 * 1024 * 1024, ge=1024)
    #: Password checks (argon2, ~64 MiB each) allowed to run at the same time;
    #: further attempts get 503 + ``Retry-After`` instead of queueing.
    login_max_concurrent_verifies: int = Field(default=2, ge=1)
    #: Sensitive actions (passkey add/remove, backup download) need a session
    #: that signed in within this many minutes; otherwise 403 ``reauth_required``.
    fresh_session_minutes: int = Field(default=10, ge=1)

    @field_validator("api_token")
    @classmethod
    def _api_token_strength(cls, v: str | None) -> str | None:
        if v is not None and len(v) < 32:
            raise ValueError("api_token must be at least 32 characters")
        return v

    @field_validator("log_level")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()

    @model_validator(mode="after")
    def _resolve_tier_paths(self) -> Settings:
        # When a tier path isn't set explicitly, fall back to the
        # legacy single-file ``db_path`` so existing installations and
        # tests keep working unchanged.
        if self.ledger_path is None:
            object.__setattr__(self, "ledger_path", self.db_path)
        if self.config_path is None:
            object.__setattr__(self, "config_path", self.db_path)
        if self.cache_path is None:
            object.__setattr__(self, "cache_path", self.db_path)
        return self

    def storage_layout(
        self,
        *,
        config_overrides: dict[str, str] | None = None,
        detect_cloud: bool = True,
    ):
        """Return the cloud-aware :class:`StorageLayout` for this run.

        See :mod:`investment_dashboard.storage.paths` for resolution
        rules. ``Settings`` itself remains the back-compat surface;
        ``boot.apply_resolved_layout()`` mutates the active settings
        instance with the resolved paths before any engine is created.
        """
        from investment_dashboard.storage import resolve_storage_layout  # noqa: PLC0415

        return resolve_storage_layout(config_overrides=config_overrides, detect_cloud=detect_cloud)

    @staticmethod
    def _to_url(path: Path) -> str:
        # In-memory databases are referenced as ``:memory:`` (Pydantic
        # coerces this to a ``Path`` but as_posix() round-trips fine).
        as_str = path.as_posix()
        if as_str == ":memory:":
            return "sqlite:///:memory:"
        return f"sqlite:///{as_str}"

    @property
    def resolved_log_dir(self) -> Path:
        """Directory that holds the rotating log files.

        Uses ``log_dir`` when set, otherwise a ``logs/`` folder beside the
        active database so logs sit next to the data they describe. In-memory
        databases (tests) fall back to the default data dir so nothing is
        written into the working tree.
        """
        if self.log_dir is not None:
            return self.log_dir
        base = self.db_path
        if base.as_posix() == ":memory:":
            return _default_data_dir() / "logs"
        return base.parent / "logs"

    @property
    def log_file_path(self) -> Path:
        """Absolute path of the active (non-rotated) log file."""
        return self.resolved_log_dir / "dashboard.log"

    @property
    def warnings_log_path(self) -> Path:
        """Absolute path of the active ``warnings.log`` (WARNING and above, long kept)."""
        return self.resolved_log_dir / "warnings.log"

    @property
    def db_url(self) -> str:
        """Legacy single-file URL (== ``ledger_url``)."""
        return self._to_url(self.db_path)

    @property
    def ledger_url(self) -> str:
        assert self.ledger_path is not None
        return self._to_url(self.ledger_path)

    @property
    def config_url(self) -> str:
        assert self.config_path is not None
        return self._to_url(self.config_path)

    @property
    def cache_url(self) -> str:
        assert self.cache_path is not None
        return self._to_url(self.cache_path)

    @property
    def is_split_db(self) -> bool:
        """True when at least one tier points at a distinct file."""
        return not (self.ledger_path == self.config_path == self.cache_path)

    @property
    def resolved_snapshot_path(self) -> Path:
        """Where ``inv-dashboard-export-snapshot`` writes by default.

        A ``mobile_snapshot.json`` beside the config tier.
        """
        base = self.config_path if self.config_path is not None else self.db_path
        return base.parent / "mobile_snapshot.json"


#: Values that are never a real secret (``first_install.sh`` uses the same words).
_PLACEHOLDER_SECRETS = frozenset(
    {"changeme", "changeme-too", "change-me", "placeholder", "secret", "password", "example"}
)
#: Shortest acceptable database / backup passphrase in server mode.
MIN_SERVER_PASSPHRASE_LENGTH = 20
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "[::1]"})


class ServerConfigError(RuntimeError):
    """The server-mode configuration is unsafe; the server refuses to start."""


def server_config_checks(
    settings: Settings, env: dict[str, str] | None = None
) -> list[tuple[str, str | None]]:
    """Every server-mode rule as ``(rule, problem)``; ``problem`` is ``None`` when it passes.

    A plain-http loopback origin (``http://localhost`` / ``http://127.0.0.1``)
    is treated as a local dev/test run: cookies and RP ID are not checked
    there, because a browser on any other host could not use such a server.
    Problem texts never contain secret values.
    """
    from urllib.parse import urlsplit  # noqa: PLC0415

    env = dict(os.environ) if env is None else env
    checks: list[tuple[str, str | None]] = []
    origin = urlsplit(settings.webauthn_origin.strip())
    host = (origin.hostname or "").lower()
    local_dev = origin.scheme == "http" and host in _LOOPBACK_HOSTS
    if not local_dev:
        checks.append(
            (
                "webauthn_origin is an https:// origin",
                None
                if origin.scheme == "https" and host
                else "webauthn_origin must be an https:// origin",
            )
        )
        rp_id = settings.webauthn_rp_id.strip().lower()
        rp_ok = not host or host == rp_id or host.endswith("." + rp_id)
        checks.append(
            (
                "webauthn_rp_id matches the origin's host",
                None if rp_ok else "webauthn_rp_id must be the origin's host (or a parent domain)",
            )
        )
        checks.append(
            (
                "cookie_secure is true",
                None if settings.cookie_secure else "cookie_secure must be true",
            )
        )
        checks.append(
            (
                "dev_cors_origins is empty",
                None if not settings.dev_cors_origins else "dev_cors_origins must be empty",
            )
        )
    secrets_to_check = {
        "INV_DASHBOARD_DB_PASSPHRASE": settings.db_passphrase,
        "INV_DASHBOARD_BACKUP_PASSPHRASE": env.get("INV_DASHBOARD_BACKUP_PASSPHRASE"),
    }
    for name, value in secrets_to_check.items():
        problem: str | None = None
        if value:
            if value.strip().lower() in _PLACEHOLDER_SECRETS:
                problem = f"{name} is still a placeholder"
            elif len(value) < MIN_SERVER_PASSPHRASE_LENGTH:
                problem = f"{name} must be at least {MIN_SERVER_PASSPHRASE_LENGTH} characters"
        checks.append(
            (
                f"{name} is not a placeholder and at least "
                f"{MIN_SERVER_PASSPHRASE_LENGTH} characters (if set)",
                problem,
            )
        )
    return checks


def server_config_problems(settings: Settings, env: dict[str, str] | None = None) -> list[str]:
    """Unsafe server-mode settings, as human-readable lines (empty when fine)."""
    return [p for _, p in server_config_checks(settings, env) if p]


def validate_server_config(settings: Settings) -> None:
    """Raise :class:`ServerConfigError` when server mode is configured unsafely."""
    if not settings.server_mode:
        return
    problems = server_config_problems(settings)
    if problems:
        raise ServerConfigError(
            "Refusing to start: unsafe server configuration: " + "; ".join(problems)
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
