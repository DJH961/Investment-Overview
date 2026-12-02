"""ORM models. Imported eagerly via this module's ``__init__`` so Alembic and
``Base.metadata.create_all`` see every table without manual registration.

Each model belongs to one of three storage tiers (ledger / config /
cache); see :mod:`investment_dashboard.models.base`. The ``ALL_METADATAS``
tuple is the canonical way to enumerate every tier's ``MetaData`` for
``create_all`` / ``drop_all``.
"""

from __future__ import annotations

from investment_dashboard.models import auth as auth  # v6 auth tables (B4)
from investment_dashboard.models import fx_conversion as fx_conversion  # v6 (B5)
from investment_dashboard.models.account import Account
from investment_dashboard.models.app_config import AppConfig
from investment_dashboard.models.app_config_audit import AppConfigAudit
from investment_dashboard.models.base import (
    ALL_METADATAS,
    Base,
    CacheBase,
    ConfigBase,
    LedgerBase,
)
from investment_dashboard.models.fx_conversion import (
    FxConversion,
    FxConversionPin,
    UsdReceivedDeposit,
)
from investment_dashboard.models.fx_history import FxHistory
from investment_dashboard.models.fx_session_rate import FxSessionRate
from investment_dashboard.models.hicp_index import HicpIndex
from investment_dashboard.models.holding_daily_value import HoldingDailyValue
from investment_dashboard.models.import_batch import ImportBatch
from investment_dashboard.models.instrument import Instrument
from investment_dashboard.models.instrument_override import InstrumentOverride
from investment_dashboard.models.intraday_symbol_price import IntradaySymbolPrice
from investment_dashboard.models.intraday_value import IntradayValue
from investment_dashboard.models.position_snapshot import PositionSnapshot
from investment_dashboard.models.price_cache_metadata import PriceCacheMetadata
from investment_dashboard.models.price_history import PriceHistory
from investment_dashboard.models.price_split import PriceSplit
from investment_dashboard.models.recurring_plan import (
    RecurringPlan,
    RecurringPlanLeg,
    RecurringSkip,
)
from investment_dashboard.models.target_allocation import (
    TargetAllocation,
    TargetAllocationItem,
)
from investment_dashboard.models.transaction import Transaction, TransactionKind

__all__ = [
    "ALL_METADATAS",
    "Account",
    "AppConfig",
    "AppConfigAudit",
    "Base",
    "CacheBase",
    "ConfigBase",
    "FxConversion",
    "FxConversionPin",
    "FxHistory",
    "FxSessionRate",
    "HicpIndex",
    "HoldingDailyValue",
    "ImportBatch",
    "Instrument",
    "InstrumentOverride",
    "IntradaySymbolPrice",
    "IntradayValue",
    "LedgerBase",
    "PositionSnapshot",
    "PriceCacheMetadata",
    "PriceHistory",
    "PriceSplit",
    "RecurringPlan",
    "RecurringPlanLeg",
    "RecurringSkip",
    "TargetAllocation",
    "TargetAllocationItem",
    "Transaction",
    "TransactionKind",
    "UsdReceivedDeposit",
]
