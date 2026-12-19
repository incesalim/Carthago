/**
 * Tickers with a committed square brand mark at web/public/logos/<TICKER>.png.
 *
 * Every mark is a 64×64 PNG: the bank's own symbol (never its wordmark — the
 * name is always printed beside it) centred on white, so all banks carry the
 * same visual weight and read the same in light and dark mode. Sources, one
 * official URL per bank: data/banks/bank_logo_sources.json. bank-marks.test.ts
 * keeps this set, the PNGs on disk and BANK_NAMES in step.
 */
export const BANK_MARKS: ReadonlySet<string> = new Set([
  "AKBNK", "AKTIF", "ALBRK", "ALNTF", "ANADOLU", "ATBANK", "BURGAN", "COLENDI",
  "DENIZ", "DUNYAK", "EMLAK", "ENPARA", "EXIM", "FIBA", "GARAN", "HALKB",
  "HAYATK", "HSBC", "ICBCT", "ING", "ISCTR", "KLNMA", "KUVEYT", "ODEA",
  "PASHA", "QNBFB", "SKBNK", "TAKAS", "TEB", "TFKB", "TOMK", "TSKB",
  "VAKBN", "VAKIFK", "YKBNK", "ZIRAAT", "ZIRAATD", "ZIRAATK",
]);
