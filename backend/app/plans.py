"""Trips and splits: the two things a category alone can't say.

Trips: "I was in Turkey from 2 to 8 November". Spending between those dates (not rent, bills or subscriptions,
which happen whether you travel or not) is grouped as one trip, so you can see what it cost. Categories don't
change: a meal in Istanbul is still Eating out. New statements that fall in a trip's dates join it automatically.

Splits: "I paid £77 for tickets, my share was £35, Ridge owes me £42". A positive row in the same category stands
for Ridge's share, so every total counts only your £35. When Ridge pays you back, the real payment takes that row's
place: it's counted as paid back in the same category, and the stand-in shrinks or goes.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .categories import INCOME_CATEGORIES, NEUTRAL
from .models import Account, Dismissed, Split, SplitRepayment, Transaction, Trip, Upload

NOT_TRIP = {"Rent & housing", "Bills & utilities", "Subscriptions", "Transfers", "Card repayments", "Salary",
            "Other income", "From people"}


# ---------- trips ----------

def _removed_key(trip_id: int, txn_id: int) -> str:
    return f"trip-removed|{trip_id}|{txn_id}"


def trip_candidates(session: Session, user_id: int, start: date, end: date) -> list[Transaction]:
    return list(session.scalars(select(Transaction).where(
        Transaction.user_id == user_id, Transaction.date >= start, Transaction.date <= end,
        Transaction.amount_pence < 0, Transaction.category.not_in(NOT_TRIP),
        Transaction.transfer_pair_id.is_(None)).order_by(Transaction.date)))


def assign_trips(session: Session, user_id: int) -> int:
    """Put spending inside each trip's dates into it (unless you took it out, or it's in another trip)."""
    removed = set(session.scalars(select(Dismissed.key).where(Dismissed.user_id == user_id,
                                                               Dismissed.key.startswith("trip-removed|"))))
    added = 0
    for trip in session.scalars(select(Trip).where(Trip.user_id == user_id).order_by(Trip.id)):
        for t in trip_candidates(session, user_id, trip.start, trip.end):
            if t.trip_id is None and _removed_key(trip.id, t.id) not in removed:
                t.trip_id = trip.id
                added += 1
    return added


def create_trip(session: Session, user_id: int, name: str, start: date, end: date) -> Trip:
    trip = Trip(user_id=user_id, name=name.strip()[:80] or "Trip", start=min(start, end), end=max(start, end))
    session.add(trip)
    session.flush()
    assign_trips(session, user_id)
    session.commit()
    return trip


def delete_trip(session: Session, user_id: int, trip_id: int) -> None:
    for t in session.scalars(select(Transaction).where(Transaction.user_id == user_id, Transaction.trip_id == trip_id)):
        t.trip_id = None
    session.execute(delete(Dismissed).where(Dismissed.user_id == user_id,
                                            Dismissed.key.startswith(f"trip-removed|{trip_id}|")))
    session.execute(delete(Trip).where(Trip.id == trip_id, Trip.user_id == user_id))
    session.commit()


def move_into_trip(session: Session, user_id: int, trip: Trip, add: list[int], remove: list[int]) -> None:
    for t in session.scalars(select(Transaction).where(Transaction.user_id == user_id, Transaction.id.in_(add))):
        t.trip_id = trip.id
        session.execute(delete(Dismissed).where(Dismissed.user_id == user_id,
                                                Dismissed.key == _removed_key(trip.id, t.id)))
    for t in session.scalars(select(Transaction).where(Transaction.user_id == user_id, Transaction.id.in_(remove),
                                                       Transaction.trip_id == trip.id)):
        t.trip_id = None
        session.add(Dismissed(user_id=user_id, key=_removed_key(trip.id, t.id)))
    session.commit()


def trip_summary(session: Session, trip: Trip, with_rows: bool = False) -> dict:
    rows = list(session.scalars(select(Transaction).where(Transaction.trip_id == trip.id).order_by(Transaction.date)))
    currency = {a.id: a.currency for a in session.scalars(select(Account).where(Account.user_id == trip.user_id))}
    totals: dict[str, dict] = {}
    for t in rows:
        cur = totals.setdefault(currency.get(t.account_id, "GBP"), {"total_pence": 0, "categories": defaultdict(int),
                                                                    "payees": defaultdict(int)})
        cur["total_pence"] -= t.amount_pence
        cur["categories"][t.category] -= t.amount_pence
        cur["payees"][t.merchant] -= t.amount_pence
    by_currency = [{"currency": c, "total_pence": v["total_pence"],
                    "categories": sorted(({"category": k, "pence": p} for k, p in v["categories"].items() if p),
                                         key=lambda x: -x["pence"]),
                    "top_payees": sorted(({"payee": k, "pence": p} for k, p in v["payees"].items() if p),
                                         key=lambda x: -x["pence"])[:5]}
                   for c, v in totals.items()]
    out = {"id": trip.id, "name": trip.name, "start": trip.start.isoformat(), "end": trip.end.isoformat(),
           "days": (trip.end - trip.start).days + 1, "payments": len(rows), "by_currency": by_currency}
    if with_rows:
        from .insights import txn_dict

        out["transactions"] = [txn_dict(t) for t in rows]
        # Nearby spending that isn't in the trip: the taxi home the day after, a visa bought a week before.
        near = trip_candidates(session, trip.user_id, trip.start - timedelta(days=14), trip.end + timedelta(days=3))
        out["nearby"] = [txn_dict(t) for t in near if t.trip_id != trip.id][-40:]
    return out


# "Turkey trip from 2nd to 8th November", "I was in Goa 3-9 Jan", "Diwali from 20 Oct to 25 Oct"
_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                       "dec"], 1)}
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
_RANGE = re.compile(rf"{_DAY}(?:\s+{_MON})?\s*(?:-|–|to|till|until|and)\s*{_DAY}\s+{_MON}(?:\s+(\d{{4}}))?", re.I)
_TRIP = re.compile(r"\b(trip|holiday|vacation|travel(?:led)?|went to|visit(?:ed)?|was in|were in|festival|wedding|"
                   r"event|diwali|christmas|garba|navratri)\b", re.I)
_NAME = [re.compile(r"\b(?:to|in|visit(?:ed)?|at)\s+([A-Z][\w'-]+(?:\s+[A-Z][\w'-]+)?)"),
         re.compile(r"\b([A-Z][\w'-]+(?:\s+[A-Z][\w'-]+)?)\s+(?:trip|holiday|vacation|wedding|festival)\b", re.I)]


def parse_trip(message: str, today: date) -> dict | None:
    """A trip or event with dates, from a sentence. None when the sentence isn't about one."""
    if not _TRIP.search(message):
        return None
    m = _RANGE.search(message)
    if not m:
        return None
    d1, m1, d2, m2, year = m.groups()
    mon2 = _MONTHS[m2[:3].lower()]
    mon1 = _MONTHS[m1[:3].lower()] if m1 else mon2
    y = int(year) if year else today.year
    try:
        end = date(y, mon2, int(d2))
        start = date(y if mon1 <= mon2 else y - 1, mon1, int(d1))
    except ValueError:
        return None
    if not year and start > today:  # "2 to 8 November" said in March means last November
        start, end = start.replace(year=start.year - 1), end.replace(year=end.year - 1)
    name = ""
    for rx in _NAME:
        nm = rx.search(message)
        if nm and nm.group(1).lower() not in {"i", "the", "a", "my", "from", "between"} \
                and not _MONTHS.get(nm.group(1)[:3].lower()):
            name = nm.group(1).strip()
            break
    if not name:
        word = _TRIP.search(message).group(1)
        name = word.title() if word.lower() in {"diwali", "christmas", "garba", "navratri"} else "Trip"
    return {"name": name.title() if name.islower() else name, "start": start.isoformat(), "end": end.isoformat()}


# ---------- splits ----------

def _share_upload(session: Session, user_id: int, account_id: int) -> Upload:
    up = session.scalar(select(Upload).where(Upload.user_id == user_id, Upload.account_id == account_id,
                                             Upload.source_format == "splits"))
    if up is None:
        up = Upload(user_id=user_id, account_id=account_id, filename="Shares others owe you", source_format="splits",
                    reconciled="not_checked", reconciliation_note="Other people's shares of payments you made.")
        session.add(up)
        session.flush()
    return up


def create_split(session: Session, user_id: int, txn: Transaction, person: str, owed: int, note: str = "") -> Split:
    if txn.amount_pence >= 0:
        raise ValueError("Only a payment you made can be split.")
    if not 0 < owed <= -txn.amount_pence:
        raise ValueError("What they owe has to be more than nothing and no more than the payment.")
    if txn.txn_type == "SHARE" or session.scalar(select(Split).where(Split.txn_id == txn.id)):
        raise ValueError("This payment is already split. Remove the split first to change it.")
    person = " ".join(person.split())[:80] or "Someone"
    share = Transaction(user_id=user_id, account_id=txn.account_id, upload_id=_share_upload(session, user_id, txn.account_id).id,
                        date=txn.date, description=f"{person}'s share of {txn.merchant}", merchant=person,
                        merchant_key=f"SHARE {person.upper()}", txn_type="SHARE", amount_pence=owed,
                        category=txn.category, category_source="manual", dedupe_key=f"share:{txn.id}",
                        trip_id=txn.trip_id)
    session.add(share)
    session.flush()
    split = Split(user_id=user_id, txn_id=txn.id, share_txn_id=share.id, person=person, owed_pence=owed, note=note[:120])
    session.add(split)
    session.commit()
    return split


def remove_split(session: Session, split: Split) -> None:
    for r in session.scalars(select(SplitRepayment).where(SplitRepayment.split_id == split.id)):
        t = session.get(Transaction, r.txn_id)
        if t is not None and t.category_source == "manual":
            t.category, t.category_source = "From people", "rule"  # back to an unexplained payment from a person
    if split.share_txn_id:
        session.execute(delete(Transaction).where(Transaction.id == split.share_txn_id))
    session.execute(delete(SplitRepayment).where(SplitRepayment.split_id == split.id))
    session.delete(split)
    session.commit()


def link_repayment(session: Session, split: Split, txn: Transaction) -> None:
    if txn.amount_pence <= 0:
        raise ValueError("A repayment is money coming in.")
    if session.scalar(select(SplitRepayment).where(SplitRepayment.txn_id == txn.id)):
        raise ValueError("That payment is already linked to a split.")
    original = session.get(Transaction, split.txn_id)
    session.add(SplitRepayment(split_id=split.id, txn_id=txn.id, amount_pence=txn.amount_pence))
    # The real money replaces the stand-in: paid back in the same category, so the total stays at your share.
    txn.category, txn.category_source = original.category, "manual"
    share = session.get(Transaction, split.share_txn_id) if split.share_txn_id else None
    if share is not None:
        share.amount_pence -= txn.amount_pence
        if share.amount_pence <= 0:
            session.delete(share)
            split.share_txn_id = None
    session.commit()


def _name_words(person: str) -> list[str]:
    return [w for w in re.split(r"\s+", person.upper()) if len(w) >= 3]


def splits_overview(session: Session, user_id: int) -> dict:
    splits = list(session.scalars(select(Split).where(Split.user_id == user_id).order_by(Split.id.desc())))
    repaid: dict[int, int] = defaultdict(int)
    for r in session.scalars(select(SplitRepayment).join(Split, Split.id == SplitRepayment.split_id)
                             .where(Split.user_id == user_id)):
        repaid[r.split_id] += r.amount_pence
    used = set(session.scalars(select(SplitRepayment.txn_id).join(Split, Split.id == SplitRepayment.split_id)
                               .where(Split.user_id == user_id)))
    incoming = [t for t in session.scalars(select(Transaction).where(
        Transaction.user_id == user_id, Transaction.amount_pence > 0, Transaction.txn_type != "SHARE",
        Transaction.transfer_pair_id.is_(None)).order_by(Transaction.date)) if t.id not in used
        and t.category not in INCOME_CATEGORIES - {"Other income"}]
    open_, settled = [], []
    for s in splits:
        txn = session.get(Transaction, s.txn_id)
        if txn is None:
            continue
        left = s.owed_pence - repaid[s.id]
        row = {"id": s.id, "person": s.person, "note": s.note, "owed_pence": s.owed_pence, "repaid_pence": repaid[s.id],
               "left_pence": max(left, 0), "date": txn.date.isoformat(), "payment": txn.merchant,
               "paid_pence": -txn.amount_pence, "your_share_pence": -txn.amount_pence - s.owed_pence,
               "category": txn.category, "account_id": txn.account_id}
        if left > 0:
            words = _name_words(s.person)
            maybe = [t for t in incoming if t.date >= txn.date and t.account_id is not None
                     and any(w in t.description.upper() for w in words)]
            exact = [t for t in maybe if t.amount_pence == left]
            row["suggested"] = [{"id": t.id, "date": t.date.isoformat(), "description": t.description,
                                 "amount_pence": t.amount_pence} for t in (exact or maybe)[:3]]
            open_.append(row)
        else:
            settled.append(row)
    owed_by: dict[str, int] = defaultdict(int)
    for r in open_:
        owed_by[r["person"]] += r["left_pence"]
    return {"open": open_, "settled": settled[:30],
            "owed_to_you": [{"person": p, "pence": v} for p, v in sorted(owed_by.items(), key=lambda kv: -kv[1])],
            "total_owed_pence": sum(owed_by.values()), "neutral": sorted(NEUTRAL)}
