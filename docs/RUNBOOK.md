# AgentGate runbook (every command starts with the folder)

Project folder (use it for everything unless a step says otherwise):
    C:\Users\affan\Downloads\VS_Code_RAG\agentgate\agentgate-turn2\agentgate_repo\agentgate
Start of every session:
    cd C:\Users\affan\Downloads\VS_Code_RAG\agentgate\agentgate-turn2\agentgate_repo\agentgate
    .\.venv\Scripts\Activate.ps1
Start the local Postgres (not a Windows service, so once after each restart):
    C:\pg16\pgsql\bin\pg_ctl.exe -D C:\pg16\data -o "-p 55432" -l C:\pg16\server.log start
    (Test-NetConnection localhost -Port 55432).TcpTestSucceeded          must say True
    $env:DATABASE_URL = 'postgresql://postgres@localhost:55432/postgres'

## Daily checks
- Tests:                 pytest -q
- Lab copy of the bot:   python lab\make_lab_copy.py --force            ("38 edits fit")
- All cases, lab copy:   $env:AGENTGATE_BOT_DIR = '...\agentgate_repo\whatsapp_bot_lab' ; python -m runner.run_cases --trials 3 --run-id r1
- Only the chats:        python -m runner.run_cases --group chatty --trials 1 --run-id chat1 ; python -m tools.show_chats --run-id chat1
- Save to Postgres:      python -m tools.migrate upgrade ; python -m store.cli push --run r1
- Dashboard:             streamlit run dashboard\app.py                    (Test / Live switch in the sidebar)

## Security scans
See the "Turn 5" section of README.md (garak and PyRIT each have their own environment).

## Release gate on your PC
    python -m gate.gate --a <base run id> --b <changed run id>     compares two saved runs (old versus new)
    python -m gate.security_gate --garak data\security\g1 --pyrit data\security\p1

## Live recordings (after the recorder patch is installed on PythonAnywhere)
    python -m store.rec_cli stats
    python -m store.rec_cli recent --flagged
    python -m tools.score_recordings --limit 20                    free rule checks
    python -m tools.score_recordings --limit 5 --judge --max-cents 5   Claude scorer, costs money

## Live bot patches (PythonAnywhere, Bash console, folder /home/AffanAhmedKhan/mysite)
- Gym and dental patch: apply_dual_to_live.py (needs APP_SECRET set first; see README Turn 4).
- Recorder patch:       apply_recorder_to_live.py (--check, then apply, then Reload on the Web tab). Undo with --undo.

## Docker (optional)
    cd C:\Users\affan\Downloads\VS_Code_RAG\agentgate\agentgate-turn2\agentgate_repo
    docker compose up -d db
    docker compose run --rm migrate
    docker compose up dashboard

## When something is wrong
- "The tables are not there yet": python -m tools.migrate upgrade
- A security scan "BLOCKED" with the stand-in model is expected (the fake model is gullible on purpose).
- A case marked "known open finding" is a real problem in your current live bot that the lab copy fixes.
