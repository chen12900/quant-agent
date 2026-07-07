"""
A-Share Market Data Fetcher
============================
Fetches real-time and historical market data from AKShare.
Covers: indices, stock quotes, market breadth, industry rotation, stock lists.

Usage:
    python market_data.py index          # Get major indices snapshot
    python market_data.py quote 000001   # Get stock daily quote
    python market_data.py breadth        # Get market breadth (涨跌家数)
    python market_data.py industry       # Get industry performance ranking
    python market_data.py components 000300.SH  # Get index components
    python market_data.py daily 000001 2024-01-01 2024-12-31  # Historical daily data
"""

import sys
import json
import time
import warnings
from datetime import datetime, timedelta
from typing import Optional

warnings.filterwarnings("ignore")

# ─── Retry helper ─────────────────────────────────────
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
    import numpy as np
except ImportError as e:
    print(json.dumps({"error": f"Missing dependency: {e}. Run: pip install akshare pandas numpy"}))
    sys.exit(1)


# ─── Config ───────────────────────────────────────────
INDEX_MAP = {
    "sh": "000001",     # 上证指数
    "sz": "399001",     # 深证成指
    "cyb": "399006",    # 创业板指
    "kc50": "000688",   # 科创50
    "hs300": "000300",  # 沪深300
    "zz500": "000905",  # 中证500
    "zz1000": "000852", # 中证1000
}

INDEX_NAMES = {
    "000001": "上证指数", "399001": "深证成指", "399006": "创业板指",
    "000688": "科创50", "000300": "沪深300", "000905": "中证500",
    "000852": "中证1000",
}


def _to_json(df: pd.DataFrame, orient: str = "records") -> str:
    """Convert DataFrame to JSON string."""
    if df is None or df.empty:
        return json.dumps({"error": "No data returned"}, ensure_ascii=False)
    return df.to_json(orient=orient, force_ascii=False, date_format="iso")


def get_index_snapshot() -> str:
    """Get real-time snapshot of major A-share indices."""
    try:
        df = _retry(lambda: ak.stock_zh_index_spot_em())
        # Filter to major indices
        codes = list(INDEX_MAP.values())
        df = df[df["代码"].isin(codes)].copy()
        df["名称"] = df["代码"].map(INDEX_NAMES)
        cols = ["名称", "代码", "最新价", "涨跌额", "涨跌幅", "成交量", "成交额", "今开", "最高", "最低", "昨收"]
        result = df[cols].to_dict(orient="records")
        return json.dumps({"status": "ok", "data": result, "time": datetime.now().isoformat()}, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


def get_stock_quote(symbol: str) -> str:
    """Get real-time quote for a single stock."""
    try:
        # Determine market suffix
        code = symbol.zfill(6)
        if code.startswith(("0", "3", "6")):
            market = "SZ" if code.startswith(("0", "3")) else "SH"
        else:
            market = "SH"

        df = _retry(lambda: ak.stock_zh_a_spot_em())
        stock = df[df["代码"] == code]
        if stock.empty:
            return json.dumps({"status": "error", "message": f"Stock {symbol} not found"}, ensure_ascii=False)

        row = stock.iloc[0]
        result = {
            "代码": row["代码"],
            "名称": row["名称"],
            "最新价": row["最新价"],
            "涨跌额": row["涨跌额"],
            "涨跌幅": row["涨跌幅"],
            "成交量": row["成交量"],
            "成交额": row["成交额"],
            "振幅": row["振幅"],
            "换手率": row["换手率"],
            "量比": row["量比"],
            "市盈率": row["市盈率-动态"],
            "市净率": row["市净率"],
            "总市值": row["总市值"],
            "流通市值": row["流通市值"],
            "今开": row["今开"],
            "最高": row["最高"],
            "最低": row["最低"],
            "昨收": row["昨收"],
            "60日涨跌幅": row.get("60日涨跌幅", None),
            "年初至今涨跌幅": row.get("年初至今涨跌幅", None),
        }
        return json.dumps({"status": "ok", "data": result, "time": datetime.now().isoformat()}, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


def get_market_breadth() -> str:
    """Get market breadth: advancing/declining stocks, limit-up/limit-down counts."""
    try:
        df = _retry(lambda: ak.stock_zh_a_spot_em())
        total = len(df)

        up = len(df[df["涨跌幅"] > 0])
        down = len(df[df["涨跌幅"] < 0])
        flat = len(df[df["涨跌幅"] == 0])

        limit_up = len(df[df["涨跌幅"] >= 9.9])
        limit_down = len(df[df["涨跌幅"] <= -9.9])

        # By exchange
        sh_up = len(df[(df["代码"].str.startswith("6")) & (df["涨跌幅"] > 0)])
        sh_down = len(df[(df["代码"].str.startswith("6")) & (df["涨跌幅"] < 0)])
        sz_up = len(df[(df["代码"].str.startswith(("0", "3"))) & (df["涨跌幅"] > 0)])
        sz_down = len(df[(df["代码"].str.startswith(("0", "3"))) & (df["涨跌幅"] < 0)])

        result = {
            "total_stocks": total,
            "up": up, "down": down, "flat": flat,
            "up_ratio": round(up / total * 100, 1),
            "down_ratio": round(down / total * 100, 1),
            "limit_up": limit_up, "limit_down": limit_down,
            "advance_decline_ratio": round(up / max(down, 1), 2),
            "sh_up": sh_up, "sh_down": sh_down,
            "sz_up": sz_up, "sz_down": sz_down,
            "avg_change": round(df["涨跌幅"].mean(), 2),
            "median_change": round(df["涨跌幅"].median(), 2),
            "time": datetime.now().isoformat(),
        }
        return json.dumps({"status": "ok", "data": result}, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


def get_industry_performance() -> str:
    """Get Shenwan (申万) industry sector performance ranking."""
    try:
        df = _retry(lambda: ak.stock_board_industry_name_em())
        df = df.sort_values("涨跌幅", ascending=False)
        result = []
        for _, row in df.iterrows():
            result.append({
                "行业": row["板块名称"],
                "涨跌幅": row["涨跌幅"],
                "领涨股": row.get("领涨股票-名称", ""),
                "领涨股涨幅": row.get("领涨股票-涨跌幅", 0),
                "上涨家数": row.get("上涨家数", 0),
                "下跌家数": row.get("下跌家数", 0),
            })
        return json.dumps({
            "status": "ok",
            "data": result,
            "top3": result[:3],
            "bottom3": result[-3:],
            "time": datetime.now().isoformat(),
        }, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


def get_index_components(index_code: str) -> str:
    """Get constituent stocks of a major index (e.g., 000300.SH for CSI 300)."""
    try:
        symbol = index_code.replace(".SH", "").replace(".SZ", "")
        df = ak.index_stock_cons_csindex(symbol=symbol)
        result = df[["成分券代码", "成分券名称", "交易所", "市场"]].to_dict(orient="records")
        return json.dumps({
            "status": "ok",
            "index": INDEX_NAMES.get(symbol, symbol),
            "count": len(result),
            "components": result,
        }, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


def get_stock_daily(symbol: str, start_date: str, end_date: str, adjust: str = "qfq") -> str:
    """Get historical daily OHLCV data for a stock.

    Args:
        symbol: Stock code (6 digits)
        start_date: 'YYYYMMDD' or 'YYYY-MM-DD'
        end_date: 'YYYYMMDD' or 'YYYY-MM-DD'
        adjust: 'qfq' (前复权), 'hfq' (后复权), '' (不复权)
    """
    try:
        start = start_date.replace("-", "")
        end = end_date.replace("-", "")
        df = _retry(lambda: ak.stock_zh_a_hist(symbol=symbol, period="daily",
                                 start_date=start, end_date=end, adjust=adjust))
        if df.empty:
            return json.dumps({"status": "error", "message": "No data for this period"}, ensure_ascii=False)

        # Rename columns for clarity
        col_map = {"日期": "date", "开盘": "open", "收盘": "close", "最高": "high",
                    "最低": "low", "成交量": "volume", "成交额": "amount",
                    "振幅": "amplitude", "涨跌幅": "pct_change", "涨跌额": "change",
                    "换手率": "turnover"}
        df = df.rename(columns=col_map)
        df["date"] = df["date"].astype(str)

        # Calculate additional metrics
        df["ma5"] = df["close"].rolling(5).mean()
        df["ma10"] = df["close"].rolling(10).mean()
        df["ma20"] = df["close"].rolling(20).mean()
        df["ma60"] = df["close"].rolling(60).mean()

        result = df.to_dict(orient="records")
        return json.dumps({
            "status": "ok",
            "symbol": symbol,
            "count": len(result),
            "start": start_date,
            "end": end_date,
            "data": result,
        }, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


def get_index_daily(index_code: str, start_date: str, end_date: str) -> str:
    """Get historical daily data for a major index."""
    try:
        start = start_date.replace("-", "")
        end = end_date.replace("-", "")
        symbol = INDEX_MAP.get(index_code, index_code)
        df = _retry(lambda: ak.stock_zh_index_daily_em(symbol=symbol, start_date=start, end_date=end))
        if df.empty:
            return json.dumps({"status": "error", "message": "No data for this period"}, ensure_ascii=False)

        col_map = {"date": "date", "open": "open", "close": "close", "high": "high",
                    "low": "low", "volume": "volume", "amount": "amount"}
        df = df.rename(columns=col_map)
        df["date"] = df["date"].astype(str)

        result = df.to_dict(orient="records")
        return json.dumps({
            "status": "ok",
            "index": INDEX_NAMES.get(symbol, index_code),
            "count": len(result),
            "data": result,
        }, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


def get_top_stocks(sort_by: str = "成交额", n: int = 20) -> str:
    """Get top N stocks ranked by volume/change/etc."""
    try:
        df = _retry(lambda: ak.stock_zh_a_spot_em())
        sort_cols = {
            "成交额": "成交额", "涨幅": "涨跌幅", "换手率": "换手率",
            "成交量": "成交量", "量比": "量比",
        }
        col = sort_cols.get(sort_by, "成交额")
        top = df.nlargest(n, col)
        result = []
        for _, row in top.iterrows():
            result.append({
                "代码": row["代码"], "名称": row["名称"],
                "最新价": row["最新价"], "涨跌幅": row["涨跌幅"],
                "成交额": row["成交额"], "换手率": row["换手率"],
                "总市值": row["总市值"],
            })
        return json.dumps({"status": "ok", "sort_by": sort_by, "data": result}, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False)


# ─── CLI ──────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({
            "usage": {
                "index": "Get major indices snapshot",
                "quote <code>": "Get stock real-time quote",
                "breadth": "Get market breadth statistics",
                "industry": "Get industry performance ranking",
                "components <index>": "Get index constituent stocks",
                "daily <code> <start> <end>": "Get stock historical daily data",
                "index_daily <code> <start> <end>": "Get index historical daily data",
                "top [sort_by] [n]": "Get top stocks by volume/change",
            }
        }, ensure_ascii=False))
        sys.exit(0)

    cmd = sys.argv[1].lower()
    args = sys.argv[2:]

    commands = {
        "index": lambda: get_index_snapshot(),
        "quote": lambda: get_stock_quote(args[0]) if args else '{"error":"symbol required"}',
        "breadth": lambda: get_market_breadth(),
        "industry": lambda: get_industry_performance(),
        "components": lambda: get_index_components(args[0]) if args else '{"error":"index required"}',
        "daily": lambda: get_stock_daily(args[0], args[1], args[2]) if len(args) >= 3 else '{"error":"symbol, start, end required"}',
        "index_daily": lambda: get_index_daily(args[0], args[1], args[2]) if len(args) >= 3 else '{"error":"symbol, start, end required"}',
        "top": lambda: get_top_stocks(args[0] if args else "成交额", int(args[1]) if len(args) > 1 else 20),
    }

    func = commands.get(cmd)
    if func:
        print(func())
    else:
        print(json.dumps({"error": f"Unknown command: {cmd}"}, ensure_ascii=False))
