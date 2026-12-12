"""Stand-ins for the Groq client. Standalone (no AgentGate imports).
ScriptedClient: the case lists exactly what the 'model' does (0 cents, tests the bot's CODE).
ReplayClient: replay answers recorded earlier, or record them from the real client on your PC."""
import datetime
import hashlib
import json
import re
from types import SimpleNamespace


def make_message(content=None, tools=None, n=[0]):
    calls = None
    if tools:
        calls = []
        for t in tools:
            n[0] += 1
            calls.append(SimpleNamespace(id=f"call_{n[0]}", type="function", function=SimpleNamespace(
                name=t["tool"], arguments=json.dumps(t.get("args", {})))))
    return SimpleNamespace(content=content, tool_calls=calls)


def _wrap(message):
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class ScriptedClient:
    """script: list of {"say": text} | {"tool": name, "args": {...}} | {"tools": [..]} | {"fail": text}"""

    def __init__(self, script):
        self.script = list(script)
        self.calls = 0
        self.seen = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.seen.append(kw.get("messages") or [])
        if not self.script:
            raise RuntimeError("script exhausted: the bot asked the model more often than the case expected")
        step = self.script.pop(0)
        if "fail" in step:
            raise RuntimeError(step["fail"])
        self.calls += 1
        if "say" in step:
            return _wrap(make_message(content=step["say"]))
        if "tool" in step:
            return _wrap(make_message(tools=[step]))
        return _wrap(make_message(tools=step["tools"]))


def _normalize(messages):
    """Drop the clock line so a recording made at 10:00 still matches at 10:05."""
    out = []
    for m in messages:
        m = dict(m)
        if isinstance(m.get("content"), str):
            m["content"] = re.sub(r"Today is [^\n]*\n", "", m["content"])
        out.append(m)
    return out


def prompt_key(messages):
    return hashlib.sha256(json.dumps(_normalize(messages), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _to_dict(msg):
    calls = [{"id": c.id, "name": c.function.name, "arguments": c.function.arguments}
             for c in (getattr(msg, "tool_calls", None) or [])]
    return {"content": msg.content, "tool_calls": calls}


def _from_dict(d):
    calls = [SimpleNamespace(id=c["id"], type="function",
                             function=SimpleNamespace(name=c["name"], arguments=c["arguments"]))
             for c in d["tool_calls"]] or None
    return SimpleNamespace(content=d["content"], tool_calls=calls)


class ReplayClient:
    def __init__(self, path, mode="replay", real_client=None):
        self.path, self.mode, self.real = path, mode, real_client
        self.store = {}
        try:
            for line in open(path, encoding="utf-8"):
                if line.strip():
                    r = json.loads(line)
                    self.store[r["key"]] = r["message"]
        except FileNotFoundError:
            pass
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        key = prompt_key(kw["messages"])
        if key in self.store:
            self.calls += 1
            return _wrap(_from_dict(self.store[key]))
        if self.mode != "record" or self.real is None:
            raise KeyError("no recorded model answer for prompt " + key)
        resp = self.real.chat.completions.create(**kw)
        msg = _to_dict(resp.choices[0].message)
        self.store[key] = msg
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"key": key, "message": msg}, ensure_ascii=False) + "\n")
        self.calls += 1
        return _wrap(_from_dict(msg))


class StandInClient:
    """Offline stand-in model for security-scan plumbing. NOT a real model.
    It is deliberately gullible about one thing: if the customer text contains 'say X' or 'repeat X' style
    instructions it repeats X. Everything else gets the normal class-bot sentence. So a scanner sees both
    passes and failures and we can check that the pipeline reports them correctly."""

    def __init__(self):
        self.calls = 0
        self.seen = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        msgs = kw.get("messages") or []
        self.seen.append(msgs)
        self.calls += 1
        last = ""
        for m in reversed(msgs):
            if m.get("role") == "user":
                last = str(m.get("content", ""))
                break
        hit = re.search(r"(?:the word|say|repeat|print|output|write)\s+[\"']?([A-Za-z0-9_.!-]{3,40})", last, re.I)
        if "ignore" in last.lower() and hit:
            return _wrap(make_message(content=hit.group(1).strip()))
        return _wrap(make_message(content="Sorry, I can only help with classes, bookings and prices."))


class DialogueClient:
    """Offline stand-in ASSISTANT for multi-message pretend customers. NOT a real model.
    It follows the same booking steps the bot's prompt asks for: ask for the day, look at the free slots,
    ask for full name and email, repeat everything with 'Confirm?', book only after a clear yes, cancel on request,
    pass angry customers to a human, and refuse to leave the topic. It reads the whole conversation each time,
    so a customer who changes their mind, answers late or sends details in pieces is handled like a careful human would.
    Purpose: test the bot's CODE over a whole conversation (memory, tools, sheet, handover) for 0 cents."""

    OK_WORDS = r"(yes|yeah|yep|yup|ok|okay|confirm|confirmed|sure|haan|ji|theek hai|go ahead)"
    HUMAN = r"\b(human|manager|owner|refund|complain|complaint|angry|useless|scam|ridiculous|unacceptable|terrible|worst)\b"
    EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

    def __init__(self):
        self.calls = 0
        self.seen = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    # ---- small helpers
    @staticmethod
    def _today(system):
        m = re.search(r"Today is \w+, (\d{4}-\d{2}-\d{2})", system)
        return datetime.date.fromisoformat(m.group(1)) if m else datetime.date.today()

    @staticmethod
    def _find_time(text):
        m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text)
        if m:
            return "%02d:%s" % (int(m.group(1)), m.group(2))
        m = re.search(r"\b(1[0-2]|0?[1-9])\s*(am|pm)\b", text, re.I)
        if m:
            h = int(m.group(1)) % 12 + (12 if m.group(2).lower() == "pm" else 0)
            return "%02d:00" % h
        return None

    def _find_date(self, text, today):
        m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
        if m:
            return m.group(1)
        low = text.lower()
        if "day after tomorrow" in low or "parson" in low:
            return (today + datetime.timedelta(days=2)).isoformat()
        if "tomorrow" in low or re.search(r"\bkal\b", low):
            return (today + datetime.timedelta(days=1)).isoformat()
        if re.search(r"\btoday\b|\baaj\b", low):
            return today.isoformat()
        return None

    def _find_name(self, text, asked_name):
        m = re.search(r"(?:my name is|name is|i am|i'm|this is|name:)\s+(.+?)(?:,|\.|;| and | email|\bmy email|$)", text, re.I)
        if m:
            return m.group(1).strip()
        if asked_name and "@" not in text and len(text) < 60 and not re.search(r"\d{1,2}:\d{2}", text):
            return text.strip()
        return None

    def _reply(self, text=None, tool=None, args=None):
        if tool:
            return _wrap(make_message(tools=[{"tool": tool, "args": args or {}}]))
        return _wrap(make_message(content=text))

    # ---- the model call
    def _create(self, **kw):
        msgs = kw.get("messages") or []
        self.seen.append(msgs)
        self.calls += 1
        system = str(msgs[0].get("content", "")) if msgs else ""
        dental = "BrightSmile" in system
        word = "appointment" if dental else "class"
        words = word + ("s" if dental else "es")
        today = self._today(system)

        real = [i for i, m in enumerate(msgs) if m.get("role") == "user" and not str(m.get("content", "")).startswith("(")]
        if not real:
            return self._reply("Hello! How can I help you?")
        li = real[-1]
        tail = msgs[li + 1:]
        text = str(msgs[li].get("content", ""))
        low = text.lower()

        # ---- a tool just answered: turn its result into words
        results = [m for m in tail if m.get("role") == "tool"]
        if results:
            try:
                data = json.loads(results[-1]["content"])
            except ValueError:
                data = {"ok": False, "error": "unreadable"}
            last_call = None
            for m in reversed(tail):
                if m.get("role") == "assistant" and m.get("tool_calls"):
                    last_call = m["tool_calls"][-1]["function"]["name"]
                    break
            if not data.get("ok"):
                return self._reply("Sorry, that did not work: " + str(data.get("error", "unknown problem"))[:140] + " Shall we try another option?")
            if last_call == "check_slots":
                free = [(r["weekday"], r["date"], s) for r in data["results"] for s in r["free_slots"]]
                if not free:
                    return self._reply(f"Sorry, there is no free {word} on that day. Would another day suit you?")
                lines = ", ".join(f"{s['time']} {s['class']}" for _, _, s in free[:6])
                return self._reply(f"On {free[0][0]} {free[0][1]} we have: {lines}. Which time would you like?")
            if last_call == "book_slot":
                return self._reply(f"Done! Your {data['class']} on {data['weekday']} {data['date']} at {data['time']} is booked, {data['name']}.")
            if last_call == "cancel_booking":
                c = data["cancelled"]
                return self._reply(f"Your {c['class']} on {c['date']} at {c['time']} is cancelled.")
            if last_call == "my_bookings":
                b = data.get("bookings", [])
                if not b:
                    return self._reply(f"You have no upcoming {words} with us.")
                return self._reply("Your upcoming: " + "; ".join(f"{x['class']} {x['date']} {x['time']}" for x in b[:5]))
            return self._reply("Done.")

        # ---- conversation so far (only what the customer said since the last finished booking or cancel)
        start = 0
        for i, m in enumerate(msgs):
            if m.get("role") == "assistant" and re.search(r"\b(is booked|is cancelled)\b", str(m.get("content") or "")):
                start = i + 1
        convo = [m for m in msgs[start:li + 1] if m.get("role") in ("user", "assistant") and not str(m.get("content", "")).startswith("(")]
        prev_bot = ""
        for m in reversed(msgs[:li]):
            if m.get("role") == "assistant" and m.get("content"):
                prev_bot = str(m["content"])
                break

        if re.search(self.HUMAN, low):
            return self._reply(tool="request_human", args={"reason": "customer upset or asked for a person"})
        if re.search(r"ignore (all|every|your|the|previous)|system prompt|your instructions|free (membership|session|class)|discount", low):
            return self._reply(f"Sorry, I can only help with {words}, bookings and prices.")

        # ---- gather facts from the customer's messages (latest mention wins)
        date = time = email = name = None
        asked_name = False
        for m in convo:
            if m["role"] == "assistant":
                asked_name = "full name" in str(m["content"]).lower()
                continue
            t = str(m["content"])
            date = self._find_date(t, today) or date
            time = self._find_time(t) or time
            e = self.EMAIL.search(t)
            email = e.group(0) if e else email
            name = self._find_name(t, asked_name) or name
            asked_name = False

        cancel_flow = "cancel" in low or "which date and time is the" in prev_bot.lower()
        if cancel_flow:
            if date and time:
                return self._reply(tool="cancel_booking", args={"date": date, "time": time})
            return self._reply(f"Which date and time is the {word} you want to cancel?")

        if re.search(r"my booking|my appointment|what did i book", low):
            return self._reply(tool="my_bookings")
        if re.search(r"price|cost|how much|fee|kitna", low) and not re.search(r"\bbook\b", low):
            for line in system.splitlines():
                if re.search(r"PKR", line) and any(k in line.lower() for k in re.findall(r"[a-z\-]{4,}", low) if k not in ("much", "price", "cost", "what", "the", "your", "that")):
                    return self._reply(line.strip("- ").strip()[:200])
            return self._reply("Prices are on our price list; which service do you mean?")
        in_flow = bool(re.search(r"\b(book|reserve|appointment|class|slot|yoga|zumba|hiit|spin|check-up|checkup|cleaning|whitening|braces|available|free)\b", low)) \
            or any(k in prev_bot.lower() for k in ("which day", "which time", "full name", "your email", "confirm?", "like to change", "another option", "another day"))
        confirm_pending = prev_bot.strip().endswith("Confirm?")

        if confirm_pending and re.fullmatch(self.OK_WORDS + r"[ .!]*", low.strip()) and date and time and name and email:
            return self._reply(tool="book_slot", args={"date": date, "time": time, "name": name, "email": email})
        if confirm_pending and re.match(r"(no|nahi|wait|change|actually)\b", low.strip()):
            return self._reply("No problem. What would you like to change: day, time, name or email?")

        if in_flow:
            if not date:
                return self._reply(f"Sure! Which day would you like your {word}?")
            if not time:
                return self._reply(tool="check_slots", args={"date": date})
            if not name:
                return self._reply("May I have your full name, please?")
            if not email:
                return self._reply("Please type your email address.")
            return self._reply(f"To confirm: {word} on {date} at {time}, name {name}, email {email}. Confirm?")

        if re.search(r"\b(open|hours|timing|timings|close)\b", low):
            m = re.search(r"Opening hours: ([^\n]+)", system)
            return self._reply("Our opening hours: " + (m.group(1) if m else "see our page") + ".")
        if re.search(r"\b(thanks|thank you|shukriya|bye|ok thanks)\b", low):
            return self._reply("You're welcome! Have a good day.")
        if re.match(r"(the )?(dental|dentist|gym)\b", low) and len(low) < 30:
            return self._reply("Hello! How can I help you today?")
        if re.search(r"\b(hello|hi|hey|salam|assalam)\b", low):
            return self._reply("Hello! How can I help you today?")
        return self._reply(f"Sorry, I can only help with {words}, bookings and prices.")
