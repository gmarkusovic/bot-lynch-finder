import numpy as np
import pandas as pd

from criteria import apply_lynch_filters
from signals import evaluate_signal
from technical import compute_rsi, compute_technical, is_illiquid


def _trend(n: int = 260, seed: int = 1) -> pd.Series:
    rng = np.random.default_rng(seed)
    return pd.Series(100 + np.cumsum(rng.normal(0, 1, n)))


def test_rsi_in_range():
    rsi = compute_rsi(_trend())
    assert 0 < rsi < 100


def test_rsi_flat_prices_is_none():
    assert compute_rsi(pd.Series([10.0] * 40)) is None


def test_rsi_only_gains_is_100():
    assert compute_rsi(pd.Series(range(1, 41), dtype=float)) == 100.0


def test_flat_stock_is_illiquid_and_gets_no_sell_signal():
    closes = pd.Series([10.0] * 240 + [10.0, 10.1, 10.1, 10.1, 10.1, 10.2, 10.2, 10.2, 10.2, 10.2, 10.3, 10.3, 10.3, 10.3, 10.3])
    assert is_illiquid(closes)
    tech = compute_technical(closes)
    assert tech.illiquid and tech.rsi is None
    data = {
        "ticker": "EMB", "name": "Embonor", "sector": "Consumer", "industry": "Beverages",
        "price": 10.3, "market_cap": 1e9, "pe": 10.0, "earnings_growth": 0.3,
        "debt_to_equity": 0.6, "free_cash_flow": 1.0, "dividend_yield": 0.0,
    }
    r = evaluate_signal(apply_lynch_filters(data), tech)
    assert r.signal == "NEUTRAL"
    assert "Poca liquidez" in r.signal_reason


def test_liquid_series_not_illiquid():
    assert not is_illiquid(_trend())
