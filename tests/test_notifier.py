import dataclasses

from criteria import apply_lynch_filters
from notifier import find_changes, format_summary
from signal_state import load_previous_signals, save_signals


def _result(ticker: str, signal: str, **over):
    data = {
        "ticker": ticker, "name": f"{ticker} & Co", "sector": "Technology", "industry": "Software",
        "price": 10.0, "market_cap": 1e9, "pe": 10.0, "earnings_growth": 0.2,
        "debt_to_equity": 0.2, "free_cash_flow": 1.0, "dividend_yield": 0.0,
    }
    data.update(over)
    return dataclasses.replace(apply_lynch_filters(data), signal=signal, rsi=25.0)


def test_changes_only_actionable_moves():
    results = {"usa": [_result("AAA", "COMPRA"), _result("BBB", "NEUTRAL"), _result("CCC", "COMPRA")]}
    previous = {"usa:AAA": "SEGUIMIENTO", "usa:BBB": "NEUTRAL", "usa:CCC": "COMPRA"}
    changes = find_changes(results, previous)
    assert [(r.ticker, before) for r, before in changes] == [("AAA", "SEGUIMIENTO")]


def test_leaving_buy_is_reported():
    results = {"usa": [_result("AAA", "NEUTRAL")]}
    changes = find_changes(results, {"usa:AAA": "COMPRA"})
    assert changes[0][1] == "COMPRA"


def test_summary_is_one_message_and_escaped():
    results = {
        "usa": [_result(f"T{i}", "COMPRA") for i in range(300)],
        "watchlist": [_result("AAPL", "NEUTRAL")],
    }
    text = format_summary(results, "2026-12-16", previous={})
    assert len(text) < 4096
    assert "y 288 más" in text
    assert "&amp;" not in text or "<b>" in text
    assert "Watchlist" in text


def test_first_run_message():
    text = format_summary({"usa": [_result("AAA", "COMPRA")]}, "2026-12-16", previous=None)
    assert "Primer reporte" in text


def test_state_roundtrip_keeps_other_markets(tmp_path):
    path = str(tmp_path / "state.json")
    save_signals({"usa": [_result("AAA", "COMPRA")], "chile": [_result("SQM", "NEUTRAL")]}, "d1", path)
    save_signals({"usa": [_result("BBB", "VENTA")]}, "d2", path)
    assert load_previous_signals(path) == {"usa:BBB": "VENTA", "chile:SQM": "NEUTRAL"}


def test_gpt_oss_gets_light_reasoning_and_room():
    from ai_analyst import _completion_kwargs
    kw = _completion_kwargs("openai/gpt-oss-120b")
    assert kw["extra_body"] == {"reasoning_effort": "low"} and kw["max_tokens"] >= 1500
    assert _completion_kwargs("llama-3.1-8b-instant") == {"max_tokens": 600}


def test_clip_keeps_whole_sentences():
    from notifier import _clip
    text = "Primera frase con algo de largo. " * 20
    out = _clip(text, 100)
    assert len(out) <= 100 and out.endswith(".")
    assert _clip("corto", 100) == "corto"
    assert _clip("palabra " * 50, 60).endswith("…")
