# AgentGate: how it fits together

AgentGate is a test bench and release gate around two customer-message agents: a WhatsApp bot (a gym and a dental clinic, both pretend) and an email agent.
Honest claim: lab project on a fake business, built with the methods industry uses. No production traffic.

## Three moments
1. BEFORE a change goes live (your PC, GitHub): tests, 195 test cases, security scans, a release gate that compares the new version with the old one.
2. DURING live use (the bot on PythonAnywhere): only light, free rule checks and a scrubbed copy of each answer sent to the database. Nothing heavy runs there.
3. AFTER (your PC or a GitHub timer): read the recordings, score a sample, show everything on the dashboard.

## Picture 1: the test flow (your PC only)
cases (cases.jsonl, 195) -> runner (run_cases) -> the REAL bot code in its own process, with a fake Google Sheet, fake WhatsApp sending and a stand-in model
-> traces (SQLite, data/traces.db) -> checks and statistics (graders, gate) -> Postgres (store.cli push) -> dashboard, Test side.

Case groups: normal 60, edge 30, policy 30, real 23, dual 15 (gym and dental in one bot), attack 12, chatty 25 (pretend customers who chat over many messages).
The stand-in model costs nothing and tests the bot's CODE. The Claude scorer (graders/judge.py) is optional and capped by a money ledger.

## Picture 2: the security flow (your PC only)
garak (own environment) and PyRIT (own environment) send attack texts through security/target.py to the same real bot code
-> summaries in data/security -> gate/security_gate.py blocks a release when attacks work, or when nothing was tested.

## Picture 3: the release check (GitHub only)
.github/workflows/agentgate-gate.yml: on a pull request, run the tests, run the cases on the base and on the change, and block when the new version is clearly worse
(pass rate falls by more than 0.02 with p below 0.05, a policy group gets worse, or new cases are skipped). The security workflow is started by hand.

## Picture 4: the live flow (PythonAnywhere, then the database)
customer -> WhatsApp -> live bot -> answer to customer. After the answer, live/recorder.py (installed by live/apply_recorder_to_live.py) sends a scrubbed copy
(emails, numbers, key-like text masked; phone number replaced by a short hash) to the recordings table in Supabase. Off unless RECORD_ENABLED=1 is set.
-> tools/score_recordings.py (rule checks, or the Claude scorer with --judge) -> dashboard, Live side.

## Where the data lives
- data/traces.db (SQLite on your PC): every saved test run.
- Postgres (local port 55432, Docker port 55433, or Supabase): runs, traces (JSONB, full-text search), marks, recordings, recording_scores, release_flags.
  Tables are created and upgraded by Alembic: python -m tools.migrate upgrade.
- Secrets (.env, secrets.env, keys) never go to GitHub; .dockerignore and .gitignore keep them out.

## Money
Ledger budget 100 cents, hard stop at 80, every paid command capped at 10 cents. Building and all tests cost 0 cents.
The Claude scorer needs JUDGE_MODEL and both prices in agentgate/.env; it refuses to run without them.
