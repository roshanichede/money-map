"use client";

import { useCallback, useEffect, useState } from "react";

import { api, type Trip, type TripDetail, type Txn } from "@/lib/api";
import { categoryLabel, shortDate } from "@/lib/format";
import { CategoryIcon } from "./CategoryIcon";

const cash = (pence: number, currency: string) =>
  new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-GB", { style: "currency", currency, maximumFractionDigits: 0 })
    .format(Math.round(pence / 100));
const exact = (pence: number, currency: string) =>
  new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-GB", { style: "currency", currency }).format(pence / 100);

function NewTrip({ onSaved }: { onSaved: (msg: string) => void }) {
  const [name, setName] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [preview, setPreview] = useState<{ payments: number; total_pence: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!start || !end) return;
    const t = setTimeout(() => api.tripPreview(start, end).then(setPreview).catch(() => setPreview(null)), 200);
    return () => clearTimeout(t);
  }, [start, end]);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      const r = await api.createTrip(name || "Trip", start, end);
      onSaved(`Saved ${r.name}: ${r.payments} ${r.payments === 1 ? "payment" : "payments"}.`);
      setName(""); setStart(""); setEnd(""); setPreview(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" aria-labelledby="newtrip-h">
      <div className="card-head">
        <h2 id="newtrip-h">Mark a trip or event</h2>
        <p>Spending between the dates is grouped so you see what it cost. Rent, bills and subscriptions stay out.</p>
      </div>
      <div className="trip-form">
        <label>Name<input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Lisbon, Diwali, Sam's wedding" maxLength={80} /></label>
        <label>From<input className="input" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>
        <label>To<input className="input" type="date" value={end} min={start || undefined} onChange={(e) => setEnd(e.target.value)} /></label>
        <button className="btn btn-primary" disabled={!start || !end || busy} onClick={save}>{busy ? "Saving…" : "Save"}</button>
      </div>
      {preview && start && end && (
        <p className="small muted" style={{ margin: "10px 0 0" }}>
          {preview.payments ? `${preview.payments} ${preview.payments === 1 ? "payment" : "payments"} in those dates.` : "No spending in those dates yet: it joins when you upload that statement."}
        </p>
      )}
      {error && <div className="error-box" style={{ marginTop: 10 }}>{error}</div>}
      <p className="small muted" style={{ margin: "10px 0 0" }}>Or just tell MoneyMap: “I went to Lisbon from 2nd to 8th November”.</p>
    </section>
  );
}

function Row({ t, action, onAction, currency }: { t: Txn; action: string; onAction: () => void; currency: string }) {
  return (
    <li>
      <span className="trip-row">
        <CategoryIcon category={t.category} size={15} />
        <span className="num quiet">{shortDate(t.date)}</span>
        <span className="trip-payee" title={t.description}>{t.merchant}<span className="muted small"> · {categoryLabel(t.category)}</span></span>
      </span>
      <span className="trip-row">
        <span className="num">{exact(-t.amount_pence, currency)}</span>
        <button className="btn btn-ghost small" onClick={onAction}>{action}</button>
      </span>
    </li>
  );
}

function TripCard({ trip, onChanged }: { trip: Trip; onChanged: (msg?: string) => void }) {
  const [detail, setDetail] = useState<TripDetail | null>(null);
  const [open, setOpen] = useState(false);
  const money = trip.by_currency[0];
  const currency = money?.currency ?? "GBP";
  const max = Math.max(...(money?.categories.map((c) => c.pence) ?? [1]), 1);

  async function toggle() {
    if (!open && !detail) setDetail(await api.trip(trip.id));
    setOpen(!open);
  }
  async function move(add: number[], remove: number[]) {
    setDetail(await api.moveTrip(trip.id, add, remove));
    onChanged();
  }

  return (
    <section className="card trip-card" aria-label={trip.name}>
      <div className="trip-head">
        <div>
          <h2>{trip.name}</h2>
          <p className="muted small" style={{ margin: 0 }}>
            {shortDate(trip.start)} to {shortDate(trip.end)} · {trip.days} {trip.days === 1 ? "day" : "days"} · {trip.payments} {trip.payments === 1 ? "payment" : "payments"}
          </p>
        </div>
        <div className="trip-total num">{trip.by_currency.map((m) => cash(m.total_pence, m.currency)).join(" + ") || cash(0, currency)}</div>
      </div>
      {money && money.categories.length > 0 && (
        <div className="trip-cats">
          {money.categories.slice(0, 5).map((c) => (
            <div key={c.category} className="trip-cat">
              <span>{categoryLabel(c.category)}</span><span className="num">{cash(c.pence, currency)}</span>
              <span className="bar"><i style={{ width: `${(c.pence / max) * 100}%` }} /></span>
            </div>
          ))}
        </div>
      )}
      <div className="card-foot">
        <button className="btn-link small" onClick={toggle}>{open ? "Hide payments" : "See and change payments"}</button>
        <button className="btn btn-ghost small" onClick={async () => { await api.deleteTrip(trip.id); onChanged(`Removed ${trip.name}. Its payments are untouched.`); }}>Delete trip</button>
      </div>
      {open && detail && (
        <div className="trip-detail">
          <h3 className="small">In this trip</h3>
          <ul className="rule-list">
            {detail.transactions.map((t) => <Row key={t.id} t={t} currency={currency} action="Take out" onAction={() => move([], [t.id])} />)}
          </ul>
          {detail.nearby.length > 0 && (
            <>
              <h3 className="small">Around those dates (a visa, the taxi home?)</h3>
              <ul className="rule-list">
                {detail.nearby.map((t) => <Row key={t.id} t={t} currency={currency} action="Add" onAction={() => move([t.id], [])} />)}
              </ul>
            </>
          )}
        </div>
      )}
    </section>
  );
}

export function Trips({ onToast }: { onToast: (msg: string) => void }) {
  const [trips, setTrips] = useState<Trip[] | null>(null);
  const load = useCallback(() => { api.trips().then(setTrips).catch(() => setTrips([])); }, []);
  useEffect(load, [load]);
  const changed = (msg?: string) => { if (msg) onToast(msg); load(); };
  return (
    <div className="stack">
      <NewTrip onSaved={changed} />
      {trips === null ? <div className="skeleton" aria-busy="true" /> : trips.length === 0 ? (
        <p className="quiet">No trips yet. Mark one above, like a holiday, a festival or a wedding.</p>
      ) : trips.map((t) => <TripCard key={t.id} trip={t} onChanged={changed} />)}
    </div>
  );
}
