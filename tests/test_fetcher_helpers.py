import pandas as pd
import pytest

import fetcher


def test_dividend_yield_prefers_rate_over_price():
    info = {"dividendRate": 3.32, "currentPrice": 400.0, "dividendYield": 0.83}
    assert fetcher._dividend_yield(info) == pytest.approx(0.0083)


def test_dividend_yield_percent_field_is_divided():
    assert fetcher._dividend_yield({"dividendYield": 0.88}) == pytest.approx(0.0088)


def test_dividend_yield_trailing_decimal():
    assert fetcher._dividend_yield({"trailingAnnualDividendYield": 0.031}) == pytest.approx(0.031)


def test_dividend_yield_missing():
    assert fetcher._dividend_yield({}) == 0.0


def test_debt_to_equity_percent_to_ratio():
    assert fetcher._debt_to_equity({"debtToEquity": 30.27}) == pytest.approx(0.3027)
    assert fetcher._debt_to_equity({}) is None


def _stmt(values: list[float], row: str = "Diluted EPS") -> pd.DataFrame:
    cols = pd.to_datetime([f"{2025 - i}-12-31" for i in range(len(values))])
    return pd.DataFrame([values], index=[row], columns=cols)


def test_eps_cagr_three_years():
    # newest first, like yfinance: 2025=1.331, 2022=1.0 -> 10% a year
    stmt = _stmt([1.331, 1.21, 1.1, 1.0])
    assert fetcher._eps_cagr(stmt) == pytest.approx(0.10, abs=1e-6)


def test_eps_cagr_falls_back_to_net_income():
    stmt = _stmt([200.0, 150.0, 100.0], row="Net Income")
    assert fetcher._eps_cagr(stmt) == pytest.approx((2.0 ** 0.5) - 1)


def test_eps_cagr_rejects_negative_base():
    assert fetcher._eps_cagr(_stmt([2.0, 1.0, -0.5])) is None


def test_eps_cagr_needs_three_points():
    assert fetcher._eps_cagr(_stmt([2.0, 1.0])) is None
    assert fetcher._eps_cagr(None) is None


def test_resolve_growth_caps_outliers(monkeypatch):
    monkeypatch.setattr(fetcher, "fetch_eps_growth", lambda t: None)
    growth, source = fetcher._resolve_growth("ABBV", {"earningsGrowth": 22.8}, None)
    assert growth == fetcher.GROWTH_CAP
    assert "tope" in source


def test_resolve_growth_prefers_multi_year(monkeypatch):
    monkeypatch.setattr(fetcher, "fetch_eps_growth", lambda t: 0.12)
    growth, source = fetcher._resolve_growth("MSFT", {"earningsGrowth": 0.4}, {"earnings_growth": 0.3})
    assert growth == pytest.approx(0.12)
    assert source == "EPS anual (CAGR)"
