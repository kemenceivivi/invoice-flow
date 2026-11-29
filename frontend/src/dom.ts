/** Browser environment helpers. */

export const cssVar = (name: string): string =>
  getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
export const coarsePointer = window.matchMedia("(pointer: coarse)").matches;
export const scrollBehavior: ScrollBehavior = reducedMotion ? "auto" : "smooth";
export const CARDS_LAYOUT_QUERY = "(max-width: 767px)";
