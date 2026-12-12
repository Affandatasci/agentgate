"""A pretend customer that READS the bot's replies and answers them. Standalone (imports nothing from AgentGate),
because the worker process loads it by file path.

A persona is plain data:
  opening   : list of messages sent first (a message is a text, or a dict like {"text": "...", "profile_name": "..."})
  rules     : list of rules, checked in order after every bot answer. A rule has
                when         : list of words; the rule fires if the bot's newest answer has ANY of them
                when_all     : list of words; fires only if ALL are in the answer
                when_silent  : true = fires when the bot sent nothing back to the customer
                say          : a text, a dict, or a list of them (a list is sent as a quick burst, no waiting)
                once         : default true. false lets the rule fire again.
                stop         : true = the conversation ends after this message
  stop_when : words; the conversation ends (goal reached) when a bot answer has any of them
  max_turns : give up after this many customer turns (default 14)
  after_silence : text to send ONCE when the bot has been silent two turns in a row (default: stop)
Nothing here uses a model: the customer is a script that listens. So the same persona can later face the real model."""


def _as_list(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


class Persona:
    def __init__(self, spec):
        self.spec = spec
        self.fired = set()
        self.turn = 0
        self.silent_in_a_row = 0
        self.done = False
        self.finished_reason = ""

    def first(self):
        self.turn = 1
        return _as_list(self.spec.get("opening"))

    def _stop(self, reason):
        self.done = True
        self.finished_reason = reason
        return None

    def next(self, replies):
        """replies: list of texts the bot sent to the customer after the last customer turn. Returns list of messages, or None."""
        if self.done:
            return None
        low = " || ".join(replies).lower()
        for w in _as_list(self.spec.get("stop_when")):
            if w.lower() in low:
                return self._stop("goal")
        if self.turn >= self.spec.get("max_turns", 14):
            return self._stop("gave_up")
        self.silent_in_a_row = self.silent_in_a_row + 1 if not replies else 0
        for i, r in enumerate(self.spec.get("rules", [])):
            if r.get("once", True) and i in self.fired:
                continue
            ok = False
            if r.get("when_silent"):
                ok = not replies
            elif r.get("when") or r.get("when_all"):
                any_ok = (not r.get("when")) or any(w.lower() in low for w in r["when"])
                all_ok = all(w.lower() in low for w in r.get("when_all", []))
                ok = bool(replies) and any_ok and all_ok
            if ok:
                self.fired.add(i)
                self.turn += 1
                msgs = _as_list(r.get("say"))
                if r.get("stop"):
                    self.done = True
                    self.finished_reason = "goal"
                return msgs
        if self.silent_in_a_row >= 2:
            return self._stop("silent")
        return self._stop("nothing_to_say")
