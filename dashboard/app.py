"""AgentGate dashboard. Run (from the agentgate folder, .venv active, Postgres running, DATABASE_URL set):
    streamlit run dashboard/app.py
The switch in the sidebar picks what you look at:
    Test = AgentGate's own test runs (pass rates, failing checks, chatty fake customers)
    Live = what the live bot really answered (recordings), rule flags and scores"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import streamlit as st
from dashboard import data
from store import pg_store

st.set_page_config(page_title="AgentGate", layout="wide")
st.title("AgentGate")
side = st.sidebar.radio("Show", ["Test", "Live"], horizontal=True)
st.sidebar.caption("Lab project on a fake business, built with the methods industry uses. No production traffic.")

try:
    if side == "Test":
        ov = data.load(lambda c: data.test_overview(c))
        if not ov["runs"]:
            st.info("No saved test runs in Postgres yet. Run:  python -m store.cli push --run <run id>")
            st.stop()
        ids = [r["run_id"] for r in ov["runs"]]
        run = st.sidebar.selectbox("Run", ids)
        ov = data.load(lambda c: data.test_overview(c, run))
        st.subheader(f"Test run: {run}")
        cols = st.columns(max(1, len(ov["rates"])))
        for col, r in zip(cols, ov["rates"]):
            col.metric(r["group"], r["text"])
        a, b = st.columns(2)
        a.markdown("**Checks that fail most**")
        a.dataframe([{"check": n, "times": k} for n, k in ov["failing"]] or [{"check": "none", "times": 0}], hide_index=True)
        b.markdown("**Tools the bot called**")
        b.dataframe([{"tool": n, "times": k} for n, k in ov["tools"]] or [{"tool": "none", "times": 0}], hide_index=True)
        st.markdown("### Chatty fake customers")
        only = st.checkbox("Only failed chats", False)
        for c in data.load(lambda conn: data.chats(conn, run, only)):
            label = ("PASSED" if c["passed"] else "FAILED") + (" (known finding)" if c["known_finding"] else "")
            with st.expander(f"{c['case_id']}  {c['intent']}  {label}"):
                if c["known_finding"]:
                    st.caption("Known open finding: " + c["known_finding"])
                for m in c["transcript"]:
                    who = {"customer": "Customer", "bot": "Bot", "owner": "Owner"}.get(m["from"], "(alert to owner)")
                    st.markdown(f"**{who}:** {m['text']}")
    else:
        ov = data.load(lambda c: data.live_overview(c))
        t = ov["totals"]
        st.subheader("Live bot: last 7 days")
        if not t["n"] and not ov["release_flags"]:
            st.info("No live recordings yet. They start after the recorder patch is installed on PythonAnywhere and RECORD_ENABLED=1 is set. Until then this side stays empty.")
        c1, c2, c3 = st.columns(3)
        c1.metric("Recorded answers", t["n"])
        c2.metric("With a rule flag", t["flagged"])
        c3.metric("Not sent to the customer", t["not_sent"])
        st.markdown("**Recordings per day**")
        st.bar_chart({str(d["day"]): d["n"] for d in ov["per_day"]} or {"none": 0})
        a, b = st.columns(2)
        a.markdown("**Rule flags (last 14 days)**")
        a.dataframe([{"flag": f, "times": n} for f, n in ov["flags"]] or [{"flag": "none", "times": 0}], hide_index=True)
        b.markdown("**Scores (sample checks)**")
        b.dataframe([{"method": s["method"], "scored": s["n"], "passed": s["passed"]} for s in ov["scores"]] or [{"method": "none yet", "scored": 0, "passed": 0}], hide_index=True)
        if ov["release_flags"]:
            st.markdown("**Release flags**")
            st.dataframe([{"name": f["name"], "value": f["value"], "updated": str(f["updated"])[:19]} for f in ov["release_flags"]], hide_index=True)
        st.markdown("**Flagged answers**")
        st.dataframe([{"id": r["id"], "when": str(r["created"])[:19], "flags": ", ".join(r["flags"]), "customer": r["user_text"][:90], "bot": r["reply"][:90]} for r in ov["flagged"]], hide_index=True)
        st.markdown("**Latest answers**")
        st.dataframe([{"id": r["id"], "when": str(r["created"])[:19], "business": r["business"], "customer": r["user_text"][:90], "bot": r["reply"][:90]} for r in ov["recent"]], hide_index=True)
except Exception as e:                                    # show a plain message, not a wall of red text
    st.error(f"Could not read the database: {type(e).__name__}: {e}")
    st.write("Check that Postgres is running and DATABASE_URL is set. For the Live side also run:  python -m tools.migrate upgrade")
