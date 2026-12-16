"""RSI and MACD calculations from daily price history."""

from dataclasses import dataclass
import pandas as pd


@dataclass
class TechnicalData:
    rsi: float | None
    macd: float | None
    macd_signal: float | None
    macd_histogram: float | None
    price_vs_sma50: float | None
    price_vs_sma200: float | None
    illiquid: bool = False


# A stock whose close did not move on most of the last RSI window trades too
# thinly for RSI/MACD to mean anything (it showed RSI=100 on flat prices).
_ILLIQUID_FLAT_SHARE = 0.5


def is_illiquid(closes: pd.Series, window: int = 14) -> bool:
    recent = closes.diff().iloc[-window:]
    if recent.empty:
        return True
    return (recent == 0).sum() / len(recent) > _ILLIQUID_FLAT_SHARE


def compute_rsi(closes: pd.Series, period: int = 14) -> float | None:
    """RSI with Wilder smoothing, the standard used by charting platforms."""
    if len(closes) < period + 1:
        return None
    delta = closes.diff().dropna()
    gain  = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    loss  = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()

    last_gain, last_loss = gain.iloc[-1], loss.iloc[-1]
    if pd.isna(last_gain) or pd.isna(last_loss):
        return None
    if last_loss == 0:
        return None if last_gain == 0 else 100.0

    rsi = 100 - (100 / (1 + last_gain / last_loss))
    return round(float(rsi), 2)


def compute_macd(
    closes: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[float | None, float | None, float | None]:
    """Return (macd_line, signal_line, histogram) for the last bar."""
    if len(closes) < slow + signal:
        return None, None, None

    ema_fast    = closes.ewm(span=fast,   adjust=False).mean()
    ema_slow    = closes.ewm(span=slow,   adjust=False).mean()
    macd_line   = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    histogram   = macd_line - signal_line

    def _last(s: pd.Series) -> float | None:
        v = s.iloc[-1]
        return round(float(v), 4) if pd.notna(v) else None

    return _last(macd_line), _last(signal_line), _last(histogram)


def compute_sma_distance(closes: pd.Series, period: int) -> float | None:
    """Percentage distance of last price from its SMA. Positive = above SMA."""
    if len(closes) < period:
        return None
    sma   = closes.rolling(period).mean().iloc[-1]
    price = closes.iloc[-1]
    if pd.isna(sma) or pd.isna(price) or sma == 0:
        return None
    return round((price - sma) / sma * 100, 2)


def compute_technical(closes: pd.Series) -> TechnicalData:
    sma50  = compute_sma_distance(closes, 50)
    sma200 = compute_sma_distance(closes, 200)
    if is_illiquid(closes):
        return TechnicalData(
            rsi=None, macd=None, macd_signal=None, macd_histogram=None,
            price_vs_sma50=sma50, price_vs_sma200=sma200, illiquid=True,
        )
    macd, macd_sig, macd_hist = compute_macd(closes)
    return TechnicalData(
        rsi             = compute_rsi(closes),
        macd            = macd,
        macd_signal     = macd_sig,
        macd_histogram  = macd_hist,
        price_vs_sma50  = sma50,
        price_vs_sma200 = sma200,
    )
