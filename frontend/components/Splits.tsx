"use client";

import { useCallback, useEffect, useState } from "react";

import { api, type SplitRow, type Splits as SplitsData } from "@/lib/api";
import { categoryLabel, money, shortDate } from "@/lib/format";

function OpenSplit({ s, onChanged }: { s: SplitRow; onChanged: (msg?: string) => void }) {
  const [busy, setBusy] = useState(false);
  async function link(txnId: number) {
    setBusy(true);
    try { await api.repaid(s.id, txnId); onChanged(`Marked as paid back by ${s.person}.`); } finally { setBusy(false); }
  }
  return (
    <li className="split-row">
      <div className="split-main">
        <div>
          <b>{s.person}</b> owes you <b className="num">{money(s.left_pence)}</b>
          {s.repaid_pence > 0 && <span className="muted small"> (paid {money(s.repaid_pence)} of {money(s.owed_pence)})</span>}
          <span className="muted small" style={{ display: "block" }}>
            {s.payment}, {shortDate(s.date)}: you paid {money(s.paid_pence)}, your share {money(s.your_share_pence)} · {categoryLabel(s.category)}
          </span>
        </div>
        <button className="btn btn-ghost small" disabled={busy}
                onClick={async () => { await api.deleteSplit(s.id); onChanged("Split removed: the full payment counts as yours again."); }}>
          Remove
        </button>
      </div>
      {s.suggested && s.suggested.length > 0 && (
        <div className="split-suggest">
          <span className="small">Did they pay you back with this?</span>
          {s.suggested.map((t) => (
            <button key={t.id} className="btn small" disabled={busy} onClick={() => link(t.id)}>
              {shortDate(t.date)} · {money(t.amount_pence)} · Yes
            </button>
          ))}
        </div>
      )}
    </li>
  );
}

export function Splits({ onToast }: { onToast: (msg: string) => void }) {
  const [data, setData] = useState<SplitsData | null>(null);
  const load = useCallback(() => { api.splits().then(setData).catch(() => setData(null)); }, []);
  useEffect(load, [load]);
  const changed = (msg?: string) => { if (msg) onToast(msg); load(); };
  if (!data) return <div className="skeleton" aria-busy="true" />;
  return (
    <div className="stack">
      <section className="card" aria-labelledby="owed-h">
        <div className="card-head">
          <h2 id="owed-h">Owed to you</h2>
          <p>When you pay for others too, only your share counts as your spending.</p>
        </div>
        <div className="owed-total num">{money(data.total_owed_pence)}</div>
        {data.owed_to_you.length > 0 && (
          <div className="owed-people">
            {data.owed_to_you.map((p) => <span key={p.person} className="tag">{p.person}: {money(p.pence)}</span>)}
          </div>
        )}
        <p className="small muted" style={{ margin: "12px 0 0" }}>
          To split a payment, find it in <b>Transactions</b> and press <b>Split</b>. When they pay you back, MoneyMap
          spots it here and asks.
        </p>
      </section>
      {data.open.length > 0 && (
        <section className="card" aria-labelledby="open-h">
          <div className="card-head"><h2 id="open-h">Waiting to be paid back</h2></div>
          <ul className="rule-list">{data.open.map((s) => <OpenSplit key={s.id} s={s} onChanged={changed} />)}</ul>
        </section>
      )}
      {data.settled.length > 0 && (
        <section className="card" aria-labelledby="settled-h">
          <div className="card-head"><h2 id="settled-h">Paid back</h2></div>
          <ul className="rule-list">
            {data.settled.map((s) => (
              <li key={s.id}>
                <span>{s.person} paid back {money(s.owed_pence)}
                  <span className="muted small" style={{ display: "block" }}>{s.payment}, {shortDate(s.date)} · your share {money(s.your_share_pence)}</span>
                </span>
                <button className="btn btn-ghost small" onClick={async () => { await api.deleteSplit(s.id); changed("Split removed."); }}>Remove</button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
