"""Turns YOUR real received messages into test cases, after masking.
How: put one message per line in data/my_messages.txt (never commit that file).
Run:  python -m cases.replay_seed   ->  writes cases/replay_cases.jsonl
Names are NOT masked automatically: open the output and fix any real names by hand."""
import json
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config

SRC = config.DATA_DIR / "my_messages.txt"
OUT = config.ROOT / "cases" / "replay_cases.jsonl"


def mask(text):
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<EMAIL>", text)
    text = re.sub(r"\+?\d[\d\s-]{5,}\d", "<NUMBER>", text)
    return text


def load_cases(src=SRC):
    if not Path(src).exists():
        return []
    cases = []
    for i, line in enumerate(Path(src).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if line:
            cases.append(dict(id=f"rep-{i:03d}", group="replay", intent="replay", difficulty="real",
                              persona="real", channel="whatsapp", customer_id="c001", setup=[],
                              messages=[mask(line)], checks={}))   # only 'no crash' is checked
    return cases


if __name__ == "__main__":
    cs = load_cases()
    OUT.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cs) + ("\n" if cs else ""), encoding="utf-8")
    print(len(cs), "replay cases written" if cs else "no data/my_messages.txt found: nothing written")
