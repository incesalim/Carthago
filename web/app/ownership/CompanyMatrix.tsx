"use client";

import { useState } from "react";
import BankMark from "@/app/components/BankMark";
import { useText } from "@/i18n/use-text";
import type { OwnedBank } from "@/app/lib/ownership-kinds";
import { pct, type Lang } from "./format";
import s from "./ownership.module.css";

const SHORT: Record<string, string> = { KLNMA: "Kalkınma Yat.", AKTIF: "Aktif Bank" };
const count = (b: OwnedBank) => Object.values(b.companies).reduce((n, c) => n + c.length, 0);

/** Which bank owns a company in which line of business: a dot per company. */
export default function CompanyMatrix({ banks, lines }: { banks: OwnedBank[]; lines: { id: string; name: string; banks: number }[] }) {
  const tx = useText();
  const l: Lang = tx.locale === "tr" ? "tr" : "en";
  const t = (en: string, tr: string) => (l === "tr" ? tr : en);
  const first = banks[0];
  const [sel, setSel] = useState(() => ({
    bank: first.ticker,
    line: lines.filter((x) => first.companies[x.id]).sort((a, b) => first.companies[b.id].length - first.companies[a.id].length)[0].id,
  }));
  const bank = banks.find((b) => b.ticker === sel.bank)!;
  const most = Math.max(...banks.flatMap((b) => Object.values(b.companies).map((c) => c.length)));

  return <>
    <div className={s.matrixBox}>
      <table className={s.matrix}>
        <thead><tr><th scope="col"><span className="sr-only">{t("Bank", "Banka")}</span></th>{lines.map((x) => <th key={x.id} scope="col">{x.name}</th>)}<th scope="col" className={s.total}>{t("Total", "Toplam")}</th></tr></thead>
        <tbody>{banks.map((b) => <tr key={b.ticker}>
          <th scope="row"><span className={s.bank}><BankMark ticker={b.ticker} size={20} />{SHORT[b.ticker] ?? b.name}</span></th>
          {lines.map((x) => {
            const list = b.companies[x.id];
            const pick = () => setSel({ bank: b.ticker, line: x.id });
            return <td key={x.id}>{list && <button type="button" aria-pressed={sel.bank === b.ticker && sel.line === x.id}
              aria-label={`${b.name}, ${x.name}: ${list.map((c) => `${c.name} ${pct(c.pct, l)}`).join(", ")}`}
              onMouseEnter={pick} onFocus={pick} onClick={pick}>
              {list.map((c, i) => <span key={i} className={s.dot} data-minor={c.pct != null && c.pct >= 50 ? undefined : ""} />)}
            </button>}</td>;
          })}
          <td className={s.num}>{count(b)}</td>
        </tr>)}</tbody>
        <tfoot><tr><th scope="row">{t("Banks", "Banka sayısı")}</th>{lines.map((x) => <td key={x.id}>{x.banks}</td>)}<td /></tr></tfoot>
      </table>
      <aside className={s.panel} style={{ minHeight: 84 + most * 34 }}>
        <h3><BankMark ticker={bank.ticker} size={22} />{bank.name}</h3>
        <p>{lines.find((x) => x.id === sel.line)!.name}</p>
        {bank.companies[sel.line].map((c, i) => <div key={i} className={s.line}><span>{c.name}</span><b>{pct(c.pct, l)}</b></div>)}
      </aside>
    </div>
    <div className={s.lineList}>
      {lines.filter((x) => x.banks > 0).map((x) => {
        const owners = banks.filter((b) => b.companies[x.id]);
        return <details key={x.id}>
          <summary><span>{x.name}</span><span className={s.quiet}>{t(`${owners.length} ${owners.length === 1 ? "bank" : "banks"}`, `${owners.length} banka`)}</span>
            <span className={s.marks}>{owners.map((b) => <span key={b.ticker} title={b.name}><BankMark ticker={b.ticker} size={22} /><span className="sr-only">{b.name}</span></span>)}</span></summary>
          {owners.flatMap((b) => b.companies[x.id].map((c, i) => <div key={`${b.ticker}${i}`} className={s.line}><span><BankMark ticker={b.ticker} size={16} />{c.name}</span><b>{pct(c.pct, l)}</b></div>))}
        </details>;
      })}
    </div>
  </>;
}
