---
name: moneymap-teach
description: Teaches MoneyMap how to sort payments from plain sentences like "Abhishek Sharma for garba is entertainment" and remembers them. Use when someone explains what a payment was for.
---

# Teach MoneyMap

The person tells you, in their own words, what payments are for. Turn each statement into a rule in
`moneymap-rules.json` (format: the `moneymap` skill's `references/rules.md`), confirm it, and re-run the analysis.

## Steps

1. **Find the data.** Use the latest `moneymap-transactions.csv` from this conversation's MoneyMap run. If MoneyMap
   hasn't been run yet, run the `moneymap` skill first on their statements (with their existing rules file).
2. **Understand the sentence.** Pull out:
   - who: a payee name. Match it against payees that really appear in `moneymap-transactions.csv` (case
     ignored, partial names allowed: "Preeti" → "PREETI MISAL"). If several payees match, ask which.
     Never invent a payee that isn't in their statements.
   - what for: a category from the fixed list. Map everyday words: garba/party/movies → Entertainment,
     groceries/food shopping → Groceries, cab/uber/train → Transport, wifi/electricity/bills → Bills & utilities,
     rent → Rent & housing, gift/diwali gifts/donation → Gifts & charity, my own account/savings → Transfers.
   - limits: "up to £50", "under ₹2,000" → `max_amount`; "when the note says garba" → `word`; "only when I pay
     them" → `direction: "out"`.
   - scope: "always/all payments to X" → a rule. "those 10 payments in October were Diwali split-ups" or "that one
     was a gift" → `one_offs`, one per payment (take date, signed amount and payee from the CSV).
3. **Preview before saving.** Count which payments the rule would move, using the CSV, and show it in one short
   message: the rule in plain words, how many payments and their total, two or three examples. If the rule would
   catch payments that look different (e.g. a much bigger amount), offer a narrower version.
4. **Save** once they agree (or straight away if they've already been explicit): update `moneymap-rules.json`
   (create it with `{"version": 1, "my_names": [], "rules": [], "one_offs": []}` if missing). Replace an older
   rule for the same payee + word instead of adding a duplicate.
5. **Re-run** `analyse.py` with `--rules` and show the updated dashboard and what changed ("Entertainment is now
   £46, 3 payments moved").
6. **Hand back the rules file** as the `moneymap` skill describes, so it's there next time.

Several sentences at once are fine: handle them together, preview them as one list, save once.
