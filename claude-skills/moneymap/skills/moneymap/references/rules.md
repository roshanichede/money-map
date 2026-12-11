# moneymap-rules.json

What the person has taught MoneyMap. `analyse.py --rules` applies it after its own categorising, so the person's
answers always win.

```json
{
  "version": 1,
  "my_names": ["Roshani Chede"],
  "rules": [
    {"payee": "ABHISHEK SHARMA", "word": "GARBA", "category": "Entertainment", "note": "garba nights"},
    {"payee": "PREETI MISAL", "max_amount": 50, "direction": "out", "category": "Groceries"},
    {"payee": "GORKHA STREET BITE", "category": "Takeaways"},
    {"word": "E-VISA", "category": "Travel"}
  ],
  "one_offs": [
    {"date": "2026-10-12", "amount": -100.83, "description_contains": "SUBHAN", "category": "Gifts & charity",
     "note": "Diwali"}
  ]
}
```

Rules (apply to every past and future payment that matches):
- `payee`: text that appears in the transaction description (case ignored). Use the payee as shown in
  `moneymap-transactions.csv` or `still_unsorted_top[].match_text`, not a guess.
- `word`: a word from the payment note/reference, e.g. "GARBA", "RENT". `"NO_NOTE"` matches payments to that payee
  that have no note.
- `max_amount` / `min_amount`: in pounds or rupees (not pence), compared with the size of the payment.
- `direction`: `"out"`, `"in"` or `"any"` (default).
- `category`: one of the category names listed in SKILL.md, spelled exactly.
- The most specific matching rule wins (payee + word + amount beats payee alone).
- At least one of `payee` or `word` is required.

One-offs (a single payment, no rule): `date` (YYYY-MM-DD), `amount` (signed, money out negative, in pounds or
rupees), `description_contains`. Use these when payments to the same person are for different things (Diwali
split-ups, a one-time gift), so future payments to that person are still asked about.

`my_names`: the person's own names as they appear on statements; payments to or from them count as transfers.
