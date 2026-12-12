"""Spending ledger. Every paid call must go through charge().
Building and the kit 1 tests cost 0 cents: nothing here calls a model."""
import json
import config


class BudgetExceeded(RuntimeError):
    pass


def _load():
    if config.LEDGER_FILE.exists():
        return json.loads(config.LEDGER_FILE.read_text())
    return {"spent_cents": 0.0, "entries": []}


def spent():
    return _load()["spent_cents"]


def charge(cents, note, limit=None):
    """Record a cost. Refuses if it would pass the hard stop or the per-command limit."""
    data = _load()
    new_total = data["spent_cents"] + cents
    if new_total > config.LEDGER_HARD_STOP_CENTS:
        raise BudgetExceeded(f"hard stop {config.LEDGER_HARD_STOP_CENTS} cents would be passed")
    if limit is not None and cents > limit:
        raise BudgetExceeded(f"{cents} cents is above the command limit {limit}")
    data["spent_cents"] = new_total
    data["entries"].append({"cents": cents, "note": note})
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.LEDGER_FILE.write_text(json.dumps(data, indent=2))
    return new_total
