# MoneyMap skills for Claude

Free skills that turn your bank statements into a clear picture of where your money goes, right inside Claude.
Works with UK banks (Lloyds, Barclays, HSBC, NatWest, Santander, Nationwide, Monzo, Starling, Revolut and credit
cards) and Indian banks (HDFC, ICICI, SBI, Axis, Kotak). CSV, Excel or PDF.

| Skill | What it does | Try saying |
|---|---|---|
| **moneymap** | Reads your statements and makes a dashboard: in vs out, where it went, money in, regular payments | "Here are my statements, where did my money go?" |
| **moneymap-teach** | Learns your categories from plain sentences and remembers them | "Abhishek Sharma for garba is entertainment" |
| **moneymap-checkup** | A short monthly review with things to check and a plan for next month | "Give me my November money check-up" |

## Install (free)

**Claude (web or desktop app, any plan, including Free):**
1. Settings → Capabilities: turn on **Code execution and file creation**.
2. Customize → Skills → **+** → **Upload a skill**, and upload each skill's ZIP (`moneymap.zip` first, then
   `moneymap-teach.zip` and `moneymap-checkup.zip`).
3. Start a chat, attach your statements, and ask "where did my money go?"

**Claude desktop (Cowork):** install `moneymap.plugin`, which contains all three skills.

**Claude Code:**

    /plugin install moneymap --marketplace roshanichede/money-map

## Your data

- Your statements are read inside Claude's private code sandbox for your conversation. MoneyMap has no server,
  no account and no tracking, and never sends your data anywhere.
- What you teach MoneyMap is kept in a small file, `moneymap-rules.json`. Keep it and attach it next time.
- Account numbers are masked. MoneyMap gives information about your own spending, not financial advice.

Made by Roshani Chede. Also available as a web app: https://money-map-ruddy.vercel.app
