import { useEffect, useState } from "react";

/** Subscribe to a CSS media query (breakpoints mirror styles/_mixins.scss). */
export function useMediaQuery(query: string): boolean {
  const get = () => (typeof window !== "undefined" && !!window.matchMedia ? window.matchMedia(query).matches : false);
  const [matches, setMatches] = useState(get);
  useEffect(() => {
    if (!window.matchMedia) return;
    const mql = window.matchMedia(query);
    const onChange = () => setMatches(mql.matches);
    onChange();
    mql.addEventListener("change", onChange);
    return () => mql.removeEventListener("change", onChange);
  }, [query]);
  return matches;
}

export const PHONE_QUERY = "(max-width: 639px)";
export const DESKTOP_QUERY = "(min-width: 1024px)";
/** Phone lists (Activity, Conversions, Transactions) stay on up to 767 px. */
export const PHONE_LIST_QUERY = "(max-width: 767px)";

export const useIsPhone = () => useMediaQuery(PHONE_QUERY);
export const useIsDesktop = () => useMediaQuery(DESKTOP_QUERY);
export const useIsPhoneList = () => useMediaQuery(PHONE_LIST_QUERY);
/** The SCSS `wide` breakpoint ($bp-wide): tables show every column on one line. */
export const WIDE_QUERY = "(min-width: 1280px)";
export const useIsWide = () => useMediaQuery(WIDE_QUERY);
