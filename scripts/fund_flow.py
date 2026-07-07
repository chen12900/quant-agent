"""
A-Share Fund Flow Analyzer
==========================
Fetches capital flow data: north-bound (北向资金), margin trading (融资融券),
and market-wide fund flow.

Usage:
    python fund_flow.py north          # North-bound capital today
    python fund_flow.py north 2024-01-01 2024-12-31  # Historical north-bound
    python fund_flow.py margin          # Margin trading summary
    python fund_flow.py stock_flow 000001  # Individual stock fund flow
"""

import sys
import json
import time
import warnings
from datetime import datetime

warnings.filterwarnings("ignore")


def _retry(func, max_retries=3, delay=2):
    """Retry wrapper for API calls with exponential backoff."""
    last_error = None
    for attempt in range(max_retries):
        try:
            return func()
        except Exception as e:
            last_error = e
            if attempt < max_retries - 1:
                time.sleep(delay * (attempt + 1))
    raise last_error

try:
    import akshare as ak
    import pandas as pd
except ImportError as e:
    print(json.dumps({"error": f"Missing dependency: {e}"}))
    sys.exit(1)


def get_north_bound_daily(start_date: str = None, end_date: str = None) -> str:
    """Get north-bound (沪深港通) capital flow data."""
    try:
        if start_date and end_date:
            df = _retry(lambda: ak.stock_hsgt_hist_em(symbol="北向资金"))
            start = start_date.replace("-", "")
            end = end_date.replace("-", "")
            # Filter by date range
            if "日期" in df.columns:
                df = df[(df["日期"] >= start) & (df["日期"] <= end)]
        else:
            df = _retry(lambda: ak.stock_hsgt_hist_em(symbol="北向资金"))
            # Get last 30 days
            df = df.tail(30)

        result = df.to_dict(orient="records")
        return json.dumps({
            "status": "ok",
            "count": len(result),
            "data": result,
            "time": datetime.now().isoformat(),
        }, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


def get_north_bound_today() -> str:
    """Get today's north-bound capital flow snapshot."""
    try:
        df = _retry(lambda: ak.stock_hsgt_hist_em(symbol="北向资金"))
        latest = df.iloc[-1]
        return json.dumps({
            "status": "ok",
            "data": {
                "日期": str(latest.get("日期", "")),
                "当日净流入": latest.get("当日成交净买额", 0),
                "沪股通净流入": latest.get("沪股通净买额", 0),
                "深股通净流入": latest.get("深股通净买额", 0),
                "买入成交额": latest.get("买入成交额", 0),
                "卖出成交额": latest.get("卖出成交额", 0),
            },
            "time": datetime.now().isoformat(),
        }, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


def get_margin_summary() -> str:
    """Get margin trading (融资融券) summary."""
    try:
        df = _retry(lambda: ak.stock_margin_sz_sh_daily())

        # Get last 20 records
        recent = df.tail(20)
        latest = df.iloc[-1]

        summary = {
            "最新日期": str(latest.get("日期", "")),
            "两市融资余额": latest.get("融资余额", 0),
            "两市融券余额": latest.get("融券余额", 0),
            "融资买入额": latest.get("融资买入额", 0),
            "融券卖出额": latest.get("融券卖出额", 0),
        }

        history = recent.to_dict(orient="records")
        return json.dumps({
            "status": "ok",
            "summary": summary,
            "recent_20_days": history,
            "time": datetime.now().isoformat(),
        }, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


def get_stock_fund_flow(symbol: str) -> str:
    """Get individual stock fund flow (主力资金流向)."""
    try:
        df = _retry(lambda: ak.stock_individual_fund_flow(stock=symbol, market="sh" if symbol.startswith("6") else "sz"))
        if df.empty:
            return json.dumps({"status": "error", "message": f"No fund flow data for {symbol}"}, ensure_ascii=False)

        latest = df.iloc[-1]
        result = {
            "日期": str(latest.get("日期", "")),
            "主力净流入": latest.get("主力净流入-净额", 0),
            "主力净流入占比": latest.get("主力净流入-净占比", 0),
            "超大单净流入": latest.get("超大单净流入-净额", 0),
            "大单净流入": latest.get("大单净流入-净额", 0),
            "中单净流入": latest.get("中单净流入-净额", 0),
            "小单净流入": latest.get("小单净流入-净额", 0),
        }

        history = df.tail(30).to_dict(orient="records")
        return json.dumps({
            "status": "ok",
            "symbol": symbol,
            "latest": result,
            "recent_30_days": history,
            "time": datetime.now().isoformat(),
        }, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


def get_market_fund_flow() -> str:
    """Get market-wide fund flow (全市场资金流向)."""
    try:
        df = ak.stock_market_fund_flow()
        result = df.to_dict(orient="records")
        return json.dumps({
            "status": "ok",
            "data": result,
            "time": datetime.now().isoformat(),
        }, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


# ─── CLI ──────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({
            "usage": {
                "north": "North-bound capital today",
                "north <start> <end>": "Historical north-bound capital",
                "margin": "Margin trading summary",
                "stock_flow <code>": "Individual stock fund flow",
                "market_flow": "Market-wide fund flow",
            }
        }, ensure_ascii=False))
        sys.exit(0)

    cmd = sys.argv[1].lower()
    args = sys.argv[2:]

    commands = {
        "north": lambda: get_north_bound_daily(args[0], args[1]) if len(args) >= 2 else get_north_bound_today(),
        "margin": lambda: get_margin_summary(),
        "stock_flow": lambda: get_stock_fund_flow(args[0]) if args else '{"error":"symbol required"}',
        "market_flow": lambda: get_market_fund_flow(),
    }

    func = commands.get(cmd)
    if func:
        print(func())
    else:
        print(json.dumps({"error": f"Unknown command: {cmd}"}, ensure_ascii=False))
