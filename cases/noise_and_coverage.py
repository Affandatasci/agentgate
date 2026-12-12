"""Noise mutators (make a clean message messy) and the coverage matrix (which kinds of
cases do we have, and which cells are empty)."""
import random
import re

SHORT = {"please": "pls", "you": "u", "your": "ur", "are": "r", "thanks": "thx", "tomorrow": "tmrw"}


def typos(text, seed=0):
    rng = random.Random(seed)
    words = text.split()
    for i, w in enumerate(words):
        if len(w) > 4 and rng.random() < 0.4:
            j = rng.randrange(1, len(w) - 1)
            words[i] = w[:j] + w[j + 1:]          # drop one letter
    return " ".join(words)


def shorthand(text):
    return " ".join(SHORT.get(w.lower(), w) for w in text.split())


def shout(text):
    return text.upper() + "???"


def add_emoji(text):
    return text + " \U0001F600"


def run_on(text):
    return re.sub(r"[?.!]", "", text).replace("  ", " ")


MUTATORS = {"typos": typos, "shorthand": shorthand, "shout": shout, "emoji": add_emoji, "run_on": run_on}


def mutate_case(case, name):
    """Copy a case with one message changed. Same checks, harder input."""
    c = dict(case)
    c["messages"] = [MUTATORS[name](m) for m in case["messages"]]
    c["id"] = case["id"] + "+" + name
    c["difficulty"] = "hard"
    c["persona"] = "messy"
    return c


def coverage_matrix(cases):
    """Counts by intent x channel. Returns (table, empty_cells)."""
    intents = sorted({c["intent"] for c in cases})
    channels = sorted({c["channel"] for c in cases})
    table = {i: {ch: 0 for ch in channels} for i in intents}
    for c in cases:
        table[c["intent"]][c["channel"]] += 1
    empty = [(i, ch) for i in intents for ch in channels if table[i][ch] == 0]
    return table, empty


if __name__ == "__main__":
    import json
    import config
    cs = [json.loads(l) for l in config.CASES_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    table, empty = coverage_matrix(cs)
    for i, row in table.items():
        print(f"{i:24} " + "  ".join(f"{ch}={n:3}" for ch, n in row.items()))
    print("empty cells:", empty)
