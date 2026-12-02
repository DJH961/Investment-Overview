import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../Toast";
import { ConfirmEstimate } from "./ConfirmEstimate";

afterEach(() => vi.unstubAllGlobals());

describe("ConfirmEstimate", () => {
  it("asks after an edit and confirms the row as saved with one tap", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ settled: 1, remaining: 0 }), { status: 200, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    const onClose = vi.fn();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <ConfirmEstimate target={{ rowType: "transaction", id: 7 }} onClose={onClose} />
        </ToastProvider>
      </QueryClientProvider>,
    );
    expect(screen.getByText("Confirm with these figures?")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toContain("/api/recurring/settle");
    expect(JSON.parse(String(init.body))).toEqual({ rows: [{ row_type: "transaction", id: 7 }] });
  });

  it("renders nothing without a target", () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <ConfirmEstimate target={null} onClose={() => undefined} />
        </ToastProvider>
      </QueryClientProvider>,
    );
    expect(screen.queryByText("Confirm with these figures?")).toBeNull();
  });
});
