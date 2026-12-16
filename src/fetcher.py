"""Download fundamental and historical price data from Yahoo Finance via yfinance."""

import time
import pandas as pd
import yfinance as yf
from cmf_fetcher import fetch_cmf_fundamentals


GROWTH_CAP = 0.50


def _dividend_yield(info: dict) -> float:
    """
    Return dividend yield as a decimal (0.0088 = 0.88%).
    yfinance >= 0.2.5x reports dividendYield in percent (0.88), which the old
    "divide only if > 1" heuristic misread as 88%. Prefer the unambiguous
    sources first: dividendRate / price, then trailingAnnualDividendYield.
    """
    rate = info.get("dividendRate")
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    if rate and price and price > 0:
        return float(rate) / float(price)
    trailing = info.get("trailingAnnualDividendYield")
    if trailing:
        return float(trailing)
    raw = info.get("dividendYield")
    return float(raw) / 100 if raw else 0.0


def _debt_to_equity(info: dict) -> float | None:
    """yfinance reports debtToEquity in percent (30.27 = 0.30x). Return a ratio."""
    raw = info.get("debtToEquity")
    return float(raw) / 100 if raw is not None else None


def _eps_cagr(income_stmt: pd.DataFrame | None) -> float | None:
    """
    Multi-year EPS growth (CAGR) from yfinance's annual income statement.
    Lynch looked at sustained growth, not a single quarter. Needs at least
    three annual points with positive first and last EPS.
    """
    if income_stmt is None or income_stmt.empty:
        return None
    for row in ("Diluted EPS", "Basic EPS", "Net Income"):
        if row not in income_stmt.index:
            continue
        series = income_stmt.loc[row].dropna()
        if len(series) < 3:
            continue
        series = series.sort_index()
        first, last = float(series.iloc[0]), float(series.iloc[-1])
        years = len(series) - 1
        if first <= 0 or last <= 0:
            return None
        return (last / first) ** (1 / years) - 1
    return None


def fetch_eps_growth(ticker: str, sleep: float = 0.3) -> float | None:
    try:
        stmt = yf.Ticker(ticker).income_stmt
        time.sleep(sleep)
        return _eps_cagr(stmt)
    except Exception:
        time.sleep(sleep)
        return None


def _resolve_growth(ticker: str, info: dict, cmf: dict | None) -> tuple[float | None, str]:
    """
    Pick the growth figure used for PEG, in order of reliability:
    multi-year EPS CAGR > CMF annual net income growth > yfinance quarterly.
    Capped at GROWTH_CAP because Lynch distrusted growth rates above ~50%.
    """
    growth = fetch_eps_growth(ticker)
    source = "EPS anual (CAGR)"
    if growth is None and cmf and cmf.get("earnings_growth") is not None:
        growth, source = cmf["earnings_growth"], "CMF anual"
    if growth is None:
        growth, source = _get_growth(info), "trimestral"
    if growth is not None and growth > GROWTH_CAP:
        growth, source = GROWTH_CAP, f"{source}, tope {int(GROWTH_CAP * 100)}%"
    return growth, source


def _get_growth(info: dict) -> float | None:
    """
    Prefer earningsGrowth over earningsQuarterlyGrowth.
    Uses explicit None check to avoid treating 0.0 (zero growth) as missing.
    """
    annual = info.get("earningsGrowth")
    if annual is not None:
        return annual
    return info.get("earningsQuarterlyGrowth")


def _pick(cmf: dict | None, key: str, fallback):
    value = cmf.get(key) if cmf else None
    return value if value is not None else fallback


def fetch_fundamentals(ticker: str, sleep: float = 0.3) -> dict | None:
    """
    Return a dict of fundamental data for `ticker`, or None if data is insufficient.
    For Chilean tickers (.SN), augments yfinance data with CMF fundamentals when available.
    Sleeps `sleep` seconds after each call to avoid Yahoo Finance rate-limiting.
    """
    try:
        info = yf.Ticker(ticker).info
        time.sleep(sleep)

        pe = info.get("trailingPE")
        if pe is None or pe <= 0:
            return None

        cmf = fetch_cmf_fundamentals(ticker) if ticker.endswith(".SN") else None
        growth, growth_source = _resolve_growth(ticker, info, cmf)

        if growth is None or growth <= 0:
            return None

        return {
            "ticker":        ticker,
            "name":          info.get("shortName", ticker),
            "sector":        info.get("sector", ""),
            "industry":      info.get("industry", ""),
            "price":         info.get("currentPrice"),
            "market_cap":    info.get("marketCap"),
            "pe":            pe,
            "earnings_growth": growth,
            "growth_source":   growth_source,
            "debt_to_equity":  _pick(cmf, "debt_to_equity", _debt_to_equity(info)),
            "free_cash_flow":  _pick(cmf, "free_cash_flow", info.get("freeCashflow")),
            "dividend_yield":  _dividend_yield(info),
            "total_cash":    info.get("totalCash"),
            "total_debt":    info.get("totalDebt"),
            "trailing_eps":  info.get("trailingEps"),
        }
    except Exception:
        time.sleep(sleep)
        return None


def fetch_fundamentals_lenient(ticker: str, sleep: float = 0.3) -> dict | None:
    """
    Like fetch_fundamentals but returns partial data even without PE/growth.
    For Chilean tickers (.SN), augments yfinance data with CMF fundamentals when available.
    Used for watchlist mode where technical data is always wanted.
    """
    try:
        info = yf.Ticker(ticker).info
        time.sleep(sleep)

        if not info.get("shortName") and not info.get("currentPrice"):
            return None

        pe = info.get("trailingPE")
        cmf = fetch_cmf_fundamentals(ticker) if ticker.endswith(".SN") else None
        growth, growth_source = _resolve_growth(ticker, info, cmf)

        return {
            "ticker":        ticker,
            "name":          info.get("shortName", ticker),
            "sector":        info.get("sector", ""),
            "industry":      info.get("industry", ""),
            "price":         info.get("currentPrice"),
            "market_cap":    info.get("marketCap"),
            "pe":            pe if (pe and pe > 0) else None,
            "earnings_growth": growth if (growth and growth > 0) else None,
            "growth_source":   growth_source,
            "debt_to_equity":  _pick(cmf, "debt_to_equity", _debt_to_equity(info)),
            "free_cash_flow":  _pick(cmf, "free_cash_flow", info.get("freeCashflow")),
            "dividend_yield":  _dividend_yield(info),
            "total_cash":    info.get("totalCash"),
            "total_debt":    info.get("totalDebt"),
            "trailing_eps":  info.get("trailingEps"),
        }
    except Exception:
        time.sleep(sleep)
        return None


def fetch_history(ticker: str, period: str = "1y", sleep: float = 0.2) -> pd.Series | None:
    """
    Return a pandas Series of daily closing prices for `ticker`.
    Returns None if fewer than 35 bars are available (minimum for MACD).
    1y gives ~250 bars, enough for SMA200.
    """
    try:
        hist = yf.Ticker(ticker).history(period=period)
        time.sleep(sleep)
        if hist.empty:
            return None
        closes = hist["Close"].dropna()
        return closes if len(closes) >= 35 else None
    except Exception:
        time.sleep(sleep)
        return None
