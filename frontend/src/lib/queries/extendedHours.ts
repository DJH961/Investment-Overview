/** Health tab: what extended-hours data Yahoo gave, per symbol and session phase (7.5.0 probe). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { components } from "../api-types";

type S = components["schemas"];
export type ExtendedHours = S["ExtendedHoursProbeOut"];
export type ExtendedRow = S["ExtendedSymbolRow"];
export type ExtendedCell = S["ExtendedCell"];

const KEY = ["diagnostics", "extended-hours"] as const;
const URL = "/api/diagnostics/extended-hours";

/** The latest run and matrix; polls quickly while a run is in progress, slowly otherwise. */
export function useExtendedHours() {
  return useQuery({
    queryKey: KEY,
    queryFn: ({ signal }) => api<ExtendedHours>(URL, { signal }),
    refetchInterval: (query) => (query.state.data?.running ? 3_000 : 60_000),
  });
}

/** "Run now": the server starts a background run (at most one a minute) and answers at once. */
export function useRunExtendedHours() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<ExtendedHours>(`${URL}/run`, { method: "POST" }),
    onSuccess: (data) => {
      qc.setQueryData(KEY, { ...data, running: true });
      return qc.invalidateQueries({ queryKey: KEY });
    },
  });
}
