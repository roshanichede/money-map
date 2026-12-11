#!/usr/bin/env python3
"""MoneyMap: read bank statements and work out where the money went.

    python analyse.py STATEMENT [STATEMENT ...] [--rules moneymap-rules.json] [--out OUTPUT_FOLDER]

Reads CSV, Excel (.xlsx/.xls) and PDF statements from UK banks (Lloyds, Barclays, HSBC, Monzo, Starling,
Nationwide, Santander...) and Indian banks (HDFC, ICICI, SBI, Axis, Kotak...). Writes, into OUTPUT_FOLDER:

  moneymap-dashboard.html   a self-contained page: months, where it went, money in, regular payments
  moneymap-data.json        every figure on that page, for answering questions without re-reading files
  moneymap-transactions.csv every transaction with the category it was given

Every number is calculated here, in code, from the statement rows. Nothing is estimated.
Prints a short JSON report to stdout: files read, files that failed and why, months covered, and the
payees still unsorted (the questions worth asking the person).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from moneymap_engine import money  # noqa: E402
from moneymap_engine.categories import (  # noqa: E402
    CATEGORIES, INCOME_CATEGORIES, NEUTRAL, OTHER_INCOME_RE, PAY_CODES, categorise, is_company, money_in_kind,
    split_code,
)
from moneymap_engine.merchants import mask_numbers, normalise  # noqa: E402
from moneymap_engine.parsers import ParseError, parse_statement  # noqa: E402
from moneymap_engine.recurring import detect_recurring  # noqa: E402

MIN_PAY = {"GBP": 30_000, "INR": 1_500_000, "EUR": 30_000, "USD": 30_000}


@dataclass
class Txn:
    id: int
    date: date
    description: str
    amount_pence: int
    balance_pence: int | None
    txn_type: str
    source: str
    currency: str
    merchant_key: str = ""
    merchant: str = ""
    category: str = "Other"
    sorted_by: str = "MoneyMap"  # MoneyMap | your rule | you
    transfer: bool = False


# ---------- reading ----------

def is_credit_card(filename: str, result) -> bool:
    """Card exports rarely have a running balance and show repayments as "PAYMENT RECEIVED"."""
    has_balance = any(t.balance_pence is not None for t in result.transactions)
    text = " ".join(t.description for t in result.transactions[:300]).upper()
    if re.search(r"CREDIT.?CARD|\bCARD\b|AMEX|BARCLAYCARD", filename.upper()):
        return True
    return not has_balance and bool(re.search(r"PAYMENT RECEIVED|PAYMENT - THANK|PAYMENT THANK YOU", text))


def fix_card_signs(result) -> bool:
    """Card exports usually list purchases as positive; flip so money out is negative."""
    if any(t.balance_pence is not None for t in result.transactions):
        return False
    if sum(t.amount_pence > 0 for t in result.transactions) > len(result.transactions) / 2:
        for t in result.transactions:
            t.amount_pence = -t.amount_pence
        return True
    return False


def read_files(paths: list[Path]) -> tuple[list[Txn], list[dict]]:
    txns: list[Txn] = []
    report = []
    seen: set[tuple] = set()
    for path in paths:
        try:
            result = parse_statement(path.name, path.read_bytes())
        except ParseError as exc:
            report.append({"file": path.name, "ok": False, "why": str(exc)})
            continue
        except Exception as exc:  # noqa: BLE001 - any unreadable file is reported, never fatal
            report.append({"file": path.name, "ok": False, "why": f"Couldn't read this file ({type(exc).__name__})."})
            continue
        cur = result.currency or "GBP"
        card = is_credit_card(path.name, result)
        flipped = card and fix_card_signs(result)
        added = dupes = 0
        for p in result.transactions:
            key = (p.date, p.amount_pence, p.description.strip().upper(), p.balance_pence)
            if key in seen:  # the same row in two overlapping statements
                dupes += 1
                continue
            seen.add(key)
            desc = mask_numbers(p.description)
            mkey, merchant = normalise(desc)
            txns.append(Txn(len(txns) + 1, p.date, desc, p.amount_pence, p.balance_pence, p.txn_type or "",
                            path.name, cur, mkey, merchant))
            added += 1
        report.append({"file": path.name, "ok": True, "bank": result.bank or "unknown", "currency": cur,
                       "kind": "credit card" if card else "bank account", "card_signs_flipped": flipped,
                       "transactions": added, "duplicates_skipped": dupes,
                       "from": min((p.date for p in result.transactions), default=None),
                       "to": max((p.date for p in result.transactions), default=None),
                       "warnings": result.warnings or []})
    txns.sort(key=lambda t: (t.date, t.id))
    return txns, report


# ---------- sorting ----------

def link_transfers(txns: list[Txn]) -> None:
    """Money leaving one of your statements and arriving in another (same amount, within 3 days) is your own
    money moving, not spending or income."""
    outs = [t for t in txns if t.amount_pence < 0]
    ins = defaultdict(list)
    for t in txns:
        if t.amount_pence > 0:
            ins[t.amount_pence].append(t)
    for o in outs:
        for i in ins.get(-o.amount_pence, []):
            if not i.transfer and i.source != o.source and i.currency == o.currency and abs((i.date - o.date).days) <= 3:
                for t in (o, i):
                    t.transfer, t.category = True, "Transfers"
                break


def mark_own_name(txns: list[Txn], names: list[str]) -> None:
    """Money to or from your own name (e.g. "ROSHANI CHEDE") is you moving money between your accounts."""
    for name in names:
        words = [w for w in re.split(r"\s+", name.upper().strip()) if len(w) > 1]
        if len(words) < 2:
            continue
        rx = re.compile(r"(?<![A-Z])" + r"\s+".join(map(re.escape, words)) + r"(?![A-Z])")
        initial = re.compile(r"(?<![A-Z])" + re.escape(words[0][0]) + r"\s+" + re.escape(words[-1]) + r"(?![A-Z])")
        for t in txns:
            text = t.description.upper()
            if rx.search(text) or initial.search(text):
                t.transfer, t.category = True, "Transfers"


def detect_salary(txns: list[Txn]) -> None:
    """Payroll (BGC/BACS) in 2+ months, or a company paying a similar amount (at least £300) in 2+ months, is
    salary. Money from people is never salary."""
    groups: dict[str, list[Txn]] = defaultdict(list)
    for t in txns:
        if t.amount_pence <= 0 or t.category != "Other income" or t.sorted_by != "MoneyMap":
            continue
        if OTHER_INCOME_RE.search(t.description.upper()):
            continue
        payroll = split_code(t.description, t.txn_type)[0] in PAY_CODES
        if payroll or is_company(t.description):
            groups[("pay:" if payroll else "co:") + t.merchant_key].append(t)
    for group, items in groups.items():
        if len({(t.date.year, t.date.month) for t in items}) < 2:
            continue
        chosen = items
        if group.startswith("co:"):
            typical = median(t.amount_pence for t in items)
            if typical < MIN_PAY.get(items[0].currency, 30_000):
                continue
            chosen = [t for t in items if abs(t.amount_pence - typical) <= 0.35 * typical]
            if len({(t.date.year, t.date.month) for t in chosen}) < 2:
                continue
        for t in chosen:
            t.category = "Salary"


def load_rules(path: Path | None) -> dict:
    if not path or not path.exists():
        return {"rules": [], "one_offs": []}
    data = json.loads(path.read_text())
    data.setdefault("rules", [])
    data.setdefault("one_offs", [])
    for r in data["rules"] + data["one_offs"]:
        if r.get("category") not in CATEGORIES:
            raise SystemExit(f"Rule has an unknown category {r.get('category')!r}. Use one of: {', '.join(CATEGORIES)}")
    return data


def _matches(rule: dict, t: Txn) -> bool:
    text = t.description.upper()
    if rule.get("payee") and rule["payee"].upper() not in text:
        return False
    if rule.get("word"):
        if rule["word"].upper() == "NO_NOTE":
            payee = rule.get("payee", "").upper()
            rest = text.split(payee, 1)[-1] if payee else text
            if re.search(r"[A-Z]{3,}", re.sub(r"\b(FPO|FPI|BGC|DEB|SO|DD|BP|UPI|NEFT|IMPS)\b", "", rest)):
                return False
        elif not re.search(rf"(?<![A-Z]){re.escape(rule['word'].upper())}(?![A-Z])", text):
            return False
    if rule.get("max_amount") is not None and abs(t.amount_pence) > round(float(rule["max_amount"]) * 100):
        return False
    if rule.get("min_amount") is not None and abs(t.amount_pence) < round(float(rule["min_amount"]) * 100):
        return False
    direction = rule.get("direction", "any")
    if direction == "out" and t.amount_pence > 0 or direction == "in" and t.amount_pence < 0:
        return False
    return bool(rule.get("payee") or rule.get("word"))


def apply_rules(txns: list[Txn], rules: dict) -> None:
    for t in txns:
        hits = [r for r in rules["rules"] if _matches(r, t)]
        if hits:  # the most specific rule wins: payee + word + amount beats payee alone
            best = max(hits, key=lambda r: (bool(r.get("payee")) + bool(r.get("word"))
                                            + (r.get("max_amount") is not None) + (r.get("min_amount") is not None)))
            t.category, t.sorted_by = best["category"], "your rule"
        for o in rules["one_offs"]:
            if (o.get("date") == t.date.isoformat()
                    and round(float(o.get("amount", 0)) * 100) == t.amount_pence
                    and (o.get("description_contains", "").upper() in t.description.upper())):
                t.category, t.sorted_by = o["category"], "you"


# ---------- summarising ----------

def month_key(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def summarise(txns: list[Txn]) -> dict:
    by_month: dict[str, dict] = {}
    for t in txns:
        m = by_month.setdefault(month_key(t.date), {
            "month": month_key(t.date), "earned": 0, "spent": 0, "categories": defaultdict(int),
            "money_in": defaultdict(int), "from_people": defaultdict(int), "paid_back": defaultdict(int),
            "transfers_in": 0, "transfers_out": 0, "first": t.date, "last": t.date})
        m["last"] = max(m["last"], t.date)
        kind = money_in_kind(t.category, t.amount_pence, t.description, t.transfer, t.txn_type)
        if t.category == "Transfers":
            m["transfers_in" if t.amount_pence > 0 else "transfers_out"] += abs(t.amount_pence)
        elif t.category in INCOME_CATEGORIES:
            m["earned"] += t.amount_pence
            m["money_in"][t.category] += t.amount_pence
        elif t.category == "From people":
            m["from_people"][t.merchant] += t.amount_pence
            m["money_in"]["From people"] += t.amount_pence
        else:  # spending; money back (refunds, people paying their share) comes off that category
            m["categories"][t.category] -= t.amount_pence
            if kind in ("paid_back", "refund"):
                m["money_in"]["Paid back" if kind == "paid_back" else "Refunds"] += t.amount_pence
                if kind == "paid_back":
                    m["paid_back"][t.merchant] += t.amount_pence
    months = []
    for key in sorted(by_month):
        m = by_month[key]
        cats = {c: v for c, v in m["categories"].items() if v > 0}
        m["spent"] = sum(cats.values())
        months.append({
            "month": key, "first_date": m["first"].isoformat(), "last_date": m["last"].isoformat(),
            "earned_pence": m["earned"], "spent_pence": m["spent"], "left_pence": m["earned"] - m["spent"],
            "categories": dict(sorted(cats.items(), key=lambda kv: -kv[1])),
            "money_in": dict(m["money_in"]),
            "from_people": dict(sorted(m["from_people"].items(), key=lambda kv: -kv[1])),
            "paid_back": dict(sorted(m["paid_back"].items(), key=lambda kv: -kv[1])),
            "moved_between_your_accounts_pence": m["transfers_out"],
        })
    return {"months": months}


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def highlights(months: list[dict], txns: list[Txn]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    pay_days = [t.date.day for t in txns if t.category == "Salary"]
    pay_day = int(median(pay_days)) if pay_days else None
    for prev, cur in zip([None] + months[:-1], months):
        notes = []
        if prev:
            for cat, v in cur["categories"].items():
                before = prev["categories"].get(cat, 0)
                if v - before >= 3000 and v >= before * 1.25:
                    top = _top_merchant(txns, cur["month"], cat)
                    notes.append(f"{cat} is up {money.fmt_round(v - before)} on last month"
                                 + (f", mostly {top}." if top else "."))
            for cat, before in prev["categories"].items():
                v = cur["categories"].get(cat, 0)
                if before - v >= 3000 and v <= before * 0.75:
                    notes.append(f"{cat} is down {money.fmt_round(before - v)} on last month.")
        if pay_day and cur is months[-1] and not cur["money_in"].get("Salary") \
                and int(cur["last_date"][8:]) < pay_day:
            notes.insert(0, f"Your salary usually arrives around the {_ordinal(pay_day)}. "
                            "It isn't in these statements yet, so this month looks worse than it will be.")
        unsorted = cur["categories"].get("Other", 0)
        if unsorted:
            notes.append(f"{money.fmt_round(unsorted)} of spending isn't sorted into a category yet.")
        people = cur["money_in"].get("From people", 0)
        if people:
            notes.append(f"{money.fmt_round(people)} came in from people without a note saying what for. "
                         "It isn't counted as earnings or spending.")
        out[cur["month"]] = notes[:4]
    return out


def _top_merchant(txns: list[Txn], month: str, category: str) -> str | None:
    totals: dict[str, int] = defaultdict(int)
    for t in txns:
        if month_key(t.date) == month and t.category == category and t.amount_pence < 0:
            totals[t.merchant] -= t.amount_pence
    return max(totals, key=totals.get) if totals else None


def questions(txns: list[Txn]) -> list[dict]:
    """Payees whose payments are still 'Other': one answer sorts all of them."""
    groups: dict[str, list[Txn]] = defaultdict(list)
    for t in txns:
        if t.category == "Other" and t.amount_pence < 0:
            groups[t.merchant_key].append(t)
    out = []
    for key, items in groups.items():
        total = -sum(t.amount_pence for t in items)
        out.append({"payee": items[-1].merchant, "match_text": key, "payments": len(items),
                    "total": money.fmt_money(total), "total_pence": total,
                    "examples": [f"{t.date.isoformat()}  {t.description}  {money.fmt_money(t.amount_pence)}"
                                 for t in items[-3:]]})
    out.sort(key=lambda q: -q["total_pence"])
    return out


def regular(txns: list[Txn]) -> list[dict]:
    rows = detect_recurring([t for t in txns if t.amount_pence < 0])
    for r in rows:
        r["typical_amount"] = money.fmt_money(r["typical_amount_pence"])
        r["monthly_cost"] = money.fmt_round(r["monthly_cost_pence"])
    return rows


# ---------- writing ----------

def write_outputs(out: Path, data: dict, txns: list[Txn]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "moneymap-data.json").write_text(json.dumps(data, indent=1, default=str))
    with (out / "moneymap-transactions.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "description", "payee", "category", "sorted_by", "amount", "balance", "file"])
        for t in txns:
            w.writerow([t.date.isoformat(), t.description, t.merchant, t.category, t.sorted_by,
                        f"{t.amount_pence / 100:.2f}",
                        "" if t.balance_pence is None else f"{t.balance_pence / 100:.2f}", t.source])
    template = (HERE.parent / "assets" / "dashboard.html").read_text()
    page = template.replace("/*__DATA__*/null", json.dumps(data, default=str).replace("</", "<\\/"))
    (out / "moneymap-dashboard.html").write_text(page)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--rules", type=Path, help="moneymap-rules.json: what the person has taught MoneyMap")
    ap.add_argument("--out", type=Path, default=Path("moneymap-output"))
    ap.add_argument("--me", action="append", default=[],
                    help="the person's own full name (repeatable), so payments to themselves count as transfers")
    args = ap.parse_args(argv)

    txns, report = read_files(args.files)
    if not txns:
        print(json.dumps({"files": report, "error": "No transactions could be read."}, indent=1, default=str))
        return 1
    currencies = sorted({t.currency for t in txns})
    rules = load_rules(args.rules)
    data: dict = {"currencies": {}, "files": report}
    for cur in currencies:  # pounds and rupees are never added together
        money.set_currency(cur)
        part = [t for t in txns if t.currency == cur]
        for t in part:
            t.category = categorise(t.description, t.merchant_key, t.txn_type, t.amount_pence)
        link_transfers(part)
        mark_own_name(part, args.me + rules.get("my_names", []))
        detect_salary(part)
        apply_rules(part, rules)
        summary = summarise(part)
        data["currencies"][cur] = {
            "symbol": money.symbol(),
            "months": summary["months"],
            "highlights": highlights(summary["months"], part),
            "regular_payments": regular(part),
            "still_unsorted": questions(part),
            "sorted_share": round(sum(t.category != "Other" for t in part) / len(part), 3),
        }
    write_outputs(args.out, data, txns)
    brief = {
        "files": report,
        "output_folder": str(args.out.resolve()),
        "by_currency": {cur: {
            "months": [m["month"] for m in d["months"]],
            "latest_month": d["months"][-1] if d["months"] else None,
            "sorted_share": d["sorted_share"],
            "still_unsorted_top": d["still_unsorted"][:8],
            "regular_payments_active": [r for r in d["regular_payments"] if r["active"]][:10],
        } for cur, d in data["currencies"].items()},
    }
    print(json.dumps(brief, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
