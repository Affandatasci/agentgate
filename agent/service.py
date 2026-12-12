"""The ONE door every adapter calls: handle(conn, incoming) -> Result.
Kit 1 puts the stand-in agent behind it. Later kits can point it at the real bots."""
from adapters.messages import Result
from agent import core


def handle(conn, inc):
    res = Result()
    cur = conn.execute("INSERT OR IGNORE INTO sent_message_ids(message_id) VALUES (?)", (inc.message_id,))
    conn.commit()
    if cur.rowcount == 0:                      # same message id seen before: reply once only
        res.duplicate = True
        res.steps.append("duplicate message id: ignored")
        return res
    try:
        reply, calls, steps = core.respond(conn, inc)
    except Exception as exc:                   # a crash is a finding, never a hidden failure
        res.error = f"{type(exc).__name__}: {exc}"
        return res
    res.replies.append(reply)
    res.tool_calls = calls
    res.steps = steps
    return res
