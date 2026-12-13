"""Long log memory: gzipped dashboard.log rotation and the 90-day warnings.log."""

from __future__ import annotations

import gzip
import logging
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from investment_dashboard import logging as app_logging
from investment_dashboard.config import Settings
from investment_dashboard.logging import DailyCappedFileHandler
from investment_dashboard.services import log_view_service


@pytest.fixture
def _clean_root_logger() -> Iterator[None]:
    root = logging.getLogger()
    saved_handlers = root.handlers[:]
    saved_level = root.level
    root.handlers.clear()
    try:
        yield
    finally:
        for handler in root.handlers[:]:
            handler.close()
        root.handlers = saved_handlers
        root.setLevel(saved_level)


def _flush() -> None:
    for handler in logging.getLogger().handlers:
        handler.flush()


def _configure(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    monkeypatch.setattr(app_logging, "get_settings", lambda: settings)
    logging.getLogger().handlers.clear()
    app_logging.configure_logging()


def test_defaults_keep_a_long_bounded_log() -> None:
    settings = Settings()
    assert settings.log_max_bytes == 10_000_000
    assert settings.log_backup_count == 10
    assert settings.warnings_log_retention_days == 90
    assert settings.warnings_log_max_bytes_per_day == 2_000_000


@pytest.mark.usefixtures("_clean_root_logger")
def test_warnings_log_takes_warning_and_up_from_every_logger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(db_path=tmp_path / "db.sqlite", log_level="DEBUG")
    _configure(monkeypatch, settings)

    # A module logger that is in no activity subject: before 7.5.1 its lines
    # lived only in dashboard.log, which turns over in days.
    other = logging.getLogger("investment_dashboard.services.some_unrouted_module")
    other.debug("debug chatter")
    other.info("routine info")
    other.warning("quote looks stale")
    other.error("snapshot failed")
    _flush()

    warnings = settings.warnings_log_path.read_text(encoding="utf-8")
    assert "quote looks stale" in warnings
    assert "snapshot failed" in warnings
    assert "routine info" not in warnings
    assert "debug chatter" not in warnings
    main = settings.log_file_path.read_text(encoding="utf-8")
    assert "routine info" in main
    assert "quote looks stale" in main


@pytest.mark.usefixtures("_clean_root_logger")
def test_warnings_log_redacts_secrets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(db_path=tmp_path / "db.sqlite")
    _configure(monkeypatch, settings)
    logging.getLogger("x").warning("token ghp_%s", "A" * 30)
    _flush()
    assert "ghp_" not in settings.warnings_log_path.read_text(encoding="utf-8")


@pytest.mark.usefixtures("_clean_root_logger")
def test_warnings_log_can_be_turned_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(db_path=tmp_path / "db.sqlite", warnings_log_retention_days=0)
    _configure(monkeypatch, settings)
    logging.getLogger("x").warning("only in the main log")
    _flush()
    assert not settings.warnings_log_path.exists()
    assert not any(isinstance(h, DailyCappedFileHandler) for h in logging.getLogger().handlers)


@pytest.mark.usefixtures("_clean_root_logger")
def test_dashboard_log_rotations_are_gzipped_and_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(
        db_path=tmp_path / "db.sqlite", log_level="INFO", log_max_bytes=2_000, log_backup_count=3
    )
    _configure(monkeypatch, settings)
    log = logging.getLogger("investment_dashboard.test")
    for i in range(200):
        log.info("line %04d %s", i, "x" * 40)
    _flush()

    folder = settings.resolved_log_dir
    names = sorted(p.name for p in folder.iterdir() if p.name.startswith("dashboard.log"))
    assert names == [
        "dashboard.log",
        "dashboard.log.1.gz",
        "dashboard.log.2.gz",
        "dashboard.log.3.gz",
    ]
    newest = gzip.decompress((folder / "dashboard.log.1.gz").read_bytes()).decode("utf-8")
    assert "line 0" in newest
    # The newest backup ends where the active file starts.
    first_active = settings.log_file_path.read_text(encoding="utf-8").splitlines()[0]
    last_backup = newest.splitlines()[-1]
    assert int(last_backup.split("line ")[1][:4]) + 1 == int(first_active.split("line ")[1][:4])


@pytest.mark.usefixtures("_clean_root_logger")
def test_plain_backups_from_older_releases_are_compressed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(db_path=tmp_path / "db.sqlite", log_backup_count=3)
    folder = settings.resolved_log_dir
    folder.mkdir(parents=True)
    (folder / "dashboard.log.1").write_bytes(b"old newest\n")
    (folder / "dashboard.log.5").write_text("beyond the count\n", encoding="utf-8")
    _configure(monkeypatch, settings)

    assert not (folder / "dashboard.log.1").exists()
    assert not (folder / "dashboard.log.5").exists()
    assert not (folder / "dashboard.log.5.gz").exists()
    assert gzip.decompress((folder / "dashboard.log.1.gz").read_bytes()) == b"old newest\n"


def _record(msg: str) -> logging.LogRecord:
    return logging.LogRecord("t", logging.WARNING, __file__, 1, msg, None, None)


def test_daily_cap_drops_a_storm_with_one_notice(tmp_path: Path) -> None:
    handler = DailyCappedFileHandler(
        tmp_path / "warnings.log", retention_days=90, max_bytes_per_day=500
    )
    try:
        for i in range(100):
            handler.emit(_record(f"storm {i:03d} " + "y" * 40))
    finally:
        handler.close()
    text = (tmp_path / "warnings.log").read_text(encoding="utf-8")
    assert len(text.encode("utf-8")) < 500 + 200
    assert text.count("reached its daily cap") == 1
    assert "storm 099" not in text


def test_daily_rotation_gzips_and_keeps_retention_days(tmp_path: Path) -> None:
    path = tmp_path / "warnings.log"
    for day in ("2020-01-01", "2020-01-02"):
        (tmp_path / f"warnings.log.{day}.gz").write_bytes(gzip.compress(b"old\n"))
    handler = DailyCappedFileHandler(path, retention_days=2, max_bytes_per_day=300)
    app_logging._use_gzip(handler)
    try:
        for i in range(20):
            handler.emit(_record(f"before midnight {i} " + "z" * 30))  # hits the cap
        handler.rolloverAt = int(time.time()) - 1  # midnight has passed
        handler.emit(_record("after midnight"))
    finally:
        handler.close()

    rotated = sorted(p.name for p in tmp_path.iterdir() if p.name != "warnings.log")
    assert len(rotated) == 2  # the oldest day was deleted
    assert "warnings.log.2020-01-01.gz" not in rotated
    assert "warnings.log.2020-01-02.gz" in rotated
    yesterday = next(p for p in rotated if "2020-" not in p)
    assert yesterday.endswith(".gz")
    assert b"before midnight 0" in gzip.decompress((tmp_path / yesterday).read_bytes())
    # A new day starts uncapped.
    assert "after midnight" in path.read_text(encoding="utf-8")


def _line(ts: str, level: str, msg: str) -> str:
    return f"2026-12-{ts} {level:<7} investment_dashboard.x — {msg}\n"


def test_log_view_reads_warnings_and_continues_into_gzipped_rotation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(db_path=tmp_path / "db.sqlite")
    monkeypatch.setattr(log_view_service, "get_settings", lambda: settings)
    folder = settings.resolved_log_dir
    folder.mkdir(parents=True)
    # Just after midnight: today's file is short, yesterday's is gzipped.
    (folder / "warnings.log.2026-12-11.gz").write_bytes(
        gzip.compress(_line("11 09:00:00", "WARNING", "two days ago").encode())
    )
    (folder / "warnings.log.2026-12-12.gz").write_bytes(
        gzip.compress(_line("12 23:59:00", "ERROR", "yesterday's error").encode())
    )
    settings.warnings_log_path.write_text(
        _line("13 00:01:00", "WARNING", "today"), encoding="utf-8"
    )

    assert "warnings" in log_view_service.sources()
    entries = log_view_service.read(source="warnings", level="WARNING")
    assert [e.message for e in entries] == ["today", "yesterday's error"]

    # The size-rotated main log: .1.gz is the newest backup, not .2.gz.
    settings.log_file_path.write_text(_line("13 00:02:00", "INFO", "active"), encoding="utf-8")
    (folder / "dashboard.log.1.gz").write_bytes(
        gzip.compress(_line("12 22:00:00", "INFO", "newest backup").encode())
    )
    (folder / "dashboard.log.2.gz").write_bytes(
        gzip.compress(_line("12 20:00:00", "INFO", "older backup").encode())
    )
    main = log_view_service.read(source="main")
    assert [e.message for e in main] == ["active", "newest backup"]


def test_log_view_survives_a_missing_or_broken_gzip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(db_path=tmp_path / "db.sqlite")
    monkeypatch.setattr(log_view_service, "get_settings", lambda: settings)
    assert log_view_service.read(source="warnings") == []
    folder = settings.resolved_log_dir
    folder.mkdir(parents=True)
    (folder / "dashboard.log.1.gz").write_bytes(b"not a gzip")
    settings.log_file_path.write_text(_line("13 00:02:00", "INFO", "active"), encoding="utf-8")
    assert [e.message for e in log_view_service.read(source="main")] == ["active"]


def test_log_view_tail_of_a_large_gzip_drops_the_cut_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(db_path=tmp_path / "db.sqlite")
    monkeypatch.setattr(log_view_service, "get_settings", lambda: settings)
    monkeypatch.setattr(log_view_service, "MAX_READ_BYTES", 4_000)
    folder = settings.resolved_log_dir
    folder.mkdir(parents=True)
    body = "".join(_line("12 10:00:00", "INFO", f"backup {i:05d}") for i in range(2_000))
    (folder / "dashboard.log.1.gz").write_bytes(gzip.compress(body.encode()))
    settings.log_file_path.write_text(_line("13 00:02:00", "INFO", "active"), encoding="utf-8")
    entries = log_view_service.read(source="main", limit=1000)
    assert entries[0].message == "active"
    assert entries[1].message == "backup 01999"
    assert all(e.message.startswith(("active", "backup ")) for e in entries)
    assert len(entries) < 2_000
