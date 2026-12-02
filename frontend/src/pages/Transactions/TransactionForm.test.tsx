import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { TransactionForm } from "./TransactionForm";

vi.mock("../../lib/queries/transactions-extra", () => ({
  reconcileTrade: vi.fn(async () => ({ filled: null, error: null })),
}));

// The money-market switch (a deposit's form) measures itself with ResizeObserver.
vi.stubGlobal(
  "ResizeObserver",
  class {
    observe() {}
    unobserve() {}
    disconnect() {}
  },
);

const ACCOUNTS = [{ value: "1", label: "Fake account" }];

function setup(onSubmit = vi.fn()) {
  render(
    <TransactionForm row={null} accounts={ACCOUNTS} busy={false} serverError={null} onSubmit={onSubmit} onCancel={() => undefined} />,
  );
  return onSubmit;
}

describe("TransactionForm", () => {
  it("renders the trade fields and saves a dot-decimal body from comma input", () => {
    const onSubmit = setup();
    fireEvent.change(screen.getByLabelText("Symbol"), { target: { value: "fake1" } });
    fireEvent.change(screen.getByLabelText("Quantity"), { target: { value: "12,5" } });
    fireEvent.change(screen.getByLabelText("Price"), { target: { value: "1.234,56" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(onSubmit).toHaveBeenCalledOnce();
    const body = onSubmit.mock.calls[0][0];
    expect(body).toMatchObject({ account_id: 1, kind: "buy", symbol: "FAKE1", quantity: "12.5", price: "1234.56", total: null });
  });

  it("never turns invalid input into 0: it shows an error and does not submit", () => {
    const onSubmit = setup();
    fireEvent.change(screen.getByLabelText("Quantity"), { target: { value: "abc" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText(/Enter a non-negative number/)).toBeInTheDocument();
  });

  it("rejects negative amounts", () => {
    const onSubmit = setup();
    fireEvent.change(screen.getByLabelText("Fees"), { target: { value: "-2" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("hides trade fields for a deposit row", () => {
    render(
      <TransactionForm
        row={{ account_id: 1, kind: "deposit", date: "2026-01-02" } as never}
        accounts={ACCOUNTS}
        busy={false}
        serverError={null}
        onSubmit={() => undefined}
        onCancel={() => undefined}
      />,
    );
    expect(screen.queryByLabelText("Quantity")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Amount (native)")).toBeInTheDocument();
  });
  it("preloads a deposit amount from net_native and trims trailing zeros", () => {
    const onSubmit = vi.fn();
    render(
      <TransactionForm
        row={{ account_id: 1, kind: "deposit", date: "2026-01-02", net_native: "1000.00000000", gross_native: null } as never}
        accounts={ACCOUNTS}
        busy={false}
        serverError={null}
        onSubmit={onSubmit}
        onCancel={() => undefined}
      />,
    );
    expect(screen.getByLabelText("Amount (native)")).toHaveValue("1000.00");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(onSubmit.mock.calls[0][0]).toMatchObject({ kind: "deposit", total: "1000.00", route_money_market: false });
  });

  it("defaults money-market auto-fill on when reviewing a plan's estimate", () => {
    const onSubmit = vi.fn();
    render(
      <TransactionForm
        row={{ account_id: 1, kind: "deposit", date: "2026-01-02", net_native: "1000.00000000", gross_native: null, is_estimate: true } as never}
        accounts={ACCOUNTS}
        busy={false}
        serverError={null}
        onSubmit={onSubmit}
        onCancel={() => undefined}
        reviewing
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(onSubmit.mock.calls[0][0]).toMatchObject({ kind: "deposit", route_money_market: true });
  });

  it("trims trade figures on edit", () => {
    render(
      <TransactionForm
        row={{ account_id: 1, kind: "buy", date: "2026-01-02", symbol: "X", quantity: "2.50000000", price_native: "100.00000000", gross_native: "250.00000000", fees_native: "0E-8" } as never}
        accounts={ACCOUNTS}
        busy={false}
        serverError={null}
        onSubmit={() => undefined}
        onCancel={() => undefined}
      />,
    );
    expect(screen.getByLabelText("Quantity")).toHaveValue("2.5");
    expect(screen.getByLabelText("Price")).toHaveValue("100.00");
    expect(screen.getByLabelText("Total (native)")).toHaveValue("250.00");
  });

  it("under review shows one decision: Skip, Cancel and Confirm, with no Save and no Delete", () => {
    render(
      <TransactionForm
        row={null}
        accounts={ACCOUNTS}
        busy={false}
        serverError={null}
        reviewing
        skip={<button type="button">Skip</button>}
        onDelete={() => undefined}
        onSubmit={() => undefined}
        onCancel={() => undefined}
      />,
    );
    expect(screen.getByRole("button", { name: "Confirm" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Skip" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
  });
});
