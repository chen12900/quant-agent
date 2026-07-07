"""
A-Share Portfolio & Backtesting Engine
======================================
Provides backtesting, performance metrics, and position sizing.

Usage:
    python portfolio.py backtest <code> <start> <end> [--ma_fast 5] [--ma_slow 20]
    python portfolio.py metrics <code> <start> <end>
    python portfolio.py position <code> <start> <end> --capital 1000000 --risk 0.02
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


# ─── Performance Metrics ──────────────────────────────

def calc_metrics(returns: pd.Series, benchmark_returns: pd.Series = None,
                 risk_free_rate: float = 0.025) -> dict:
    """Calculate comprehensive performance metrics."""
    n_days = len(returns)
    n_years = n_days / 252

    # Basic stats
    total_return = (1 + returns).prod() - 1
    annual_return = (1 + total_return) ** (1 / max(n_years, 0.1)) - 1
    annual_vol = returns.std() * np.sqrt(252)
    downside_std = returns[returns < 0].std() * np.sqrt(252)

    # Sharpe & Sortino
    sharpe = (annual_return - risk_free_rate) / max(annual_vol, 0.0001)
    sortino = (annual_return - risk_free_rate) / max(downside_std, 0.0001)

    # Drawdown
    cumulative = (1 + returns).cumprod()
    running_max = cumulative.expanding().max()
    drawdown = (cumulative - running_max) / running_max
    max_dd = drawdown.min()
    max_dd_end = drawdown.idxmin()
    try:
        max_dd_start = (cumulative[:max_dd_end][cumulative[:max_dd_end] == running_max[:max_dd_end]]).index[-1]
        max_dd_days = (max_dd_end - max_dd_start).days
    except:
        max_dd_days = 0

    # Calmar ratio
    calmar = annual_return / max(abs(max_dd), 0.0001)

    # Win/loss stats
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    win_rate = len(wins) / max(len(returns), 1)
    avg_win = wins.mean() if len(wins) > 0 else 0
    avg_loss = losses.mean() if len(losses) > 0 else 0
    profit_factor = abs(wins.sum() / max(abs(losses.sum()), 0.0001))
    expectancy = win_rate * avg_win + (1 - win_rate) * avg_loss

    # VaR & CVaR
    var_95 = returns.quantile(0.05)
    cvar_95 = returns[returns <= var_95].mean()

    # Beta & Alpha (if benchmark provided)
    alpha, beta, info_ratio = None, None, None
    if benchmark_returns is not None:
        common_idx = returns.index.intersection(benchmark_returns.index)
        if len(common_idx) > 60:
            aligned_ret = returns[common_idx]
            aligned_bench = benchmark_returns[common_idx]
            cov = np.cov(aligned_ret, aligned_bench)
            beta = cov[0, 1] / max(cov[1, 1], 0.0001)
            alpha = annual_return - (risk_free_rate + beta * (aligned_bench.mean() * 252 - risk_free_rate))
            tracking_error = (aligned_ret - aligned_bench).std() * np.sqrt(252)
            info_ratio = (annual_return - aligned_bench.mean() * 252) / max(tracking_error, 0.0001)

    # Kurtosis & Skewness
    skew = returns.skew()
    kurt = returns.kurtosis()

    return {
        "n_days": n_days,
        "n_years": round(n_years, 2),
        "total_return": round(total_return * 100, 2),
        "annual_return": round(annual_return * 100, 2),
        "annual_volatility": round(annual_vol * 100, 2),
        "sharpe_ratio": round(sharpe, 2),
        "sortino_ratio": round(sortino, 2),
        "max_drawdown": round(max_dd * 100, 2),
        "max_drawdown_days": int(max_dd_days),
        "calmar_ratio": round(calmar, 2),
        "win_rate": round(win_rate * 100, 1),
        "avg_win_pct": round(avg_win * 100, 3),
        "avg_loss_pct": round(avg_loss * 100, 3),
        "profit_factor": round(profit_factor, 2),
        "expectancy_bp": round(expectancy * 10000, 1),
        "var_95": round(var_95 * 100, 2),
        "cvar_95": round(cvar_95 * 100, 2),
        "skewness": round(skew, 2),
        "kurtosis": round(kurt, 2),
        "alpha": round(alpha * 100, 2) if alpha is not None else None,
        "beta": round(beta, 2) if beta is not None else None,
        "info_ratio": round(info_ratio, 2) if info_ratio is not None else None,
    }


def annual_breakdown(returns: pd.Series) -> list:
    """Year-by-year return breakdown."""
    returns.name = "daily_return"
    df = returns.to_frame()
    df["year"] = df.index.year
    yearly = df.groupby("year")["daily_return"].apply(
        lambda x: round(((1 + x).prod() - 1) * 100, 2)
    )
    return [{"year": int(y), "return_pct": float(r)} for y, r in yearly.items()]


def monthly_heatmap(returns: pd.Series) -> list:
    """Monthly return breakdown."""
    returns.name = "daily_return"
    df = returns.to_frame()
    df["year"] = df.index.year
    df["month"] = df.index.month
    monthly = df.groupby(["year", "month"])["daily_return"].apply(
        lambda x: round(((1 + x).prod() - 1) * 100, 2)
    )
    return [{"year": int(y), "month": int(m), "return_pct": float(r)}
            for (y, m), r in monthly.items()]


# ─── Simple Backtest ──────────────────────────────────

def ma_cross_backtest(symbol: str, start_date: str, end_date: str,
                      ma_fast: int = 5, ma_slow: int = 20,
                      capital: float = 1_000_000, commission: float = 0.0003) -> str:
    """Simple MA crossover backtest for A-share (long only, T+1)."""
    df = fetch_stock_data(symbol, start_date, end_date)
    if df.empty:
        return json.dumps({"status": "error", "message": "No data"}, ensure_ascii=False)

    df["ma_fast"] = df["close"].rolling(ma_fast).mean()
    df["ma_slow"] = df["close"].rolling(ma_slow).mean()
    df = df.dropna()

    # Signal: golden cross (1) / dead cross (-1)
    df["signal"] = 0
    df.loc[df["ma_fast"] > df["ma_slow"], "signal"] = 1
    df.loc[df["ma_fast"] <= df["ma_slow"], "signal"] = 0

    # T+1: entry is based on previous day's signal
    df["position"] = df["signal"].shift(1).fillna(0)

    # Returns
    df["daily_return"] = df["close"].pct_change()
    df["strategy_return"] = df["daily_return"] * df["position"]

    # Costs (only on trade days)
    df["trade"] = df["position"].diff().abs()
    df["cost"] = df["trade"] * commission
    df["strategy_return_net"] = df["strategy_return"] - df["cost"]

    # Equity curve
    df["equity"] = capital * (1 + df["strategy_return_net"]).cumprod()
    df["benchmark_equity"] = capital * (1 + df["daily_return"]).cumprod()

    # Metrics
    ret_series = df.set_index("date")["strategy_return_net"]
    bench_series = df.set_index("date")["daily_return"]
    metrics = calc_metrics(ret_series, bench_series)

    # Trade log
    trades = df[df["trade"] == 1].copy()
    trade_log = []
    for _, row in trades.iterrows():
        trade_log.append({
            "date": str(row["date"].date()),
            "action": "买入" if row["position"] == 1 else "卖出",
            "price": round(float(row["close"]), 2),
            "cost": round(float(row["cost"] * capital), 2),
        })

    total_trades = len(trade_log)
    total_cost = sum(t["cost"] for t in trade_log)

    result = {
        "status": "ok",
        "symbol": symbol,
        "strategy": f"MA{ma_fast}/MA{ma_slow} 金叉死叉",
        "start": start_date,
        "end": end_date,
        "params": {"ma_fast": ma_fast, "ma_slow": ma_slow, "capital": capital},
        "metrics": metrics,
        "annual_breakdown": annual_breakdown(ret_series),
        "final_equity": round(float(df["equity"].iloc[-1]), 0),
        "final_benchmark": round(float(df["benchmark_equity"].iloc[-1]), 0),
        "total_trades": total_trades,
        "total_cost": round(total_cost, 0),
        "trade_log": trade_log[-20:],  # Last 20 trades
    }
    return json.dumps(result, ensure_ascii=False, default=str)


def calc_position_size(capital: float, risk_per_trade: float,
                       entry_price: float, stop_loss: float,
                       max_position_pct: float = 0.2) -> dict:
    """Calculate position size based on risk management rules.

    Args:
        capital: Total capital
        risk_per_trade: Max risk per trade (as decimal, e.g., 0.02 = 2%)
        entry_price: Entry price per share
        stop_loss: Stop loss price per share
        max_position_pct: Max position as fraction of total capital
    """
    risk_amount = capital * risk_per_trade
    price_risk = abs(entry_price - stop_loss)
    shares_by_risk = int(risk_amount / max(price_risk, 0.01))
    shares_by_cap = int(capital * max_position_pct / entry_price)
    shares = min(shares_by_risk, shares_by_cap)

    # Round to 100-share lots (A-share)
    shares = (shares // 100) * 100

    position_value = shares * entry_price
    position_pct = position_value / capital * 100

    return {
        "capital": capital,
        "risk_per_trade_pct": risk_per_trade * 100,
        "risk_amount": round(risk_amount, 0),
        "entry_price": entry_price,
        "stop_loss": stop_loss,
        "price_risk_pct": round(price_risk / entry_price * 100, 2),
        "shares": shares,
        "position_value": round(position_value, 0),
        "position_pct": round(position_pct, 1),
        "max_loss": round(shares * price_risk, 0),
        "max_loss_pct": round(shares * price_risk / capital * 100, 2),
        "risk_reward_note": (
            f"买入{shares}股 (1手=100股), 仓位{position_pct:.1f}%, "
            f"最大亏损{shares * price_risk:.0f}元 ({shares * price_risk / capital * 100:.2f}%)"
        ),
    }


# ─── CLI ──────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({
            "usage": {
                "backtest <code> <start> <end> [--ma_fast N] [--ma_slow N]": "MA crossover backtest",
                "metrics <code> <start> <end>": "Performance metrics for buy-and-hold",
                "position <entry> <stop> [--capital N] [--risk N]": "Position size calculator",
            }
        }, ensure_ascii=False))
        sys.exit(0)

    cmd = sys.argv[1].lower()
    args = sys.argv[2:]

    if cmd == "backtest" and len(args) >= 3:
        ma_fast = 5
        ma_slow = 20
        # Parse optional flags
        for i, a in enumerate(args):
            if a == "--ma_fast" and i + 1 < len(args):
                ma_fast = int(args[i + 1])
            elif a == "--ma_slow" and i + 1 < len(args):
                ma_slow = int(args[i + 1])
        print(ma_cross_backtest(args[0], args[1], args[2], ma_fast, ma_slow))

    elif cmd == "metrics" and len(args) >= 3:
        df = fetch_stock_data(args[0], args[1], args[2])
        if df.empty:
            print(json.dumps({"status": "error", "message": "No data"}, ensure_ascii=False))
        else:
            df["daily_return"] = df["close"].pct_change()
            ret_series = df.set_index("date")["daily_return"].dropna()
            metrics = calc_metrics(ret_series)
            print(json.dumps({
                "status": "ok",
                "symbol": args[0],
                "start": args[1], "end": args[2],
                "metrics": metrics,
                "annual_breakdown": annual_breakdown(ret_series),
            }, ensure_ascii=False, default=str))

    elif cmd == "position" and len(args) >= 2:
        entry = float(args[0])
        stop = float(args[1])
        capital = 1_000_000
        risk = 0.02
        for i, a in enumerate(args):
            if a == "--capital" and i + 1 < len(args):
                capital = float(args[i + 1])
            elif a == "--risk" and i + 1 < len(args):
                risk = float(args[i + 1])
        result = calc_position_size(capital, risk, entry, stop)
        print(json.dumps(result, ensure_ascii=False, default=str))

    else:
        print(json.dumps({"error": "Invalid command or insufficient arguments"}, ensure_ascii=False))
