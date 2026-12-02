import { ArrowDownUp, Check, Pencil, Plus, Search, SlidersHorizontal, Tag, Upload } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { DataTable, type Column } from "../../components/DataTable";
import { Dialog } from "../../components/Dialog";
import { EmptyState } from "../../components/EmptyState";
import { ErrorState } from "../../components/ErrorState";
import { IconButton } from "../../components/IconButton";
import { Input } from "../../components/Input";
import { Money } from "../../components/Money";
import { PageHeader } from "../../components/PageHeader";
import { SegmentedControl } from "../../components/SegmentedControl";
import { Select, type SelectOption } from "../../components/Select";
import { Sheet } from "../../components/Sheet";
import { Skeleton } from "../../components/Skeleton";
import { useToast } from "../../components/Toast";
import { formatDate, getFormatPrefs, todayIn } from "../../lib/format";
import { usePrefs } from "../../lib/prefs";
import { useAccounts } from "../../lib/queries/accounts";
import {
  useCreateTransaction,
  useDeleteTransaction,
  useUpdateTransaction,
  type TransactionFilters,
  type TransactionOut,
  type TransactionWrite,
} from "../../lib/queries/ledger";
import { pageByMonth, pageBySize } from "./paging";
import { filterLedger, monthTotals, sortLedger, summarizeLedger, useLedgerAll } from "../../lib/queries/ledgerAll";
import { useFxConversions, useFxPool, type DepositMatch } from "../../lib/queries/manage";
import { depositsById } from "../CurrencyConversions/matching";
import { RateChip, RateSheet, TrailChip, TrailSheet } from "./RateChip";
import type { TrailKind } from "../../lib/journey-types";
import { AutoBadge, EstChip, useEstimateQueue } from "./EstChip";
import { ToConfirmChip } from "../CurrencyConversions/AutoBadge";
import { ReminderCard } from "../../components/ReminderCard";
import { SettleSheet } from "../../components/SettleSheet";
import { ConfirmEstimate } from "../../components/ConfirmEstimate";
import { EstimateBanner, ReviewSkipButton, useConfirmReviewed } from "../../components/EstimateBanner";
import { useShellStatus } from "../../lib/shell";
import { useDebouncedValue } from "../../lib/useDebouncedValue";
import { useIsPhoneList } from "../../lib/useMediaQuery";
import { usePersistentState } from "../../lib/usePersistentState";
import { formatPrice, formatQuantity, num } from "./numbers";
import { PhoneTransactions } from "./PhoneTransactions";
import "./PhoneTransactions.scss";
import { KIND_OPTIONS, TransactionForm } from "./TransactionForm";
import "./Transactions.scss";

const PAGE_SIZE = 50;

/** 7.4: the server names the rows that have a money trail (buys, sales, withdrawals; deposits use the rate chip). */
function trailKindOf(r: TransactionOut): TrailKind | null {
  const k = (r as TransactionOut & { trail_kind?: TrailKind | null }).trail_kind;
  return k === "buy" || k === "sell" || k === "withdrawal" ? k : null;
}
const ALL = "all";
const KIND_LABEL: Record<string, string> = {
  ...Object.fromEntries(KIND_OPTIONS.map((o) => [o.value, o.label])),
  dividend_cash: "Dividend",
  dividend_reinvest: "Div. reinvest",
  split: "Split",
  transfer_in: "Transfer in",
  transfer_out: "Transfer out",
};

type SortKey = NonNullable<TransactionFilters["sort"]>;
type Order = NonNullable<TransactionFilters["order"]>;
type RangeKey = "all" | "30d" | "90d" | "12m" | "ytd" | "custom";

const SORT_OPTIONS: SelectOption[] = [
  { value: "date", label: "Sort: date" },
  { value: "symbol", label: "Sort: symbol" },
  { value: "kind", label: "Sort: kind" },
  { value: "account", label: "Sort: account" },
  { value: "quantity", label: "Sort: quantity" },
  { value: "net", label: "Sort: net (native)" },
];
const RANGE_OPTIONS: { value: Exclude<RangeKey, "custom">; label: string }[] = [
  { value: "all", label: "All" },
  { value: "30d", label: "30d" },
  { value: "90d", label: "90d" },
  { value: "12m", label: "12m" },
  { value: "ytd", label: "This year" },
];

interface FilterState {
  account: string;
  kind: string;
  symbol: string;
  start: string;
  end: string;
  q: string;
  sweeps: boolean;
  sort: SortKey;
  order: Order;
  range: RangeKey;
}

const DEFAULT_FILTERS: FilterState = {
  account: ALL,
  kind: ALL,
  symbol: "",
  start: "",
  end: "",
  q: "",
  sweeps: false,
  sort: "date",
  order: "desc",
  range: "all",
};

const isFilterState = (v: unknown): v is FilterState =>
  typeof v === "object" &&
  v !== null &&
  Object.keys(DEFAULT_FILTERS).every((k) => typeof (v as Record<string, unknown>)[k] === typeof DEFAULT_FILTERS[k as keyof FilterState]);

function shiftDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** From/To for a quick range (calendar dates in the user's zone; display-only). */
export function rangeDates(range: RangeKey, today: string): { start: string; end: string } {
  switch (range) {
    case "30d":
      return { start: shiftDays(today, -30), end: "" };
    case "90d":
      return { start: shiftDays(today, -90), end: "" };
    case "12m":
      return { start: shiftDays(today, -365), end: "" };
    case "ytd":
      return { start: `${today.slice(0, 4)}-01-01`, end: "" };
    default:
      return { start: "", end: "" };
  }
}

function monthLabel(month: string): string {
  return new Intl.DateTimeFormat(getFormatPrefs().locale, { month: "long", year: "numeric", timeZone: "UTC" }).format(
    new Date(`${month}-01T00:00:00Z`),
  );
}

/** Net in the reporting currency (trade-date FX, from the server) with the other legs beneath. */
function NetCell({ row, currency }: { row: TransactionOut; currency: "EUR" | "USD" }) {
  const other = currency === "EUR" ? "USD" : "EUR";
  const main = num(currency === "EUR" ? row.cash_eur : row.cash_usd);
  const second = num(other === "EUR" ? row.cash_eur : row.cash_usd);
  const native = row.currency !== "EUR" && row.currency !== "USD";
  return (
    <span className="transactions-page__net">
      {main === null ? (
        <span title="No exchange rate on file for this date">–</span>
      ) : (
        <Money amount={main} currency={currency} signed colored />
      )}
      {second !== null && <Money amount={second} currency={other} signed className="transactions-page__net-sub" />}
      {native && <Money amount={num(row.net_native)} currency={row.currency} signed className="transactions-page__net-sub" />}
    </span>
  );
}

export function Transactions() {
  const isPhone = useIsPhoneList();
  const { toast } = useToast();
  const { currency } = usePrefs();
  const [f, setF] = usePersistentState<FilterState>("transactions.filters", DEFAULT_FILTERS, isFilterState);
  const [page, setPage] = useState(0);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [editing, setEditing] = useState<TransactionOut | "new" | null>(null);
  const [deleting, setDeleting] = useState<TransactionOut | null>(null);

  // /transactions?symbol=X (from a sold holding's lookup page) opens the list filtered to it.
  const [searchParams, setSearchParams] = useSearchParams();
  const symbolParam = searchParams.get("symbol");
  useEffect(() => {
    if (!symbolParam) return;
    setF({ ...DEFAULT_FILTERS, symbol: symbolParam.toUpperCase() });
    setSearchParams({}, { replace: true });
  }, [symbolParam, setF, setSearchParams]);

  const patch = (next: Partial<FilterState>) => {
    setF((prev) => ({ ...prev, ...next }));
    setPage(0);
  };
  // A remembered "30d / 12m / This year" is re-derived every render, so it never goes stale.
  const dates = f.range === "custom" ? { start: f.start, end: f.end } : rangeDates(f.range, todayIn(getFormatPrefs().timeZone));
  // Free-text search is not remembered between visits (an old search would hide rows unexplained).
  useEffect(() => {
    setF((prev) => (prev.q ? { ...prev, q: "" } : prev));
  }, [setF]);
  const pickRange = (range: RangeKey) => patch({ range, ...rangeDates(range, todayIn(getFormatPrefs().timeZone)) });

  // Typing updates the box at once; only the settled text goes to the server (G5).
  const debouncedQ = useDebouncedValue(f.q);
  const debouncedSymbol = useDebouncedValue(f.symbol);
  // The whole ledger is fetched once; filter, sort and paging below cost no requests.
  const list = useLedgerAll();
  const view = useMemo(() => {
    const filteredRows = filterLedger(list.data?.rows ?? [], {
      account_id: f.account === ALL ? undefined : Number(f.account),
      kind: f.kind === ALL ? undefined : f.kind,
      symbol: debouncedSymbol.trim().toUpperCase() || undefined,
      start: dates.start || undefined,
      end: dates.end || undefined,
      q: debouncedQ.trim() || undefined,
      hide_sweeps: !f.sweeps,
      sort: f.sort,
      order: f.order,
    });
    return {
      sorted: sortLedger(filteredRows, f.sort, f.order),
      summary: summarizeLedger(filteredRows),
      months: monthTotals(filteredRows),
    };
  }, [list.data, f.account, f.kind, dates.start, dates.end, f.sweeps, f.sort, f.order, debouncedSymbol, debouncedQ]);
  const accountList = useAccounts();
  const accounts = useMemo<SelectOption[]>(
    () => (accountList.data ?? []).map((a) => ({ value: String(a.id), label: a.account_label })),
    [accountList.data],
  );

  // USD deposits get a "Your rate" / "ECB" chip, joined client-side from the matching pool by deposit id.
  const fxPool = useFxPool();
  const fxConversions = useFxConversions();
  const est = useEstimateQueue();
  const reviewer = useConfirmReviewed();
  const reviewing = (r: TransactionOut) => r.plan_run_open || r.is_estimate;
  // Owner 2026-12-02: Review opens the +/- sheet; a row the sheet does not take (a deposit) opens the form.
  const review = (r: TransactionOut) => {
    if (!(reviewing(r) && est.open(r.id))) setEditing(r);
  };
  // Saving an edit of an estimate does not confirm it: offer that once, with the saved figures.
  const [offerConfirm, setOfferConfirm] = useState<number | null>(null);
  const depositMap = useMemo(() => depositsById(fxPool.data?.deposits ?? []), [fxPool.data]);
  const [rateFor, setRateFor] = useState<DepositMatch | null>(null);
  // `?trail=buy-123` opens that row's trail (links from the Holding page, Data Health, the cash-out flow).
  const [trailFor, setTrailFor] = useState<{ kind: TrailKind; id: number } | null>(() => {
    const m = /^(buy|sell|withdrawal|deposit)-(\d+)$/.exec(searchParams.get("trail") ?? "");
    return m ? { kind: m[1] as TrailKind, id: Number(m[2]) } : null;
  });

  const create = useCreateTransaction();
  const update = useUpdateTransaction();
  const remove = useDeleteTransaction();

  // A delete (or a narrower filter) can leave the current page past the end.
  // Date sort groups by month, so a page holds whole months (never a month split in two).
  const pageList = useMemo(
    () => (f.sort === "date" ? pageByMonth(view.sorted, PAGE_SIZE) : pageBySize(view.sorted, PAGE_SIZE)),
    [view.sorted, f.sort],
  );
  const lastPage = Math.max(0, pageList.length - 1);
  if (page > lastPage) setPage(lastPage);

  const { refetch } = list;
  const onRefresh = useCallback(() => void refetch(), [refetch]);
  useShellStatus(
    list.isError ? "stale" : list.isPending ? "loading" : "closed",
    list.isError ? "Offline" : list.isPending ? "Loading" : "Ledger",
    onRefresh,
    list.isFetching,
  );

  // /transactions?edit=<id> (Activity's Edit button) opens that row's edit form once the ledger is in,
  // and the address keeps it, so a reload opens it again.
  const editParam = searchParams.get("edit");
  const [editSeen, setEditSeen] = useState<string | null>(null);
  const editRows = list.data?.rows;
  const editTarget = editParam && editRows && editSeen !== editParam ? editRows.find((r) => String(r.id) === editParam) : undefined;
  if (editParam && editTarget) {
    // State adjusted while rendering (not in an effect): open the form once per ?edit= value.
    setEditSeen(editParam);
    setEditing(editTarget);
  }
  const editingId = editing && editing !== "new" ? editing.id : null;
  useEffect(() => {
    if (editingId === null || editSeen === null || String(editingId) !== editSeen) return;
    document.querySelector(`[data-row-action="${editingId}"]`)?.scrollIntoView?.({ block: "center" });
  }, [editingId, editSeen]);

  const closeForm = () => {
    setEditing(null);
    create.reset();
    update.reset();
  };

  const save = (body: TransactionWrite) => {
    const done = (title: string, warnings?: string[]) => {
      toast({ title, description: warnings?.join(" "), tone: "success" });
      closeForm();
    };
    if (editing === "new") {
      create.mutate(body, { onSuccess: (r) => done("Saved", r.warnings) });
    } else if (editing) {
      const reviewing = editing.plan_run_open || editing.is_estimate;
      const editedId = editing.id;
      update.mutate(
        { id: editedId, body },
        {
          // Under review, Confirm saves the edited figures and then confirms them: one decision.
          onSuccess: (r) => (reviewing ? reviewer.confirm("transaction", editedId, closeForm) : done("Updated", r.warnings)),
        },
      );
    }
  };

  const confirmDelete = () => {
    if (!deleting) return;
    remove.mutate(deleting.id, {
      onSuccess: () => {
        toast({ title: "Deleted", tone: "success" });
        setDeleting(null);
        closeForm();
      },
      onError: (e) => toast({ title: "Delete failed", description: e.message, tone: "error" }),
    });
  };

  const columns: Column<TransactionOut>[] = [
    { key: "date", header: "Date", phone: "sub", cell: (r) => formatDate(r.date), nowrap: true },
    {
      key: "symbol",
      header: "Symbol",
      primary: true,
      // Cash rows (deposits, fees) have no symbol: the account names the row.
      cell: (r) => r.symbol || <span className="transactions-page__no-symbol">{r.account}</span>,
    },
    {
      key: "kind",
      header: "Kind",
      phone: "inline",
      cell: (r) => {
        const match = depositMap.get(r.id);
        return (
          <span className={reviewing(r) ? "transactions-page__kind-cell transactions-page__kind-cell--review" : "transactions-page__kind-cell"}>
            <span className={`transactions-page__kind transactions-page__kind--${r.kind}`}>{KIND_LABEL[r.kind] ?? r.kind}</span>
            {/* An unreviewed estimate leads with its chip and leaves the rate, trail and Auto chips out: one line. */}
            {r.is_estimate && <EstChip onOpen={() => est.open(r.id)} />}
            {r.plan_run_open && !r.is_estimate && <ToConfirmChip />}
            {!reviewing(r) && match && <RateChip match={match} onOpen={setRateFor} />}
            {!reviewing(r) && !match && trailKindOf(r) && <TrailChip kind={trailKindOf(r)!} onOpen={() => setTrailFor({ kind: trailKindOf(r)!, id: r.id })} />}
            {r.is_auto && !reviewing(r) && <AutoBadge planName={r.plan_name} />}
          </span>
        );
      },
    },
    { key: "account", header: "Account", cell: (r) => r.account, phone: "hide" },
    { key: "quantity", header: "Qty", align: "right", cell: (r) => formatQuantity(r.quantity) },
    {
      key: "price",
      header: "Price",
      align: "right",
      cell: (r) => (r.price_native == null ? "–" : <span className="money">{formatPrice(r.price_native, r.currency)}</span>),
    },
    {
      key: "fees",
      header: "Fees",
      align: "right",
      phone: "hide",
      cell: (r) => (num(r.fees_native) ? <Money amount={num(r.fees_native)} currency={r.currency} /> : "–"),
    },
    { key: "net", header: `Net (${currency})`, align: "right", phone: "headline", cell: (r) => <NetCell row={r} currency={currency} /> },
    { key: "source", header: "Source", phone: "hide", cell: (r) => r.source ?? "—" },
    {
      key: "edit",
      header: "",
      cell: (r) => (
        <span className="transactions-page__row-actions">
          {r.instrument_id != null && (
            <Link
              to={`/instruments?id=${r.instrument_id}`}
              className="transactions-page__icon-link"
              aria-label={`Edit instrument ${r.symbol}`}
              title="Edit instrument"
            >
              <Tag aria-hidden />
            </Link>
          )}
          <IconButton
            label={reviewing(r) ? "Review" : `Edit transaction ${r.id}`}
            data-row-action={r.id}
            size="sm"
            icon={r.plan_run_open || r.is_estimate ? <Check aria-hidden /> : <Pencil aria-hidden />}
            onClick={() => review(r)}
          />
        </span>
      ),
    },
  ];

  const summary = list.data ? view.summary : undefined;
  const pages = Math.max(1, pageList.length);
  const pageRows = pageList[page] ?? [];
  const activeFilters = [f.account !== ALL, f.kind !== ALL, Boolean(f.symbol), Boolean(dates.start || dates.end), f.sweeps].filter(
    Boolean,
  ).length;
  const filtered = activeFilters > 0 || Boolean(f.q);
  const avgTrade = summary ? (currency === "EUR" ? summary.avg_trade_size_eur : summary.avg_trade_size_usd) : null;

  const form = editing && (
    <TransactionForm
      key={editing === "new" ? "new" : editing.id}
      row={editing === "new" ? null : editing}
      accounts={accounts}
      busy={create.isPending || update.isPending || reviewer.pending}
      serverError={editing === "new" ? create.error : update.error}
      onSubmit={save}
      onCancel={closeForm}
      onDelete={editing === "new" ? undefined : () => setDeleting(editing)}
      reviewing={editing !== "new" && (editing.plan_run_open || editing.is_estimate)}
      banner={editing !== "new" && (editing.plan_run_open || editing.is_estimate) ? <EstimateBanner planName={editing.plan_name} importTo="/import" /> : undefined}
      skip={
        editing !== "new" && (editing.plan_run_open || editing.is_estimate) ? (
          <ReviewSkipButton planId={editing.plan_id ?? null} dueDate={editing.plan_due_date ?? null} onDone={closeForm} />
        ) : undefined
      }
    />
  );
  const formTitle = editing === "new" ? "Add transaction" : "Edit transaction";

  const search = (
    <Input
      data-search
      aria-label="Search transactions"
      placeholder="Search…"
      leftIcon={<Search aria-hidden />}
      value={f.q}
      onChange={(e) => patch({ q: e.target.value })}
    />
  );
  const sortControls = (
    <>
      <Select ariaLabel="Sort by" value={f.sort} onValueChange={(v) => patch({ sort: v as SortKey })} options={SORT_OPTIONS} />
      <Button
        size="sm"
        variant="ghost"
        leftIcon={<ArrowDownUp aria-hidden />}
        onClick={() => patch({ order: f.order === "desc" ? "asc" : "desc" })}
        aria-label={f.order === "desc" ? "Order: newest / largest first" : "Order: oldest / smallest first"}
      >
        {f.sort === "date" ? (f.order === "desc" ? "Newest first" : "Oldest first") : f.order === "desc" ? "Descending" : "Ascending"}
      </Button>
    </>
  );
  const filterControls = (
    <>
      <Select
        ariaLabel="Account"
        value={f.account}
        onValueChange={(v) => patch({ account: v })}
        options={[{ value: ALL, label: "All accounts" }, ...accounts]}
      />
      <Select ariaLabel="Kind" value={f.kind} onValueChange={(v) => patch({ kind: v })} options={[{ value: ALL, label: "All kinds" }, ...KIND_OPTIONS]} />
      <Input aria-label="Instrument" placeholder="Symbol" value={f.symbol} onChange={(e) => patch({ symbol: e.target.value })} />
      <Input aria-label="From date" type="date" value={dates.start} onChange={(e) => patch({ start: e.target.value, range: "custom" })} />
      <Input aria-label="To date" type="date" value={dates.end} onChange={(e) => patch({ end: e.target.value, range: "custom" })} />
      <label
        className="transactions-page__check"
        title="Auto-generated money-market legs are hidden by default; they still count toward balance."
      >
        <input type="checkbox" checked={f.sweeps} onChange={(e) => patch({ sweeps: e.target.checked })} />
        <span>Show settlement sweeps</span>
      </label>
      {isPhone && sortControls}
    </>
  );
  const ranges = (
    <SegmentedControl
      ariaLabel="Time range"
      size="sm"
      options={isPhone ? RANGE_OPTIONS.map((o) => (o.value === "ytd" ? { ...o, label: "YTD" } : o)) : RANGE_OPTIONS}
      value={f.range === "custom" ? ("" as Exclude<RangeKey, "custom">) : f.range}
      onChange={pickRange}
    />
  );

  const table = (rows: TransactionOut[], caption: string) => (
    <DataTable caption={caption} columns={columns} rows={rows} rowKey={(r) => String(r.id)} />
  );

  let body: ReactNode;
  if (list.isError && !list.data) {
    body = <ErrorState title="Could not load transactions" message={list.error.message} onRetry={() => void list.refetch()} />;
  } else if (list.isPending) {
    body = <Skeleton height="16rem" />;
  } else if (pageRows.length === 0) {
    body = (
      <EmptyState
        title={filtered ? "No transactions match your filters" : "No transactions yet"}
        description={filtered ? "Try clearing a filter." : "Import a broker file or add one manually."}
        action={
          filtered ? undefined : (
            <Button variant="primary" onClick={() => setEditing("new")}>
              Add transaction
            </Button>
          )
        }
      />
    );
  } else if (isPhone) {
    body = (
      <PhoneTransactions
        rows={pageRows}
        months={f.sort === "date" ? view.months : null}
        currency={currency}
        depositMap={depositMap}
        kindLabel={(k) => KIND_LABEL[k] ?? k}
        monthLabel={monthLabel}
        trailKindOf={trailKindOf}
        onEdit={review}
        onOpenRate={setRateFor}
        onOpenTrail={(kind, id) => setTrailFor({ kind, id })}
      />
    );
  } else if (f.sort === "date") {
    const months = view.months;
    const groups = new Map<string, TransactionOut[]>();
    for (const r of pageRows) {
      const m = r.date.slice(0, 7);
      groups.set(m, [...(groups.get(m) ?? []), r]);
    }
    body = [...groups.entries()].map(([month, rows]) => {
      const t = months.get(month);
      const net = t ? (currency === "EUR" ? t.net_eur : t.net_usd) : null;
      return (
        <Card
          key={month}
          title={monthLabel(month)}
          collapsibleId={`transactions.month.${month}`}
          flush
          subtitle={
            t && (
              <span className="transactions-page__month-sub">
                <span>
                  {t.count} {t.count === 1 ? "transaction" : "transactions"} · net <Money amount={net} currency={currency} signed colored />
                </span>
                {rows.length < t.count && (
                  <span>
                    {rows.length} shown here, the rest on another page
                  </span>
                )}
                {t.fx_incomplete && <span className="transactions-page__fx-warn">some rows without a rate</span>}
              </span>
            )
          }
        >
          {table(rows, `Transactions ${monthLabel(month)}`)}
        </Card>
      );
    });
  } else {
    body = <Card flush>{table(pageRows, "Transactions")}</Card>;
  }

  return (
    <div className="transactions-page">
      <PageHeader
        title="Transactions"
        subtitle="Every buy, sell and cash movement."
        actions={
          <>
            <Link to="/import" className="transactions-page__link">
              <Upload aria-hidden /> Import
            </Link>
            <Button variant="primary" leftIcon={<Plus aria-hidden />} onClick={() => setEditing("new")}>
              Add transaction
            </Button>
          </>
        }
      />

      <ReminderCard />
      <SettleSheet rows={est.queue} onClose={est.close} />
      {isPhone ? (
        <search className="transactions-page__filters transactions-page__filters--phone">
          {search}
          <Button variant="ghost" leftIcon={<SlidersHorizontal aria-hidden />} onClick={() => setFiltersOpen(true)}>
            {activeFilters > 0 ? `Filters (${activeFilters})` : "Filters"}
          </Button>
        </search>
      ) : (
        <search className="transactions-page__filters">
          {search}
          {filterControls}
        </search>
      )}
      <div className="transactions-page__toolbar">
        {ranges}
        {!isPhone && <div className="transactions-page__sort">{sortControls}</div>}
      </div>
      {isPhone && (
        <Sheet open={filtersOpen} onOpenChange={setFiltersOpen} title="Filters">
          <div className="transactions-page__sheet">
            {filterControls}
            <Button variant="ghost" onClick={() => patch({ ...DEFAULT_FILTERS, q: f.q })}>
              Clear filters
            </Button>
          </div>
        </Sheet>
      )}

      {summary && (
        <p className="transactions-page__summary">
          {filtered ? `${summary.count} matching` : isPhone ? `${summary.count}` : `${summary.count} transactions`} · {summary.buy_count} buys · {summary.sell_count}{" "}
          sells
          {avgTrade ? (
            <>
              {" "}
              · avg trade <Money amount={avgTrade} currency={currency} />
            </>
          ) : null}
        </p>
      )}

      {body}

      {list.data && pageRows.length > 0 && pages > 1 && (
        <nav className="transactions-page__pager" aria-label="Pagination">
          <Button size="sm" variant="ghost" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
            Previous
          </Button>
          <span>
            Page {page + 1} of {pages}
          </span>
          <Button size="sm" variant="ghost" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>
            Next
          </Button>
        </nav>
      )}

      {editing &&
        (isPhone ? (
          <Sheet open onOpenChange={(o) => !o && closeForm()} title={formTitle}>
            {form}
          </Sheet>
        ) : (
          <Dialog open onOpenChange={(o) => !o && closeForm()} title={formTitle}>
            {form}
          </Dialog>
        ))}

      <ConfirmEstimate target={offerConfirm === null ? null : { rowType: "transaction", id: offerConfirm }} onClose={() => setOfferConfirm(null)} />

      <TrailSheet target={trailFor} onClose={() => setTrailFor(null)} />

      <RateSheet
        match={rateFor}
        conversions={Array.isArray(fxConversions.data) ? fxConversions.data : []}
        onClose={() => setRateFor(null)}
      />

      <Dialog
        open={deleting !== null}
        onOpenChange={(o) => !o && setDeleting(null)}
        title="Delete transaction?"
        description="This removes the row from the ledger and cannot be undone."
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleting(null)}>
              Cancel
            </Button>
            <Button variant="danger" loading={remove.isPending} onClick={confirmDelete}>
              Confirm delete
            </Button>
          </>
        }
      />
    </div>
  );
}
