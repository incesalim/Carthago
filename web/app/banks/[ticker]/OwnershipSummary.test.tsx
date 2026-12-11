import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { KapOwnershipRow } from "@/app/lib/kap";

const locale = vi.hoisted(() => ({ value: "en" }));
vi.mock("@/i18n/use-text", async () => {
  const { createText } = await import("../../../i18n/text");
  return { useText: () => createText(locale.value) };
});

import OwnershipSummary, { fmtSharePct } from "./OwnershipSummary";

let seq = 0;
const sh = (holder: string | null, ratio_pct: number | null): KapOwnershipRow => ({
  item: "shareholder", seq: seq++, holder, share_tl: null, ratio_pct, voting_pct: null,
  as_of: "2026-12-09", currency: null, activity: null, relation: null,
});
const render = (rows: KapOwnershipRow[], loc = "en") => {
  locale.value = loc;
  return renderToStaticMarkup(<OwnershipSummary rows={rows} />);
};

const AKBNK = [
  sh("HACI ÖMER SABANCI HOLDİNG ANONİM ŞİRKETİ", 40.75),
  sh("ZİRAAT PORTFÖY BIST LİKİT BANKA ENDEKSİ HİSSE SENEDİ YOĞUN BORSA YATIRIM FONU", 3.43),
  sh("Diğer (Other)", 55.82),
  sh("Toplam (Total)", 100),
];

describe("OwnershipSummary", () => {
  it("lists named holders first and never calls the residual free float", () => {
    const html = render(AKBNK);
    expect(html).toContain("Disclosed shareholders");
    expect(html).not.toContain("5% or more");
    expect(html).not.toMatch(/Other \/ free float|Toplam|Total</);
    expect(html.indexOf("Sabancı")).toBeLessThan(html.indexOf("Other shareholders, not named"));
    expect(html).toContain("It is not a measure of free float.");
    expect(html).toContain("40.8%");
    expect(html).toContain("55.8%");
    expect(html).toContain("filed Dec 9, 2026");
  });
  it("says a totals-only grid names nobody instead of rendering nothing", () => {
    const html = render([sh("TOPLAM", 100)]);
    expect(html).toContain("The filing gives only the total; no shareholder is named.");
    expect(html).not.toContain("100.0%");
  });
  it("keeps a missing ratio as a dash with no bar, and a tiny one above zero", () => {
    const html = render([sh("A HOLDİNG A.Ş.", null), sh("Flash Investment Holding 1 RSC Ltd", 1e-8), sh("B A.Ş.", 0)]);
    expect(html).toContain("—");
    expect(html).toContain("&lt;0.1%");
    expect(html).toContain("0.0%");
    expect(fmtSharePct(null)).toBe("—");
    expect(fmtSharePct(1e-8)).toBe("<0.1%");
    expect(fmtSharePct(0)).toBe("0.0%");
  });
  it("reads in Turkish with Turkish figures", () => {
    const html = render(AKBNK, "tr");
    expect(html).toContain("Açıklanan ortaklar");
    expect(html).toContain("Diğer ortaklar (adı verilmeyen)");
    expect(html).toContain("%40,8");
    expect(html).not.toContain("halka açık<");
  });
});
