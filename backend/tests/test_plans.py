"""Trips, splits, and spotting rent from the shape of payments."""
from datetime import date

from app.plans import parse_trip


def _upload(client, rows, name="s.csv"):
    body = "Date,Description,Amount\n" + "\n".join(rows)
    r = client.post("/api/upload", files=[("files", (name, body.encode()))]).json()
    assert r["results"][0]["ok"], r


def test_trip_sentences():
    today = date(2026, 12, 11)
    assert parse_trip("I went to Turkey from 2nd to 8th November", today) == \
        {"name": "Turkey", "start": "2026-11-02", "end": "2026-11-08"}
    assert parse_trip("Goa trip 28 Dec - 3 Jan 2026", today) == \
        {"name": "Goa", "start": "2025-12-28", "end": "2026-01-03"}
    assert parse_trip("Diwali was 20 Oct to 25 Oct", today)["name"] == "Diwali"
    assert parse_trip("Tesco is groceries", today) is None


def test_trip_groups_spending_in_its_dates(client):
    _upload(client, ["2026-11-01,DD CITY LETTINGS RENT,-850.00", "2026-11-03,DEB ISTANBUL KEBAB HOUSE,-22.50",
                     "2026-11-04,DEB TURKISH AIRLINES,-180.00", "2026-11-05,DEB NETFLIX,-10.99",
                     "2026-11-12,DEB TESCO STORES,-30.00"])
    reply = client.post("/api/chat", json={"question": "I went to Turkey from 2nd to 8th November 2026"}).json()
    assert reply["intent"] == "trip" and reply["trip"]["payments"] == 2  # rent and Netflix aren't trip spending
    trip = client.post("/api/trips", json={"name": "Turkey", "start": "2026-11-02", "end": "2026-11-08"}).json()
    assert trip["payments"] == 2 and trip["by_currency"][0]["total_pence"] == 20250
    detail = client.get(f"/api/trips/{trip['id']}").json()
    kebab = next(t for t in detail["transactions"] if "KEBAB" in t["description"])
    detail = client.post(f"/api/trips/{trip['id']}/transactions", json={"remove": [kebab["id"]]}).json()
    assert detail["payments"] == 1
    # a statement uploaded later joins the trip, but what you took out stays out
    _upload(client, ["2026-11-06,DEB GRAND BAZAAR GIFTS,-40.00"], "late.csv")
    detail = client.get(f"/api/trips/{trip['id']}").json()
    assert {t["description"] for t in detail["transactions"]} == {"DEB TURKISH AIRLINES", "DEB GRAND BAZAAR GIFTS"}
    assert any("KEBAB" in t["description"] for t in detail["nearby"])
    client.delete(f"/api/trips/{trip['id']}")
    assert client.get("/api/trips").json() == []


def test_split_counts_only_your_share_until_and_after_repaid(client):
    _upload(client, ["2026-10-03,DEB ODEON CINEMAS,-77.00", "2026-10-10,FPI RIDGE COLACO,42.00",
                     "2026-10-25,BGC ACME LTD PAYROLL,2000.00"])
    movie = next(t for t in client.get("/api/transactions").json() if "ODEON" in t["description"])
    assert movie["category"] == "Entertainment"
    r = client.post(f"/api/transactions/{movie['id']}/split", json={"person": "Ridge Colaco", "owed": 42}).json()
    assert r["your_share_pence"] == 3500
    summary = client.get("/api/summary/2026-10").json()
    ent = next(c for c in summary["categories"] if c["category"] == "Entertainment")
    assert ent["spend_pence"] == 3500
    owed = client.get("/api/splits").json()
    assert owed["total_owed_pence"] == 4200
    suggestion = owed["open"][0]["suggested"][0]
    assert "RIDGE" in suggestion["description"] and suggestion["amount_pence"] == 4200
    owed = client.post(f"/api/splits/{r['id']}/repaid", json={"txn_id": suggestion["id"]}).json()
    assert owed["total_owed_pence"] == 0 and owed["settled"][0]["person"] == "Ridge Colaco"
    summary = client.get("/api/summary/2026-10").json()
    ent = next(c for c in summary["categories"] if c["category"] == "Entertainment")
    assert ent["spend_pence"] == 3500  # the repayment isn't counted twice
    assert client.post(f"/api/transactions/{movie['id']}/split", json={"person": "X", "owed": 5}).status_code == 400
    client.delete(f"/api/splits/{r['id']}")
    summary = client.get("/api/summary/2026-10").json()
    assert next(c for c in summary["categories"] if c["category"] == "Entertainment")["spend_pence"] == 7700


def test_monthly_payment_to_a_person_is_suggested_as_rent(client):
    _upload(client, [f"2026-{m:02d}-01,FPO PREETI MISAL,-390.00" for m in range(5, 11)])
    q = next(q for q in client.get("/api/questions").json()["items"] if "Preeti" in q["name"])
    assert q["suggestion"]["category"] == "Rent & housing"
    assert "£390" in q["suggestion"]["reason"] and "1st" in q["suggestion"]["reason"]


def test_partial_repayment_and_money_in(client):
    _upload(client, ["2026-10-03,DEB ODEON CINEMAS,-77.00", "2026-10-10,FPI RIDGE COLACO,20.00",
                     "2026-10-12,FPI RIDGE COLACO,22.00"])
    movie = next(t for t in client.get("/api/transactions").json() if "ODEON" in t["description"])
    r = client.post(f"/api/transactions/{movie['id']}/split", json={"person": "Ridge", "owed": 42}).json()
    s = client.get("/api/summary/2026-10").json()
    assert s["paid_back_pence"] == 0  # nothing has arrived yet
    first = next(t for t in client.get("/api/transactions").json() if t["amount_pence"] == 2000)
    owed = client.post(f"/api/splits/{r['id']}/repaid", json={"txn_id": first["id"]}).json()
    assert owed["total_owed_pence"] == 2200
    s = client.get("/api/summary/2026-10").json()
    assert next(c for c in s["categories"] if c["category"] == "Entertainment")["spend_pence"] == 3500
    assert s["paid_back_pence"] == 2000
    second = next(t for t in client.get("/api/transactions").json() if t["amount_pence"] == 2200)
    owed = client.post(f"/api/splits/{r['id']}/repaid", json={"txn_id": second["id"]}).json()
    assert owed["total_owed_pence"] == 0
    s = client.get("/api/summary/2026-10").json()
    assert next(c for c in s["categories"] if c["category"] == "Entertainment")["spend_pence"] == 3500
    assert s["paid_back_pence"] == 4200 and s["from_people_pence"] == 0
