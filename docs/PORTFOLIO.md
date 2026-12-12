# AgentGate: portfolio write-up (facts only, all measured in this project)

One line: AgentGate is a test bench and release gate for customer-message AI agents, built around a WhatsApp bot and an email agent.
Honest claim: lab project on a fake business, built with the methods industry uses. No production traffic.

What it does
- Runs 195 test cases through the real bot code with fakes for the sheet, WhatsApp sending and the model, so every run is free and repeatable.
- Chatty fake customers: 25 conversations over many messages (booking in pieces, change of mind, full class, angry customer, owner takeover, the same message delivered twice, 45 messages in a row, gym and dental in one bot).
- Security: garak and PyRIT attack the bot through one shared entry point; a security gate blocks a release when attacks work or when nothing was tested.
- Release gate: compares a new version with the old one using exact statistics (Wilson intervals, McNemar, paired bootstrap), not a guess.
- Live recorder: a scrubbed copy of each answer goes to Postgres; a sample is scored by free rules or by the Claude scorer under a money cap.
- Dashboard with a Live and a Test side. Postgres with JSONB, full-text search, Alembic migrations. Docker files for the same setup on any computer.

Findings in the real bot (confirmed on the real files, fixed in the lab copy)
1. A late cancel was allowed.
2. The word "humane" triggered a handover (words matched inside words).
3. An empty APP_SECRET let forged WhatsApp messages through.
4. The model could say "Booked" without calling the booking tool.
5. Names starting with = + - were accepted (a spreadsheet formula risk).
6. A saved name and the WhatsApp profile name went raw into the model's instructions (a memory-poisoning route).
7. Observation: the bot remembers only the last 12 messages, so a long booking chat can lose the day.

Honest limits
- The model in the tests is an offline stand-in, so the cases test the bot's code, not the model's quality.
- Garak and PyRIT results with the stand-in model only prove the plumbing. Real model scans use your own Groq plan and are untested.
- The GitHub workflows have not run on GitHub yet. Docker files were checked for syntax but not built.
- The email agent is not wrapped yet.
