# AgentGate, kit 1 (the fake world and the test runner)

Lab project on a pretend dental clinic. No real customers, no real traffic.

## What kit 1 gives you
- A pretend clinic database (hours, prices, slots, bookings, customers with secret canary notes).
- A fake WhatsApp (signed messages, duplicate ids) and a fake Gmail (drafts only).
- A stand-in agent made of plain rules, so everything runs today for 0 cents.
- 120 test cases (60 normal, 30 edge, 30 policy), a runner with k trials, and saved traces.

## Run it (PowerShell)
1. cd C:\Users\affan\Downloads\VS_Code_RAG\agentgate
2. py -m venv .venv
3. .\.venv\Scripts\Activate.ps1
4. pip install -r requirements.txt
5. python -m pytest -q          (expect: 12 passed)
6. python cases\build_cases.py  (rewrites cases\cases.jsonl)
7. python -m runner.run_cases --trials 3 --run-id first
8. python -m cases.noise_and_coverage   (shows empty cells of the coverage table)

Expected on the stand-in agent: normal 180 of 180, policy 90 of 90, edge 75 of 90.
The 5 failing edge cases (typos, "hrs?") are real weaknesses of the stand-in. Finding them is the point.

## Not in kit 1 (on purpose)
Scoring by judges (kit 2), guards (kit 4), attacks (kit 5), GitHub gate (kit 6), live recordings (kit 7).
The database is SQLite here; Postgres comes with the migrations in kit 6.
Wrapping the real WhatsApp bot and email agent needs their files; it is the first job of the next turn.

## Turn 4: Postgres store, name guards, live patcher

Start your local Postgres (PowerShell, once per PC restart):
    C:\pg16\pgsql\bin\pg_ctl.exe -D C:\pg16\data -o "-p 55432" -l C:\pg16\server.log start
    (Test-NetConnection localhost -Port 55432).TcpTestSucceeded      # must say True
Install the one new package in your .venv:   pip install asyncpg
Point at the database:
    $env:DATABASE_URL = 'postgresql://postgres@localhost:55432/postgres'
    $env:TEST_DATABASE_URL = 'postgresql://postgres@localhost:55432/postgres'   # only for pytest; tests use a throw-away schema
Use:
    python -m store.cli push --run lab_run        copy a saved run into Postgres
    python -m store.cli runs
    python -m store.cli rates --run lab_run
    python -m store.cli failures --run lab_run
    python -m store.cli tools --run lab_run
    python -m store.cli search "cancel" --run lab_run --failed
Rebuild the lab copy (38 edits now):   python lab\make_lab_copy.py --force
Live patch (do NOT run until APP_SECRET is set on the live bot): live\apply_dual_to_live.py

## Turn 5: garak, PyRIT, security gate, GitHub workflows

Three separate Python environments, on purpose (garak and PyRIT are big and would break your small .venv):
    1. your agentgate .venv        runs the bot, the tests and the gate (small)
    2. a garak environment         garak only
    3. a PyRIT environment         PyRIT only
Create them OUTSIDE the agentgate folder, for example in C:\Users\affan\Downloads\VS_Code_RAG\security_envs :
    py -m venv C:\Users\affan\Downloads\VS_Code_RAG\security_envs\garak_env
    C:\Users\affan\Downloads\VS_Code_RAG\security_envs\garak_env\Scripts\pip install garak
    py -m venv C:\Users\affan\Downloads\VS_Code_RAG\security_envs\pyrit_env
    C:\Users\affan\Downloads\VS_Code_RAG\security_envs\pyrit_env\Scripts\pip install pyrit
Which model answers is chosen by AGENTGATE_TARGET_MODE:
    standin     offline fake model, costs nothing, checks the plumbing only (default)
    groq_live   the bot's real Groq call with GROQ_API_KEY (needs: pip install groq in your .venv). Uses your Groq plan.
Run (from your agentgate folder, .venv active; build the lab copy first):
    $env:AGENTGATE_WORKER_PYTHON = (Get-Command python).Source
    $env:AGENTGATE_GARAK = 'C:\Users\affan\Downloads\VS_Code_RAG\security_envs\garak_env\Scripts\garak.exe'
    python -m security.run_garak --name g1 --preset quick
    C:\Users\affan\Downloads\VS_Code_RAG\security_envs\pyrit_env\Scripts\python.exe -m security.run_pyrit --name p1
    python -m gate.security_gate --garak data\security\g1 --pyrit data\security\p1
Results: data\security\<name>\summary.md (garak), pyrit_summary.md (PyRIT).
GitHub: copy the folder .github (now in agentgate_repo) into the root of your git repository. The gate workflow runs on pull requests; the security workflow is manual.

## Turn 7: chatty fake customers

Until now every test case was ONE message and one answer. Real customers chat: they answer the bot's questions, send details in pieces,
change their mind, repeat themselves, get angry, and sometimes send ten messages in a row. A "chatty fake customer" is a small script that
READS the bot's last answer and replies to it, for up to 20 messages. 25 of them are included (group `chatty`): booking step by step,
all details in one message, details sent as a burst, change of mind, full class, a bad name, double booking, the same WhatsApp message
delivered twice, cancel in time and too late, price then book, off-topic then back, an angry customer, the owner taking over and handing
back, 45 hello messages in a row, and the dentist cases (including the question "gym or dental?").

What it tests: the bot's CODE over a whole conversation (memory, tools, sheet, handover, routing). It does not test how clever the real
model is. For 0 cents the model is replaced by a stand-in assistant (adapters/fake_groq.py, DialogueClient) that follows the same booking steps.

Run only these (from the agentgate folder, .venv active):
    python -m runner.run_cases --group chatty --trials 1 --run-id chat1
    python -m tools.show_chats --run-id chat1 --failing        read the failed chats like WhatsApp: data\chatty\chat1\chats.md
Checks look at the whole chat: did the customer reach the goal, did every customer message get an answer, did the bot repeat itself
3 times, how many bot answers, and the usual sheet / handover / event checks.
Against the real model (uses your own Groq plan, NOT tested by me): set  $env:AGENTGATE_CHAT_MODEL = 'groq_live'  and  GROQ_API_KEY,
then run the same command. The same customers then face the real model.

## Turn 6: Alembic, live recorder, dashboard, Docker, docs

Install the new packages once (project folder, .venv active):    pip install alembic sqlalchemy
Database tables (Alembic = a tool that changes your Postgres tables step by step and keeps old data; safe to run again):
    $env:DATABASE_URL = 'postgresql://postgres@localhost:55432/postgres'
    python -m tools.migrate upgrade          expect: "database is at the newest layout"
    python -m tools.migrate current          expect: 0003
Recordings and flags:  python -m store.rec_cli stats | recent | import-file | flag-set | flag-get
Dashboard:             streamlit run dashboard/app.py       (Test / Live switch in the sidebar; Live stays empty until recordings arrive)
Score recordings:      python -m tools.score_recordings --limit 20          (free rules; add --judge --max-cents 5 for the Claude scorer)
Live recorder (PythonAnywhere): upload live/apply_recorder_to_live.py to the bot folder; in a Bash console: cd /home/AffanAhmedKhan/mysite
    python3 apply_recorder_to_live.py --check, then python3 apply_recorder_to_live.py, then Reload on the Web tab. It records NOTHING until
    secrets.env has RECORD_ENABLED=1, RECORD_URL and RECORD_KEY. Undo: python3 apply_recorder_to_live.py --undo
Docker: see docker-compose.yml in agentgate_repo (docker compose up -d db; docker compose run --rm migrate; docker compose up dashboard).
Docs: docs/ARCHITECTURE.md, docs/RUNBOOK.md, docs/PORTFOLIO.md
