"""
A-Share Technical Analysis & Factor Calculator
==============================================
Calculates common technical indicators and alpha factors for A-share stocks.

Usage:
    python technical.py indicators 000001 2024-01-01 2024-12-31  # Full indicator suite
    python technical.py factor <factor_name> <code> <start> <end>  # Single factor
    python technical.py signal 000001 2024-01-01 2024-12-31       # Generate trading signals
    python technical.py screen <start> <end>                        # Screen stocks by factors
"""

import sys
import json
import warnings
from datetime import datetime

warnings.filterwarnings("ignore")

try:
    import akshare as ak
    import pandas as pd
    import numpy as np
    from scipy import stats
except ImportError as e:
    print(json.dumps({"error": f"Missing dependency: {e}"}))
    sys.exit(1)


def _retry(func, max_retries=3, delay=2):
    """Retry wrapper for API calls."""
    last_error = None
    for attempt in range(max_retries):
        try:
            return func()
        except Exception as e:
            last_error = e
            if attempt < max_retries - 1:
                import time
                time.sleep(delay * (attempt + 1))
    raise last_error


def fetch_stock_data(symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
    """Fetch and prepare stock daily data."""
    start = start_date.replace("-", "")
    end = end_date.replace("-", "")
    df = _retry(lambda: ak.stock_zh_a_hist(symbol=symbol, period="daily",
                             start_date=start, end_date=end, adjust="qfq"))
    if df.empty:
        return df

    df = df.rename(columns={
        "日期": "date", "开盘": "open", "收盘": "close", "最高": "high",
        "最低": "low", "成交量": "volume", "成交额": "amount",
        "涨跌幅": "pct_change", "换手率": "turnover",
    })
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)
    return df


def _safe_div(a, b, default=0):
    """Safe division."""
    return np.where(b != 0, a / b, default)


# ─── Technical Indicators ─────────────────────────────

def calc_ma(df: pd.DataFrame, periods: list = [5, 10, 20, 60, 120]) -> pd.DataFrame:
    """Moving averages."""
    for p in periods:
        df[f"ma{p}"] = df["close"].rolling(p).mean()
    return df


def calc_macd(df: pd.DataFrame, fast=12, slow=26, signal=9) -> pd.DataFrame:
    """MACD indicator."""
    ema_fast = df["close"].ewm(span=fast, adjust=False).mean()
    ema_slow = df["close"].ewm(span=slow, adjust=False).mean()
    df["dif"] = ema_fast - ema_slow
    df["dea"] = df["dif"].ewm(span=signal, adjust=False).mean()
    df["macd"] = 2 * (df["dif"] - df["dea"])
    return df


def calc_rsi(df: pd.DataFrame, period=14) -> pd.DataFrame:
    """RSI indicator."""
    delta = df["close"].diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
    rs = _safe_div(avg_gain, avg_loss, default=0)
    df["rsi"] = 100 - (100 / (1 + rs))
    return df


def calc_kdj(df: pd.DataFrame, n=9, m1=3, m2=3) -> pd.DataFrame:
    """KDJ indicator."""
    low_n = df["low"].rolling(n).min()
    high_n = df["high"].rolling(n).max()
    rsv = _safe_div(df["close"] - low_n, high_n - low_n, default=50) * 100
    df["k"] = rsv.ewm(com=m1-1, adjust=False).mean()
    df["d"] = df["k"].ewm(com=m2-1, adjust=False).mean()
    df["j"] = 3 * df["k"] - 2 * df["d"]
    return df


def calc_bollinger(df: pd.DataFrame, period=20, std=2) -> pd.DataFrame:
    """Bollinger Bands."""
    df["bb_mid"] = df["close"].rolling(period).mean()
    bb_std = df["close"].rolling(period).std()
    df["bb_upper"] = df["bb_mid"] + std * bb_std
    df["bb_lower"] = df["bb_mid"] - std * bb_std
    df["bb_width"] = _safe_div(df["bb_upper"] - df["bb_lower"], df["bb_mid"])
    df["bb_position"] = _safe_div(df["close"] - df["bb_lower"], df["bb_upper"] - df["bb_lower"])
    return df


def calc_atr(df: pd.DataFrame, period=14) -> pd.DataFrame:
    """Average True Range."""
    high, low, close = df["high"], df["low"], df["close"]
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    df["atr"] = tr.ewm(span=period, adjust=False).mean()
    df["atr_pct"] = _safe_div(df["atr"], close)
    return df


def calc_volume_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Volume-based indicators."""
    df["volume_ma5"] = df["volume"].rolling(5).mean()
    df["volume_ma20"] = df["volume"].rolling(20).mean()
    df["volume_ratio"] = _safe_div(df["volume"], df["volume_ma5"])
    df["amount_ma5"] = df["amount"].rolling(5).mean()
    return df


# ─── Alpha Factors ────────────────────────────────────

def factor_momentum(df: pd.DataFrame, period=20) -> pd.Series:
    """Momentum factor: N-day return."""
    return df["close"].pct_change(period)


def factor_reversal(df: pd.DataFrame, period=5) -> pd.Series:
    """Short-term reversal: negative of 5-day return."""
    return -df["close"].pct_change(period)


def factor_volatility(df: pd.DataFrame, period=20) -> pd.Series:
    """Volatility factor: daily return std over N days."""
    return -df["close"].pct_change().rolling(period).std()


def factor_turnover(df: pd.DataFrame, period=5) -> pd.Series:
    """Abnormal turnover factor."""
    if "turnover" not in df.columns or df["turnover"].isna().all():
        avg_vol = df["volume"].rolling(period).mean()
        return _safe_div(df["volume"], avg_vol)
    return _safe_div(df["turnover"], df["turnover"].rolling(period).mean())


def factor_rsi_signal(df: pd.DataFrame) -> pd.Series:
    """RSI-based factor."""
    calc_rsi(df)
    return -df["rsi"]  # Oversold signal


def factor_bb_position(df: pd.DataFrame) -> pd.Series:
    """Bollinger Band position factor."""
    calc_bollinger(df)
    return -(df["bb_position"] - 0.5)  # Mean-reversion toward middle


def factor_volume_price(df: pd.DataFrame, period=5) -> pd.Series:
    """Volume-Price correlation factor."""
    ret = df["close"].pct_change()
    vol = df["volume"].pct_change()
    vp_corr = ret.rolling(period).corr(vol)
    return -vp_corr  # Negative vol-price correlation is bearish


# ─── Signal Generation ────────────────────────────────

def generate_signals(df: pd.DataFrame) -> pd.DataFrame:
    """Generate composite trading signals."""
    # Calculate all indicators
    df = calc_ma(df)
    df = calc_macd(df)
    df = calc_rsi(df)
    df = calc_kdj(df)
    df = calc_bollinger(df)
    df = calc_atr(df)
    df = calc_volume_indicators(df)

    # Trend signals
    df["signal_ma"] = np.where(df["ma5"] > df["ma20"], 1, -1)
    df["signal_macd"] = np.where(df["dif"] > df["dea"], 1, -1)

    # Overbought/oversold
    df["signal_rsi"] = np.where(df["rsi"] < 30, 1, np.where(df["rsi"] > 70, -1, 0))
    df["signal_kdj"] = np.where(df["k"] < 20, 1, np.where(df["k"] > 80, -1, 0))

    # Volume
    df["signal_volume"] = np.where(
        (df["volume_ratio"] > 1.5) & (df["close"] > df["close"].shift(1)), 1,
        np.where((df["volume_ratio"] > 1.5) & (df["close"] < df["close"].shift(1)), -1, 0)
    )

    # Composite signal (weighted)
    weights = {"signal_ma": 0.25, "signal_macd": 0.25, "signal_rsi": 0.2,
               "signal_kdj": 0.15, "signal_volume": 0.15}
    df["composite_signal"] = sum(df[k] * w for k, w in weights.items())
    df["signal_strength"] = df["composite_signal"].abs()

    # Signal category
    def categorize(v):
        if v > 2: return "强烈看多"
        elif v > 0: return "偏多"
        elif v == 0: return "中性"
        elif v > -2: return "偏空"
        else: return "强烈看空"

    df["signal_category"] = df["composite_signal"].apply(categorize)

    return df


# ─── Output Helpers ───────────────────────────────────

def _recent_signals(df: pd.DataFrame, n: int = 5) -> list:
    """Extract most recent N days of signals."""
    cols = ["date", "close", "ma5", "ma20", "macd", "rsi", "k", "d", "j",
            "bb_upper", "bb_lower", "atr_pct", "composite_signal", "signal_category"]
    available = [c for c in cols if c in df.columns]
    recent = df[available].tail(n).copy()
    recent["date"] = recent["date"].astype(str)
    return recent.to_dict(orient="records")


# ─── CLI ──────────────────────────────────────────────
FACTORS = {
    "momentum": factor_momentum,
    "reversal": factor_reversal,
    "volatility": factor_volatility,
    "turnover": factor_turnover,
    "rsi": factor_rsi_signal,
    "bb": factor_bb_position,
    "volume_price": factor_volume_price,
}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({
            "usage": {
                "indicators <code> <start> <end>": "Full indicator suite for a stock",
                "factor <name> <code> <start> <end>": "Calculate specific factor",
                "signal <code> <start> <end>": "Generate trading signals",
                "list_factors": "List available factors",
            }
        }, ensure_ascii=False))
        sys.exit(0)

    cmd = sys.argv[1].lower()
    args = sys.argv[2:]

    if cmd == "list_factors":
        print(json.dumps({"factors": list(FACTORS.keys())}, ensure_ascii=False))
    elif cmd == "indicators" and len(args) >= 3:
        df = fetch_stock_data(args[0], args[1], args[2])
        if df.empty:
            print(json.dumps({"status": "error", "message": "No data"}, ensure_ascii=False))
        else:
            df = generate_signals(df)
            result = {
                "status": "ok", "symbol": args[0],
                "count": len(df),
                "latest_signals": _recent_signals(df, 10),
                "summary": {
                    "latest_close": float(df["close"].iloc[-1]),
                    "latest_signal": df["signal_category"].iloc[-1],
                    "signal_strength": float(df["signal_strength"].iloc[-1]),
                    "rsi": float(df["rsi"].iloc[-1]) if "rsi" in df.columns else None,
                    "macd": float(df["macd"].iloc[-1]) if "macd" in df.columns else None,
                    "atr_pct": float(df["atr_pct"].iloc[-1]) if "atr_pct" in df.columns else None,
                },
            }
            print(json.dumps(result, ensure_ascii=False, default=str))
    elif cmd == "factor" and len(args) >= 4:
        factor_name = args[0]
        df = fetch_stock_data(args[1], args[2], args[3])
        if df.empty:
            print(json.dumps({"status": "error", "message": "No data"}, ensure_ascii=False))
        elif factor_name in FACTORS:
            factor_values = FACTORS[factor_name](df)
            result = {
                "status": "ok", "factor": factor_name, "symbol": args[1],
                "latest": float(factor_values.iloc[-1]) if not pd.isna(factor_values.iloc[-1]) else None,
                "mean": float(factor_values.mean()),
                "std": float(factor_values.std()),
            }
            print(json.dumps(result, ensure_ascii=False, default=str))
        else:
            print(json.dumps({"error": f"Unknown factor: {factor_name}. Available: {list(FACTORS.keys())}"}, ensure_ascii=False))
    elif cmd == "signal" and len(args) >= 3:
        df = fetch_stock_data(args[0], args[1], args[2])
        if df.empty:
            print(json.dumps({"status": "error", "message": "No data"}, ensure_ascii=False))
        else:
            df = generate_signals(df)
            print(json.dumps({
                "status": "ok", "symbol": args[0],
                "latest_signals": _recent_signals(df, 10),
                "summary": {
                    "latest_close": float(df["close"].iloc[-1]),
                    "latest_signal": df["signal_category"].iloc[-1],
                    "signal_strength": float(df["signal_strength"].iloc[-1]),
                    "rsi": float(df["rsi"].iloc[-1]) if "rsi" in df.columns else None,
                },
            }, ensure_ascii=False, default=str))
    else:
        print(json.dumps({"error": "Invalid command or insufficient arguments"}, ensure_ascii=False))
