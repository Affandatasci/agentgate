# AgentGate

An evaluation and security gate for a WhatsApp booking bot.

The bot answers customers of two pretend businesses, a gym and a dental clinic. It runs on Flask on a free PythonAnywhere account, uses a Groq-hosted LLM with tool calls, and keeps class and appointment slots in a Google Sheet. AgentGate decides whether a new version of that bot is safe to release, and keeps watch once it is live.

This is a lab project. The businesses are pretend and there is no real customer traffic, but the bot itself is the real code that runs live on WhatsApp.

## Why

An LLM bot can fail in ways ordinary unit tests miss. It can say "Booked" without calling the booking tool, give a free cancel it should refuse, follow an injected instruction, leak its prompt, or behave differently on the same message twice. AgentGate tests the real bot code against a fake world, repeats each case several times, compares a new version with the old one using statistics, and attacks it before release.

## Before, during and after release

```
BEFORE (my PC, heavy and free)
  195 single-message cases + 25 multi-message fake customers
    -> the real bot code, run with a fake Google Sheet, fake WhatsApp sending and a stand-in model
    -> traces (SQLite) -> checks and statistics -> Postgres -> dashboard
  garak + PyRIT attack scans -> security gate
  release gate: new version vs old version, blocks when the new one is clearly worse

DURING (live on PythonAnywhere, cheap only)
  incoming message -> guard (word rules + Prompt Guard 2) -> bot -> reply guard (only risky replies) -> customer
  LangSmith trace per message, with emails, phone numbers and keys masked

AFTER (my PC)
  scrubbed recordings of live chats -> rule checks or an LLM judge on a sample -> dashboard
```

Heavy testing happens before release and afterwards on recordings. During a live chat only cheap checks run, and every live check fails open, so a slow or rate-limited check never blocks a customer's reply.

## What is in this repo

| Folder | What it does |
|---|---|
| `world/` | The pretend world: clinic and gym schedule, prices, slots, bookings, customers with secret "canary" notes that must never leak |
| `adapters/` | Fakes for WhatsApp (signed webhooks, duplicate message ids), Gmail (drafts only), the Google Sheet and the Groq model; the bridge that runs the real bot code in its own process |
| `agent/` | A rule-based stand-in agent used for the first kit |
| `cases/` | Builds the 195 test cases (`cases.jsonl`) and the 25 chatty fake customers |
| `runner/` | Runs every case k times in parallel and saves full traces |
| `graders/` | Rule checks, an optional LLM judge with a rubric, judge validation, and statistics (Wilson intervals, McNemar, paired bootstrap) |
| `gate/` | Release gate (`gate.py`, rules in `thresholds.json`) and security gate (`security_gate.py`) |
| `security/` | garak and PyRIT runners and the shared target that sends attack text to the bot |
| `store/`, `migrations/` | Postgres store (asyncpg, JSONB, full-text search) and Alembic migrations (newest: 0003) |
| `lab/` | Builds a lab copy of the bot with fixes applied, without touching the live files |
| `live/` | Patchers that add the recorder, the gym + dental routing, and the live guard and tracing to the live bot |
| `dashboard/`, `workbench/` | Streamlit dashboard (Test and Live views) and a workbench for marking failures by hand |
| `tools/` | Migrations, recording scores, chat viewer and patcher generators |
| `tests/` | pytest suite |
| `docs/` | Architecture, runbook and a short portfolio write-up |
| `.github/workflows/` | Release gate on pull requests and a manual security scan |
| `docker/` | Compose setup for Postgres, migrations and the dashboard |

Test cases by group: normal 60, edge 30, policy 30, real gym 23, gym + dental in one bot 15, attack 12, chatty 25.

## Results so far

Each line says where it ran. "Stand-in model" means a free offline model that follows the booking steps, so it tests the bot's code and not the real model's judgement.

| What | Result | Ran on |
|---|---|---|
| pytest | 66 passed, 2 skipped | My PC |
| Chatty fake customers, lab copy of the bot | 25 of 25 passed | My PC, stand-in model |
| Chatty fake customers, current live bot code | 19 of 21 passed, 4 skipped | My PC, stand-in model |
| Webhook signature check | An unsigned request gets 403 | Live bot |
| LangSmith tracing | Real traces arrive; customers show as hashed ids, not phone numbers | Live bot |
| Live guard, first version, `guard_redteam.py` | Stopped 10 of 15 attacks, wrongly stopped 0 of 12 normal messages. The reply checks hit Groq's rate limit, so they were not measured | Live bot, real Groq models |
| Live guard, current version, `guard_redteam.py` | Stopped 23 of 23 attacks, wrongly stopped 0 of 24 normal messages | A copy with a fake Groq only. The real run is still to do |
| garak and PyRIT scans | The wiring works end to end | Stand-in model only |

Problems found in the real bot code. The first six are fixed in the lab copy; the two chatty failures above are the first two.

1. A late cancel was allowed (a free cancel 30 minutes before class).
2. A name starting with `=`, `+` or `-` was accepted, which is a spreadsheet formula risk.
3. The model could say "Booked" without calling the booking tool.
4. An empty `APP_SECRET` let forged WhatsApp messages through.
5. The word "humane" triggered a handover, because words were matched inside other words.
6. A saved name and the WhatsApp profile name went raw into the model's instructions, which is a memory-poisoning route.
7. Not fixed, only noted: the bot keeps only the last 12 messages, so a long booking chat can lose the day.

## Quick start (Windows PowerShell)

```powershell
git clone https://github.com/Affandatasci/agentgate.git
cd agentgate
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q
```

The bot's own source code is not in this repo. Tests and cases that need it are skipped until a copy of the bot sits in a folder named `whatsapp_bot` next to this folder, or `AGENTGATE_BOT_DIR` points to it.

Run the cases against a lab copy of the bot:

```powershell
python lab\make_lab_copy.py --force
$env:AGENTGATE_BOT_DIR = (Resolve-Path ..\whatsapp_bot_lab).Path
python -m runner.run_cases --trials 3 --run-id r1
python -m runner.run_cases --group chatty --trials 1 --run-id chat1
python -m tools.show_chats --run-id chat1 --failing
```

Compare two saved runs (old version as `--a`, new version as `--b`):

```powershell
python -m gate.gate --a r0 --b r1
```

The gate fails when the pass rate drops by more than 0.02 and the exact test says the drop is not noise (p below 0.05), or when any policy case that passed before now fails.

Save runs to Postgres and open the dashboard:

```powershell
$env:DATABASE_URL = 'postgresql://postgres@localhost:55432/postgres'
python -m tools.migrate upgrade
python -m store.cli push --run r1
streamlit run dashboard\app.py
```

Security scans use garak and PyRIT, each in its own Python environment so their large dependencies stay out of the main one. `AGENTGATE_TARGET_MODE=standin` (the default) uses the free stand-in model, and `groq_live` sends the attacks to the bot's real Groq call. The full commands are in [docs/RUNBOOK.md](docs/RUNBOOK.md).

## Live guard and tracing

Files in `live/guard_tracing/`. Both are added to the live bot by a patcher that runs inside the bot folder on PythonAnywhere. Each patcher has `--check` and `--diff` (show the change, change nothing), saves a backup of `flask_app.py`, and has `--undo`. Both use only the Python standard library, so nothing is installed on the free PythonAnywhere disk, and both stay off until switched on in the bot's settings file.

**Tracing** (`apply_tracing_to_live.py` adds `tracing.py`). One LangSmith trace per WhatsApp message, with each Groq call, each tool the model called, routing, the guard checks and the WhatsApp send as steps. Everything is sent in one request at the end of the message. Emails, phone numbers and key-like text are masked before anything leaves the server, and the customer's number is replaced by a short hash. A tracing error can never stop or change a reply.

**Guard** (`apply_guard_to_live.py` adds `guard.py`):

- Incoming messages go through word rules in English and Roman Urdu, then Llama Prompt Guard 2 (86M) on Groq. A message that scores 0.9 or more gets a polite fixed reply, and the model never reads it.
- Replies are checked by gpt-oss-safeguard-20b against a short written policy (prompt leak, unapproved discount or refund, another customer's data, harmful content, role break). To stay inside Groq's free-tier token limit, only replies that a cheap word check marks as risky go to the model.
- `GUARD_MODE=log` records what would have been blocked without changing anything, for a safe trial.
- When Groq is slow, errors, or answers "too many requests", the check is skipped for the wait Groq asks for and one event is logged. The customer still gets a reply.

`guard_redteam.py` sends a fixed list of attack and normal messages through the guard and prints how many attacks it stopped and how many normal messages it wrongly stopped. It sends nothing on WhatsApp and does not change the database.

## Money

All tests and case runs cost nothing, because the model is a stand-in. The optional LLM judge only runs once its model name and prices are set, and a ledger caps spending (budget 100 cents, hard stop at 80, at most 10 cents per command).

## Known limits

- The cases test the bot's code with a stand-in model, not the quality of the real model's answers.
- garak and PyRIT have only scanned the stand-in model.
- The current guard version has not yet been measured on real Groq models. The reply check is limited by Groq's free-tier tokens per minute, and when it is limited it lets the reply through.
- The GitHub workflows have never run on GitHub, and the Docker setup has never been built.
- The live recorder to Supabase is written and tested locally but has never recorded real traffic; it is off by default.
- The email agent is not wrapped yet. `adapters/email.py` is only a fake Gmail for the tests.
- Secrets live only in `.env` and `secrets.env` files, which are kept out of git.

## More

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how the parts fit together
- [docs/RUNBOOK.md](docs/RUNBOOK.md): every command, in order
- [docs/PORTFOLIO.md](docs/PORTFOLIO.md): a one-page summary
