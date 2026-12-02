import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SettleSheet } from "../../components/SettleSheet";
import { ToastProvider } from "../../components/Toast";
import type { EstimateRow } from "../../lib/queries/recurring";
import { PlanForm } from "./PlanForm";
import { Recurring } from "./Recurring";
import { SetupFlow } from "./SetupFlow";

const plan = (over: Record<string, unknown>) => ({
  id: 1,
  kind: "buy",
  unit: "months",
  every: 1,
  anchor: 25,
  start_date: "2026-04-25",
  end_date: null,
  status: "active",
  paused: false,
  account_id: 1,
  account: "Fidelity Main Brokerage Account With A Rather Long Label For Overflow Testing",
  instrument_id: 2,
  symbol: "FAKEL",
  amount: "200.000000",
  shares: null,
  currency: null,
  provider: null,
  expected_fee: null,
  expected_kept_usd: null,
  next_due: "2026-07-27",
  note: null,
  ...over,
});

function wrap(ui: React.ReactNode) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>
        <MemoryRouter>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

vi.mock("../../lib/prefs", () => ({ usePrefs: () => ({ currency: "USD" }) }));

afterEach(() => vi.unstubAllGlobals());

describe("Recurring", () => {
  it("shows short titles, proper provider and account names, and no needless .00", async () => {
    const plans = [
      plan({ legs: [{ id: 1, instrument_id: 2, symbol: "FAKEL", amount: "200.000000", shares: null }] }),
      plan({ id: 2, kind: "conversion", amount: "1000.000000", currency: "EUR", provider: "wise", account: null, legs: [], anchor: 28 }),
      plan({ id: 4, kind: "conversion", amount: "1000.000000", currency: "USD", provider: "wise", account: null, legs: [], anchor: 28 }),
      plan({
        id: 3,
        unit: "weeks",
        anchor: 0,
        legs: [
          { id: 2, instrument_id: 2, symbol: "FAKEL", amount: "12.500000", shares: null },
          { id: 3, instrument_id: 3, symbol: "FAKEB", amount: null, shares: "1.5000" },
        ],
      }),
    ];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        String(url).startsWith("/api/recurring/plans")
          ? new Response(JSON.stringify(plans), { status: 200 })
          : new Response(JSON.stringify({ count: 0, rows: [], groups: [] }), { status: 200 }),
      ),
    );
    wrap(<Recurring />);
    expect(await screen.findByText("$200 FAKEL")).toBeInTheDocument();
    expect(screen.getByText(/^Every month on the 25th/)).toBeInTheDocument();
    expect(screen.getByText(/^Every week on Monday/)).toBeInTheDocument();
    expect(screen.getByText("€1,000 via Wise")).toBeInTheDocument();
    expect(screen.getByText("$1,000 via Wise")).toBeInTheDocument();
    expect(screen.getByText("$12.50 FAKEL + 1.5 sh FAKEB")).toBeInTheDocument();
    expect(screen.getAllByText(/^Fidelity Main Brokerage/)[0]).toBeInTheDocument();
  });

  it("switches conversion PlanForm between EUR converted and USD arriving and submits currency", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        return new Response(JSON.stringify(plan({ kind: "conversion", currency: "USD", amount: "1200" })), { status: 201 });
      }
      if (String(url).startsWith("/api/accounts") || String(url).startsWith("/api/instruments")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const onSaved = vi.fn();
    wrap(<PlanForm kind="conversion" onSaved={onSaved} />);

    expect(screen.getByLabelText("EUR amount per run")).toBeInTheDocument();
    expect(screen.getByText("Fixed EUR converted each time; USD arriving follows the exchange rate.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("radio", { name: "USD arriving" }));
    const usdInput = screen.getByLabelText("USD arriving per run");
    expect(usdInput).toBeInTheDocument();
    expect(screen.getByText("Fixed USD arriving each time; EUR converted follows the exchange rate.")).toBeInTheDocument();

    await userEvent.type(usdInput, "1200");
    await userEvent.type(screen.getByLabelText("Kept in your USD account (USD)"), "25");
    await userEvent.click(screen.getByRole("button", { name: "Save plan" }));

    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(post?.[1]?.body))).toMatchObject({
      kind: "conversion",
      currency: "USD",
      amount: "1200",
      expected_kept_usd: "25",
    });
  });
});

describe("buy plan holdings", () => {
  const stub = () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const u = String(url);
      if (init?.method === "PUT" || init?.method === "POST") return new Response(JSON.stringify(plan({})), { status: 200 });
      if (u.startsWith("/api/accounts")) return new Response(JSON.stringify([{ id: 1, broker: "fidelity", account_label: "Main" }]), { status: 200 });
      if (u.startsWith("/api/instruments")) {
        return new Response(JSON.stringify([{ id: 2, symbol: "AAA" }, { id: 3, symbol: "BBB" }]), { status: 200 });
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  };
  const sent = (m: ReturnType<typeof stub>) => {
    const call = m.mock.calls.find(([, init]) => init?.method === "PUT" || init?.method === "POST");
    return call ? JSON.parse(String(call[1]?.body)) : null;
  };

  it("keeps the holdings when an edit changes only the schedule", async () => {
    const fetchMock = stub();
    const onSaved = vi.fn();
    wrap(
      <PlanForm
        kind="buy"
        id={1}
        initial={{
          unit: "weeks",
          every: 1,
          anchor: 0,
          start_date: "2026-04-25",
          account_id: 1,
          legs: [
            { instrument_id: 2, amount: "100.000000", shares: null },
            { instrument_id: 3, amount: null, shares: "1.50000000" },
          ],
        }}
        onSaved={onSaved}
      />,
    );
    const every = screen.getByLabelText("Every");
    await userEvent.clear(every);
    await userEvent.type(every, "2");
    await userEvent.click(screen.getByRole("button", { name: "Save plan" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    const body = sent(fetchMock);
    expect(body.every).toBe(2);
    expect(body.legs).toEqual([
      { instrument_id: 2, amount: "100", shares: null },
      { instrument_id: 3, amount: null, shares: "1.5" },
    ]);
  });

  it("refuses to save a buy plan with no holding and says why", async () => {
    const fetchMock = stub();
    wrap(<PlanForm kind="buy" initial={{ account_id: 1 }} onSaved={() => undefined} />);
    await userEvent.click(screen.getByRole("button", { name: "Save plan" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Add at least one holding to this buy plan.");
    expect(sent(fetchMock)).toBeNull();
  });

  it("refuses a holding without an amount", async () => {
    const fetchMock = stub();
    wrap(<PlanForm kind="buy" initial={{ account_id: 1, legs: [{ instrument_id: 2, amount: null, shares: null }] }} onSaved={() => undefined} />);
    await userEvent.click(screen.getByRole("button", { name: "Save plan" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter an amount for every holding.");
    expect(sent(fetchMock)).toBeNull();
  });

  it("lists the holdings on the plan card and flags a plan with none", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        String(url).startsWith("/api/recurring/plans")
          ? new Response(
              JSON.stringify([
                plan({ legs: [{ id: 1, instrument_id: 2, symbol: "AAA", amount: "10.000000", shares: null }] }),
                plan({ id: 2, legs: [] }),
              ]),
              { status: 200 },
            )
          : new Response(JSON.stringify({ count: 0, rows: [], groups: [] }), { status: 200 }),
      ),
    );
    wrap(<Recurring />);
    expect(await screen.findByText("Holdings: AAA")).toBeInTheDocument();
    expect(screen.getByText(/No holdings chosen/)).toBeInTheDocument();
  });
});

const buyDraft: EstimateRow = {
  row_type: "transaction",
  id: 9,
  plan_id: 1,
  due_date: "2026-06-25",
  date: "2026-06-25",
  label: "Fidelity Main",
  symbol: "FAKEL",
  currency: "USD",
  price: "259.903400",
  quantity: "0.76950000",
  total: "200.00",
  fees: "0",
  sent: null,
  received: null,
  price_dp: 6,
  quantity_dp: 4,
};

describe("SettleSheet", () => {
  it("steps total and shares, derives the price, and saves in one tap", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
      new Response(JSON.stringify(init?.method === "POST" ? { settled: 1, remaining: 0 } : {}), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const onClose = vi.fn();
    wrap(<SettleSheet rows={[buyDraft]} onClose={onClose} />);
    // The draft's own price, at the precision the stepper moves (259.903400 is padding).
    expect(await screen.findByText(/259\.9034/)).toBeInTheDocument();
    // Total and shares are the big steppers; stepping the total never changes the shares.
    await userEvent.click(screen.getByRole("button", { name: /Total: decrease by 0\.01/ }));
    expect(screen.getByRole("button", { name: /Shares: 0\.7695/ })).toBeInTheDocument();
    expect(screen.getByText(/259\.8960/)).toBeInTheDocument(); // 199.99 / 0.7695
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    const body = JSON.parse(String(post?.[1]?.body));
    expect(body.rows[0]).toMatchObject({ row_type: "transaction", id: 9, price: "259.896036", quantity: "0.7695", total: "199.99" });
  });

  it("skips the whole due date with Skip and offers Undo", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
      new Response(JSON.stringify(init?.method === "POST" ? { removed: 1 } : {}), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const onClose = vi.fn();
    wrap(<SettleSheet rows={[{ ...buyDraft, plan_id: 3, due_date: "2026-06-25" }]} onClose={onClose} />);
    await userEvent.click(await screen.findByRole("button", { name: /Skip/ }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(String(post?.[0])).toContain("/api/recurring/plans/3/skip");
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({ due_date: "2026-06-25" });
    expect(await screen.findByText("Undo")).toBeInTheDocument();
  });

  it("lets a typed price override the derived one without moving total or shares", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
      new Response(JSON.stringify(init?.method === "POST" ? { settled: 1, remaining: 0 } : {}), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    wrap(<SettleSheet rows={[buyDraft]} onClose={() => undefined} />);
    await userEvent.click(await screen.findByRole("button", { name: "Edit price" }));
    await userEvent.click(screen.getByRole("button", { name: /Price per share \(typed\): increase by 0\.0001/ }));
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true));
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(post?.[1]?.body)).rows[0]).toMatchObject({ price: "259.9035", quantity: "0.7695", total: "200.00" });
  });

  it("confirms a conversion with the dollars kept in the USD account", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
      new Response(JSON.stringify(init?.method === "POST" ? { settled: 1, remaining: 0 } : {}), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const onClose = vi.fn();
    const conv: EstimateRow = {
      ...buyDraft,
      row_type: "fx_conversion",
      id: 12,
      symbol: null,
      price: null,
      quantity: null,
      total: null,
      fees: "2.50",
      sent: "1000.00",
      received: "1150.00",
      kept: "20.00",
    };
    wrap(<SettleSheet rows={[conv]} onClose={onClose} />);
    // Prefilled from the plan; the stepper moves it like the other figures.
    await userEvent.click(await screen.findByRole("button", { name: /Kept in USD account: increase by 0\.01/ }));
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(post?.[1]?.body)).rows[0]).toMatchObject({ row_type: "fx_conversion", id: 12, kept: "20.01" });
  });
});

describe("SetupFlow totals", () => {
  it("notes (never blocks) deposits above the conversion", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      const u = String(url);
      if (init?.method === "POST") {
        return new Response(JSON.stringify(plan({ kind: "conversion", currency: "USD", amount: "2400" })), { status: 201 });
      }
      if (u.startsWith("/api/recurring/setup-plan")) {
        return new Response(JSON.stringify({ conversion: { usd: "2400", deposit_usd: "2400", eur: "2200", fee_eur: "0", ecb_rate: "1.09", off_pct: null, rate: "1.09" }, split: null }), { status: 200 });
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    wrap(<SetupFlow open onClose={() => undefined} />);

    await waitFor(() => expect(fetchMock.mock.calls.some(([u]) => String(u).includes("suggestions"))).toBe(true));
    await new Promise((r) => setTimeout(r, 50));
    await userEvent.click(await screen.findByRole("radio", { name: "USD arriving" }));
    await userEvent.type(await screen.findByLabelText("USD arriving per run"), "2400");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));

    await screen.findByText(/Starts from your conversion/);
    const dep = await screen.findByLabelText("USD amount per deposit");
    expect(dep).toHaveValue("2400");
    await userEvent.clear(dep);
    await userEvent.type(dep, "3000");
    expect(await screen.findByText(/Deposits exceed your conversion by ≈ \$600\/month/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled();
  });
});
