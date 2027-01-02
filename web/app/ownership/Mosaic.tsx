"use client";

/**
 * Who owns Turkish banking, as area: a column is a bank, its width the bank's
 * share of assets, and each block's height one owner's stake, so a colour's
 * area IS that kind of owner's share of the sector. On a phone the picture is
 * turned on its side. Geometry is CSS (flex weights), so it is right before
 * hydration; only which labels fit is measured.
 */
import { useEffect, useRef, useState } from "react";
import BankMark from "@/app/components/BankMark";
import { useText } from "@/i18n/use-text";
import { OWNER_KINDS, type Kind, type OwnedBank } from "@/app/lib/ownership-kinds";
import { pct, pctPoss, type Lang } from "./format";
import front from "@/app/components/front/front.module.css";
import list from "@/app/components/front/list-front.module.css";
import s from "./ownership.module.css";

const STACK_H = 400, GROUP_GAP = 14, PHONE_LABEL = 118, PHONE_SCALE = 7.4;
type Measure = (text: string, size?: number) => number;
const estimate: Measure = (text, size = 14) => text.length * size * 0.56;

export default function Mosaic({ banks, totals, notes }: {
  banks: OwnedBank[];
  totals: Record<Kind, number>;
  notes: Record<Kind, string>;
}) {
  const tx = useText();
  const l: Lang = tx.locale === "tr" ? "tr" : "en";
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const box = useRef<HTMLDivElement>(null);
  const [fit, setFit] = useState<{ width: number; measure: Measure }>({ width: 1232, measure: () => 0 });
  const [measured, setMeasured] = useState(false);
  const [kind, setKind] = useState<Kind | null>(null);
  const [hot, setHot] = useState<string | null>(null);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ctx = document.createElement("canvas").getContext("2d");
    const family = getComputedStyle(el).fontFamily;
    const measure: Measure = (text, size = 14) => {
      if (!ctx) return estimate(text, size);
      ctx.font = `600 ${size}px ${family}`;
      return ctx.measureText(text).width;
    };
    const read = () => { setFit({ width: el.clientWidth, measure }); setMeasured(true); };
    const watch = new ResizeObserver(read);
    watch.observe(el);
    document.fonts?.ready.then(read);
    return () => watch.disconnect();
  }, []);

  const measure = measured ? fit.measure : estimate;
  const groups = OWNER_KINDS.map((k) => ({ k, banks: banks.filter((b) => b.kind === k && b.weight > 0) })).filter((g) => g.banks.length);
  const W = fit.width - GROUP_GAP * (groups.length - 1);
  const kindName: Record<Kind, string> = {
    state: t("The state", "Devlet"), foreign: t("Foreign owners", "Yabancı ortaklar"),
    private: t("Domestic private owners", "Yerli özel ortaklar"), rest: t("Other shareholders", "Diğer ortaklar"),
  };
  const groupName: Record<string, string> = {
    state: t("Largest owner: the state", "En büyük ortağı devlet"),
    private: t("Largest owner: domestic private", "En büyük ortağı yerli özel"),
    foreign: t("Largest owner: foreign", "En büyük ortağı yabancı"),
  };
  const hotBank = banks.find((b) => b.ticker === hot);

  const wideLabel = (name: string, short: string, p: number, w: number) => {
    const h = (STACK_H * p) / 100, v = pct(p, l), names = [name, short];
    const across = names.find((n) => measure(n) < w - 20);
    if (across && h >= 44) return <i>{across}<em>{v}</em></i>;
    if (across && h >= 26 && measure(`${across} ${v}`) < w - 20) return <i data-inline>{across} <em>{v}</em></i>;
    const down = w >= 17 ? names.find((n) => measure(`${n} ${v}`) < h - 20) : undefined;
    if (down) return <i data-down>{down} <em>{v}</em></i>;
    return measure(v) < w - 14 && h >= 26 ? <i><em>{v}</em></i> : null;
  };
  const phoneLabel = (name: string, short: string, p: number, h: number) => {
    if (h < 18) return null;
    const w = ((fit.width - PHONE_LABEL) * p) / 100, v = pct(p, l);
    const n = [name, short].find((x) => measure(`${x} ${v}`, 13) < w - 16);
    return n ? <i data-inline>{n} <em>{v}</em></i> : measure(v, 13) < w - 10 ? <i data-inline><em>{v}</em></i> : null;
  };

  return <div className={s.mosaicBox}>
    <div className={`${front.band} ${list.band}`} role="group" aria-label={t("Share of bank assets by kind of owner", "Ortak türüne göre banka varlıklarındaki pay")} style={{ ["--n" as string]: 4 }}>
      {(["state", "foreign", "private", "rest"] as const).map((k) => <button key={k} type="button" data-kind={k}
        className={`${front.ms} ${s.toggle}`} aria-pressed={kind === k} onClick={() => setKind(kind === k ? null : k)}>
        <span className={front.msLabel}><span className={s.sw} aria-hidden="true" />{kindName[k]}</span>
        <span className={s.big}>{pct(totals[k], l)}</span>
        <span className={list.note}>{notes[k]}</span>
      </button>)}
    </div>

    <div className={s.readout} aria-live="polite">
      {hotBank ? <>
        <BankMark ticker={hotBank.ticker} size={20} />
        <b>{hotBank.name}</b>
        <span className={s.quiet}>{t(`${pct(hotBank.weight, l)} of assets`, `varlıkların ${pctPoss(hotBank.weight, 1)}`)}</span>
        {hotBank.segments.slice(0, 4).map((x) => <span key={x.name} className={s.roItem} data-kind={x.kind}>
          <span className={s.sw} aria-hidden="true" />{x.kind === "rest" ? x.short : x.name} <b>{pct(x.pct, l)}</b>
        </span>)}
      </> : <>
        <span className={`${s.quiet} ${s.wideOnly}`}>{t("Width is the bank's share of assets, height is the owner's stake. Point at a bank for the detail.", "Genişlik bankanın varlık payı, yükseklik ortağın payı. Ayrıntı için bir bankanın üzerine gelin.")}</span>
        <span className={`${s.quiet} ${s.phoneOnly}`}>{t("Thickness is the bank's share of assets, length is the owner's stake. Tap a bank for the detail.", "Kalınlık bankanın varlık payı, uzunluk ortağın payı. Ayrıntı için bir bankaya dokunun.")}</span>
      </>}
    </div>

    <div ref={box} className={s.mosaic} data-highlight={kind ?? undefined} data-hot={hot ? "" : undefined} onPointerLeave={(e) => { if (e.pointerType === "mouse") setHot(null); }}>
      {groups.map((g) => <div key={g.k} className={s.group} style={{ ["--w" as string]: g.banks.reduce((n, b) => n + b.weight, 0) }}>
        <div className={s.cols}>
          {g.banks.map((b) => {
            const w = (W * b.weight) / 100 - 2, h = b.weight * PHONE_SCALE;
            const mark = w >= 19, name = measure(b.name) <= w;
            return <a key={b.ticker} href={`#bank-${b.ticker}`} className={s.col} data-on={hot === b.ticker ? "" : undefined}
              style={{ ["--w" as string]: b.weight }}
              aria-label={`${b.name}: ${b.segments.map((x) => `${x.name} ${pct(x.pct, l)}`).join(", ")}`}
              onPointerEnter={(e) => { if (e.pointerType === "mouse") setHot(b.ticker); }} onFocus={() => setHot(b.ticker)} onBlur={() => setHot(null)}
              onClick={(e) => { if (matchMedia("(max-width: 767px)").matches) { e.preventDefault(); setHot(b.ticker); } }}>
              <span className={`${s.cap} ${s.wideOnly}`}>{mark && <BankMark ticker={b.ticker} size={20} />}{name && <span>{b.name}</span>}</span>
              <span className={`${s.cap} ${s.phoneOnly}`}>{h >= 17 && <><BankMark ticker={b.ticker} size={16} /><span>{b.name}</span></>}</span>
              <span className={s.stack}>
                {b.segments.map((x) => <span key={x.name} className={s.part} data-kind={x.kind} style={{ flexGrow: x.pct }}>
                  <span className={s.wideOnly}>{wideLabel(x.name, x.short, x.pct, w)}</span>
                  <span className={s.phoneOnly}>{phoneLabel(x.name, x.short, x.pct, h)}</span>
                </span>)}
              </span>
            </a>;
          })}
        </div>
        <p className={s.groupName}><b>{groupName[g.k]}</b><span>{t(`${g.banks.length} ${g.banks.length === 1 ? "bank" : "banks"}`, `${g.banks.length} banka`)}</span></p>
      </div>)}
    </div>
  </div>;
}
