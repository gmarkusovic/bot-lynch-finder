from criteria import apply_lynch_filters, apply_lynch_filters_watchlist, is_financial


def _data(**over) -> dict:
    base = {
        "ticker": "XYZ", "name": "XYZ Corp", "sector": "Technology", "industry": "Software",
        "price": 10.0, "market_cap": 1e9, "pe": 10.0, "earnings_growth": 0.20,
        "debt_to_equity": 0.3, "free_cash_flow": 1e6, "dividend_yield": 0.01,
        "growth_source": "EPS anual (CAGR)",
    }
    base.update(over)
    return base


def test_passes_with_low_debt():
    r = apply_lynch_filters(_data())
    assert r.passes_all
    assert r.peg == 0.5
    assert r.growth_source == "EPS anual (CAGR)"


def test_missing_debt_fails_for_non_financials():
    assert not apply_lynch_filters(_data(debt_to_equity=None)).passes_all


def test_high_debt_fails():
    assert not apply_lynch_filters(_data(debt_to_equity=0.8)).passes_all


def test_banks_skip_debt_rule_and_are_flagged():
    r = apply_lynch_filters(_data(sector="Financial Services", industry="Banks - Regional", debt_to_equity=None))
    assert r.passes_all
    assert r.is_financial


def test_is_financial():
    assert is_financial("Financial Services", "Insurance - Life")
    assert not is_financial("Financial Services", "Financial Data & Stock Exchanges")
    assert not is_financial("Technology", "Software")


def test_watchlist_never_none():
    r = apply_lynch_filters_watchlist(_data(pe=None, earnings_growth=None))
    assert r is not None and not r.passes_all
