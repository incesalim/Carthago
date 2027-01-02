"use client";

import Link from "next/link";
import { Fragment, useEffect, useState } from "react";
import BankMark from "@/app/components/BankMark";
import { useText } from "@/i18n/use-text";
import { OWNER_KINDS, type OwnedBank, type OwnerKind } from "@/app/lib/ownership-kinds";
import { pct, pctPoss, type Lang } from "./format";
import s from "./ownership.module.css";

type Sort = "owner" | "size" | "stake";
/** A filing this old is still valid, but the reader should see its age. */
const OLD_YEARS = 4;
const PREFIX = "#bank-";

export default function Register({ banks, lines, initialOpen, year, weighted }: {
  banks: OwnedBank[];
  lines: { id: string; name: string }[];
  initialOpen?: string;
  /** Year of the newest filing, to judge a filing's age by. */
  year: number;
  weighted: boolean;
}) {
  const tx = useText();
  const l: Lang = tx.locale === "tr" ? "tr" : "en";
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const [filter, setFilter] = useState<OwnerKind | "all">("all");
  const [sort, setSort] = useState<Sort>("owner");
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set(initialOpen ? [initialOpen] : []));

  // A bank in the area chart links to #bank-TICKER: its row opens here.
  useEffect(() => {
    const show = (ticker: string) => {
      if (!banks.some((b) => b.ticker === ticker)) return;
      setFilter("all");
      setOpen((o) => new Set(o).add(ticker));
      requestAnimationFrame(() => document.getElementById(`bank-${ticker}`)?.scrollIntoView({ block: "center" }));
    };
    const fromHash = () => { if (location.hash.startsWith(PREFIX)) show(location.hash.slice(PREFIX.length)); };
    if (location.hash) fromHash(); else if (initialOpen) show(initialOpen);
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, [banks, initialOpen]);

  const toggle = (ticker: string) => {
    const next = new Set(open);
    if (!next.delete(ticker)) next.add(ticker);
    // Closing the linked row clears the link, so choosing the bank again reopens it.
    else if (location.hash === PREFIX + ticker) history.replaceState(history.state, "", location.pathname + location.search);
    setOpen(next);
  };

  const kindName = { state: t("State", "Devlet"), private: t("Domestic private", "Yerli özel"), foreign: t("Foreign", "Yabancı") };
  const shown = banks.filter((b) => filter === "all" || b.kind === filter);
  const row = (b: OwnedBank) => <Row key={b.ticker} b={b} lines={lines} open={open.has(b.ticker)} onToggle={() => toggle(b.ticker)} l={l} year={year} weighted={weighted} />;

  return <div>
    <div className={s.controls}>
      <Choice label={t("Kind of owner", "Ortak türü")} value={filter} onChange={setFilter}
        options={[["all", t("All", "Tümü")], ...OWNER_KINDS.map((k) => [k, kindName[k]] as [OwnerKind, string])]} />
      <Choice label={t("Order", "Sıralama")} value={sort} onChange={setSort}
        options={[["owner", t("By owner", "Sahibine göre")], ["size", t("By size", "Büyüklüğe göre")], ["stake", t("By largest stake", "En büyük paya göre")]]} />
    </div>
    <div className={s.regHead} aria-hidden="true">
      <span>{t("Bank", "Banka")}</span><span>{t("Largest owner", "En büyük ortak")}</span><span>{t("How the capital is split", "Sermayenin dağılımı")}</span>
      <span>{t("Its stake", "Payı")}</span><span>{t("Share of assets", "Varlık payı")}</span><span>{t("KAP filing", "KAP bildirimi")}</span><span />
    </div>
    {sort === "owner"
      ? OWNER_KINDS.map((k) => {
        const rows = shown.filter((b) => b.kind === k);
        if (!rows.length) return null;
        const share = rows.reduce((n, b) => n + b.weight, 0);
        return <Fragment key={k}>
          <h3 className={s.regGroup} data-kind={k}><span className={s.sw} aria-hidden="true" />{kindName[k]}
            <span className={s.quiet}>{weighted
              ? t(`${rows.length} banks, ${pct(share, l)} of assets`, `${rows.length} banka, varlıkların ${pctPoss(share, 1)}`)
              : t(`${rows.length} banks`, `${rows.length} banka`)}</span></h3>
          {rows.map(row)}
        </Fragment>;
      })
      : [...shown].sort((a, b) => (sort === "stake" ? (b.lead?.pct ?? -1) - (a.lead?.pct ?? -1) : 0) || b.weight - a.weight || a.name.localeCompare(b.name, "tr")).map(row)}
  </div>;
}

function Choice<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return <div className={s.choice} role="group" aria-label={label}>
    {options.map(([v, name]) => <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>{name}</button>)}
  </div>;
}

function Row({ b, lines, open, onToggle, l, year, weighted }: {
  b: OwnedBank; lines: { id: string; name: string }[]; open: boolean; onToggle: () => void; l: Lang; year: number; weighted: boolean;
}) {
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const filed = b.asOf?.slice(0, 4);
  const big = b.holders.filter((h) => h.pct == null || h.pct >= 0.05), small = b.holders.length - big.length;
  const date = b.asOf ? new Intl.DateTimeFormat(l === "tr" ? "tr-TR" : "en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(b.asOf)) : null;
  return <div id={`bank-${b.ticker}`} className={s.regItem}>
    <button type="button" className={s.row} aria-expanded={open} aria-controls={`detail-${b.ticker}`} onClick={onToggle}>
      <span className={s.bank}><BankMark ticker={b.ticker} size={24} />{b.name}</span>
      <span className={s.owner}>{b.lead?.name ?? "–"}{b.lead?.countryName && <small>{b.lead.countryName}</small>}</span>
      <span className={s.split} aria-hidden="true">{b.segments.map((x) => <span key={x.name} data-kind={x.kind} className={s.part} style={{ flexGrow: x.pct }} title={`${x.name} ${pct(x.pct, l)}`} />)}</span>
      <span className={`${s.num} ${s.stake}`}>{pct(b.lead?.pct ?? null, l)}</span>
      <span className={`${s.num} ${s.size}`}><span className={s.phoneOnly}>{t("assets ", "varlık payı ")}</span>{weighted && b.weight > 0 ? pct(b.weight, l) : "–"}</span>
      <span className={`${s.num} ${s.year}`} data-old={filed && year - Number(filed) > OLD_YEARS ? "" : undefined}>{filed ?? "–"}</span>
      <span className={s.chevron} aria-hidden="true">›</span>
    </button>
    {open && <div className={s.detail} id={`detail-${b.ticker}`}>
      <div>
        <h4>{t("Who owns it", "Kim sahip")}{date && ` · ${t(`KAP filing of ${date}`, `KAP bildirimi ${date}`)}`}</h4>
        {big.map((h, i) => <div key={i} className={s.line} data-kind={h.kind}>
          <span><span className={s.sw} aria-hidden="true" />{h.name}{h.split && <small> ({t("split equally: ", "yarı yarıya: ")}{h.split})</small>}</span><b>{pct(h.pct, l, 2)}</b>
        </div>)}
        {small > 0 && <p className={s.note}>{t(`${small} more with less than 0.1% each.`, `Ayrıca payı %0,1'in altında ${small} ortak.`)}</p>}
        <p className={s.note}><Link href={`/banks/${b.ticker}`}>{t(`${b.name}: bank page`, `${b.name}: banka sayfası`)}</Link></p>
      </div>
      <div>
        <h4>{t("What it owns", "Neye sahip")}{b.nCompanies > 0 && ` · ${t(`${b.nCompanies} companies`, `${b.nCompanies} şirket`)}`}</h4>
        {b.nCompanies === 0 && <p className={s.note}>{t("Its KAP form carries no list of subsidiaries.", "KAP formunda iştirak listesi yok.")}</p>}
        {[...lines.map((x) => ({ name: x.name, list: b.companies[x.id] })), { name: t("Shared institutions", "Ortak kurumlar"), list: b.joint }].map((g) => g.list?.length
          ? <div key={g.name} className={s.pair}><span>{g.name}</span><span>{g.list.map((c, i) => <Fragment key={i}>{i > 0 && ", "}{c.name}{c.pct != null && <small> {pct(c.pct, l)}</small>}</Fragment>)}</span></div>
          : null)}
      </div>
    </div>}
  </div>;
}
