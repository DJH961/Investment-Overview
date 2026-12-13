"""Harmless third-party log noise is held back from the app's log views."""

from __future__ import annotations

import logging

from investment_dashboard.logging import quiet_third_party_loggers


def test_bs4_decode_warning_is_silenced() -> None:
    quiet_third_party_loggers()
    dammit = logging.getLogger("bs4.dammit")
    assert not dammit.isEnabledFor(logging.WARNING)
    assert dammit.isEnabledFor(logging.ERROR)


def test_charset_normalizer_debug_is_silenced() -> None:
    quiet_third_party_loggers()
    noisy = logging.getLogger("charset_normalizer")
    assert not noisy.isEnabledFor(logging.DEBUG)
    assert noisy.isEnabledFor(logging.WARNING)


def test_http_client_internals_stay_out_of_the_debug_log() -> None:
    quiet_third_party_loggers()
    logging.getLogger().setLevel(logging.DEBUG)
    try:
        for name in ("httpcore", "httpcore.connection", "httpx", "urllib3"):
            logger = logging.getLogger(name)
            assert not logger.isEnabledFor(logging.DEBUG)
            assert not logger.isEnabledFor(logging.INFO)
            assert logger.isEnabledFor(logging.WARNING)
    finally:
        logging.getLogger().setLevel(logging.WARNING)
