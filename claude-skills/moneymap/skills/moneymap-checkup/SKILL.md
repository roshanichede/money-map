---
name: moneymap-checkup
description: Monthly money check-up from bank statements: what changed, subscriptions to review, money in, and a plan for next month. Use when someone asks how their month went.
---

# Monthly money check-up

A short, friendly review of one month, built only from MoneyMap's calculated figures.

## Steps

1. Run the `moneymap` skill's analysis on the person's statements (and their rules file) if it hasn't been run in
   this conversation. Read `moneymap-data.json` from its output folder.
2. Pick the month: the latest **full** month by default (if the latest month is partial, use the one before and
   say so), or the month they name.
3. Write the check-up in five short parts, using only numbers from `moneymap-data.json`:
   - **The month in one line:** earned, spent, left over (or overspent), compared with the month before.
   - **What changed:** categories up or down the most versus the previous month, with the main payee behind each.
   - **Regular payments:** the active ones and their monthly total. Flag ones worth a look: subscriptions they may
     not use (ask, don't assume), anything whose amount went up, duplicates of the same kind of service
     (two music or video apps).
   - **Money in:** salary vs other income; money from people and paid-back shares, so they see who owes or paid what.
   - **Next month:** two or three concrete, small actions based on what you found (e.g. "Takeaways were £200, up
     £92: set a £120 limit for December"; "Cancel X if unused: saves £11/month"). Offer to work out a simple
     budget per category from their last three months' averages.
4. If anything is still unsorted ("Other"), say how much and offer to sort it (the `moneymap-teach` skill).
5. Offer the dashboard file from the analysis for the visual view.

## Tone and limits

- Plain English, short sentences, no jargon. Encouraging, never judgmental about spending.
- Factual about their own money only. No investment, tax, pension or debt advice and no product recommendations;
  for those, point to MoneyHelper (moneyhelper.org.uk, free and impartial, backed by the UK government). For
  urgent debt worries, StepChange (stepchange.org) offers free debt advice.
- Never compute totals by hand: every figure comes from `moneymap-data.json`.
