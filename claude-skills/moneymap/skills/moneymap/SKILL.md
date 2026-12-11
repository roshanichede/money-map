---
name: moneymap
description: Reads UK and Indian bank statements (CSV, Excel, PDF) and shows where the money went: monthly dashboard, earnings vs spending, regular payments. Use when someone shares statements.
---

# MoneyMap: where did my money go?

Turn the person's bank statements into a dashboard and a short, plain-English read of their month. Every figure
comes from `scripts/analyse.py`, which parses and sums the statement rows in code. Never estimate, add up or
re-categorise amounts by reading the files yourself: run the script and quote its output.

## 1. Gather the files

- Statements: CSV, XLSX, XLS or PDF exported from online banking. Works with UK banks (Lloyds, Barclays, HSBC,
  NatWest, Santander, Nationwide, Monzo, Starling, Revolut, credit cards) and Indian banks (HDFC, ICICI, SBI,
  Axis, Kotak...). Several files and several accounts at once are fine; overlapping statements are de-duplicated.
- Their rules file `moneymap-rules.json`, if they have one (attached, or in their MoneyMap folder). It holds what
  they taught MoneyMap last time. Always look for it before running.
- If no statement is attached, ask for one and say how to get it: online banking → the account → Statements or
  Transactions → Download/Export → CSV (best) or PDF. Screenshots and photos can't be read.

## 2. Run the analysis

```bash
pip install pdfplumber openpyxl xlrd 2>/dev/null | tail -1   # only if an import fails
python3 <this skill>/scripts/analyse.py STATEMENT... [--rules moneymap-rules.json] [--me "Full Name"] --out moneymap-output
```

- `--me "Full Name"`: the person's own name as it appears on statements, so money they send themselves counts as
  a transfer, not spending. Ask for it if payments to a name that looks like theirs appear, or use `my_names` in
  the rules file.
- The script prints a JSON brief: files read (and why any failed), months covered, the latest month's figures,
  regular payments, and `still_unsorted_top` (payees in "Other").
- Outputs in `--out`: `moneymap-dashboard.html` (self-contained page), `moneymap-data.json` (every figure, for
  follow-up questions), `moneymap-transactions.csv` (each transaction with its category).
- If a file fails, give the reason from the brief in plain words and suggest the CSV export of the same months.

## 3. Show the result

1. Deliver `moneymap-dashboard.html` the way this surface shows pages best (publish or attach it as an artifact
   where available; otherwise send the file). Also offer `moneymap-transactions.csv`.
2. Write a short read of the latest full month, in plain English, from the brief only:
   - In (earned) vs out (spent), and what was left over.
   - The two or three biggest categories, and anything in `highlights` worth knowing.
   - Regular payments total per month.
   - If the latest month is partial and salary hasn't arrived, say so, so it doesn't look alarming.
3. Keep it to a few lines. Use their currency symbol. Never mix £ and ₹: each currency is reported separately.

How money is counted (explain only if asked):
- Earned = Salary + Other income. Salary is payroll (BGC/BACS) or the same company paying a similar amount in 2+
  months.
- Money from people with no note is "From people": not earnings and not spending.
- A person paying back their share (e.g. a note saying "rent" or "dinner") comes off that spending category.
- Money moved between their own accounts (matched across statements, or to their own name) isn't counted.

## 4. Sort what's left (teach MoneyMap)

For the top unsorted payees in `still_unsorted_top`:
- Shops, restaurants and services whose category is obvious from the name (e.g. "Gorkha Street Bite" → Takeaways,
  "E-visa Portugal" → Travel): propose them together in one list and save them once the person agrees.
- People and anything unclear: ask briefly, a few at a time, e.g. "Priya Shah: £32.70 on 7 Oct. What was it for?"
- Then follow the `moneymap-teach` skill (if installed) or the rules format in `references/rules.md` to update
  `moneymap-rules.json`, re-run the script with `--rules`, and show the updated dashboard.

Categories (use exactly these names): Groceries, Eating out, Takeaways, Transport, Bills & utilities,
Rent & housing, Subscriptions, Shopping, Entertainment, Health & fitness, Personal care, Travel, Education,
Gifts & charity, Cash, Fees & charges, Card repayments, Salary, Other income, From people, Transfers, Other.

## 5. Keep the rules for next time

Save the updated `moneymap-rules.json` and give it to the person: in a folder they connected, write it there; in a
chat, send the file and tell them to attach it next time with their new statements. If memory is available, also
remember that they use MoneyMap and where they keep their rules file.

## Privacy

- Statements are personal. Work only on the files given. Don't quote full account numbers (the script masks them).
- Never send statement data to websites or other services. Everything runs locally in the code sandbox.
- This is information about their own spending, not financial advice. If they ask what to do with money
  (investing, debt, pensions), give general factual information and suggest MoneyHelper (moneyhelper.org.uk, free,
  UK government-backed) for guidance.
