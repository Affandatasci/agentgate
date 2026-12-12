"""Marking workbench. Run:  streamlit run workbench/app.py
You read one conversation at a time, mark it good or bad, pick a failure type. Marks go to data/hand_marks.csv."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import streamlit as st
from runner import trace_store
from workbench import marks_io

TAGS = json.loads((Path(__file__).with_name("failure_tags.json")).read_text())
st.title("AgentGate workbench")
db = trace_store.open_store()
runs = [r[0] for r in db.execute("SELECT run_id FROM runs ORDER BY started DESC")]
if not runs:
    st.warning("No saved runs yet. Run: python -m runner.run_cases --run-id first")
    st.stop()
run = st.sidebar.selectbox("Run", runs)
only_fail = st.sidebar.checkbox("Only failing cases", False)
traces = [t for t in trace_store.load_traces(db, run) if t["trial"] == 0 and (not only_fail or not t["passed"])]
done = marks_io.latest_marks()
st.sidebar.write(f"Marked so far: {len(done)} of 100 goal")
if not traces:
    st.info("Nothing to show.")
    st.stop()
idx = st.sidebar.number_input("Case number", 1, len(traces), 1) - 1
t = traces[idx]
st.subheader(f"{t['case_id']}  ({t['group']} / {t['intent']} / {t['channel']})")
for m in t["messages"]:
    st.markdown("**Customer:** " + (m if isinstance(m, str) else m.get("text", "")))
for r in t["replies"] or ["(no reply)"]:
    st.markdown("**Bot:** " + r)
with st.expander("Tool calls and steps"):
    st.json({"tool_calls": t["tool_calls"], "steps": t["steps"]})
with st.expander("Automatic checks"):
    st.json(t["checks"])
mark = st.radio("Your mark", ["good", "bad"], horizontal=True)
tag = st.selectbox("Failure type (if bad)", [""] + TAGS)
note = st.text_input("Note")
if st.button("Save mark"):
    marks_io.save_mark(t["case_id"], t["trial"], 1 if mark == "good" else 0, tag if mark == "bad" else "", note)
    st.success("Saved")
