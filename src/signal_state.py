"""Persist the last signal per ticker so the daily Telegram message can show only what changed."""

import json
import os

from criteria import LynchResult

STATE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "last_signals.json")


def state_key(market: str, ticker: str) -> str:
    return f"{market}:{ticker}"


def load_previous_signals(path: str = STATE_PATH) -> dict[str, str] | None:
    """Return {"market:ticker": signal} from the previous run, or None on the first run."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("signals", {})
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def save_signals(all_results: dict[str, list[LynchResult]], date_str: str, path: str = STATE_PATH) -> None:
    """Replace the stored signals of the markets in this run; keep other markets untouched."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    signals = {
        key: sig
        for key, sig in (load_previous_signals(path) or {}).items()
        if key.split(":", 1)[0] not in all_results
    }
    signals.update({
        state_key(market, r.ticker): r.signal
        for market, results in all_results.items()
        for r in results
    })
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"date": date_str, "signals": dict(sorted(signals.items()))}, f, indent=1, ensure_ascii=False)
        f.write("\n")
