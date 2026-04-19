"""
news_api.py — v3.0 新增：歷史行情與新聞資料擷取模組

職責：
  - fetch_history()  : 取得近期 OHLCV 歷史資料（用於技術指標計算）
  - fetch_news()     : 取得最新新聞列表

設計原則（延續 v1.0 ~ v2.0）：
  - 所有 I/O 集中在此模組，calculator.py 保持純函式
  - 失敗時拋出 ApiError，main.py 統一處理退出碼
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field

import yfinance as yf

from api import ApiError, _raise_network_error, _now_iso


# ---------------------------------------------------------------------------
# 資料模型
# ---------------------------------------------------------------------------

@dataclass
class OHLCVBar:
    """單日 OHLCV 資料。"""
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass
class HistoryData:
    """歷史行情資料集。"""
    ticker: str
    bars: list[OHLCVBar]          # 依日期升冪排列
    fetched_at: str
    metadata: dict = field(default_factory=dict)


@dataclass
class NewsItem:
    """單則新聞。"""
    title: str
    publisher: str
    published_at: str             # ISO 8601
    link: str
    metadata: dict = field(default_factory=dict)


@dataclass
class NewsFeed:
    """新聞列表。"""
    ticker: str
    items: list[NewsItem]
    fetched_at: str
    metadata: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# 公開函式
# ---------------------------------------------------------------------------

def fetch_history(ticker: str, period: str = "3mo") -> HistoryData:
    """
    取得美股歷史 OHLCV 資料。

    Args:
        ticker: 美股代號（大寫）
        period: yfinance 期間字串，例如 "3mo"、"6mo"、"1y"

    Returns:
        HistoryData，bars 依日期升冪排列

    Raises:
        ApiError: 代號無效、網路失敗
    """
    try:
        t = yf.Ticker(ticker)
        df = t.history(period=period)
    except Exception as e:
        _raise_network_error(e)

    if df is None or df.empty:
        raise ApiError(
            f'Ticker "{ticker}" not found or no historical data available.',
            exit_code=1,
        )

    bars: list[OHLCVBar] = []
    for idx, row in df.iterrows():
        date_str = idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10]
        bars.append(OHLCVBar(
            date=date_str,
            open=round(float(row["Open"]), 4),
            high=round(float(row["High"]), 4),
            low=round(float(row["Low"]), 4),
            close=round(float(row["Close"]), 4),
            volume=int(row.get("Volume", 0)),
        ))

    return HistoryData(
        ticker=ticker,
        bars=bars,
        fetched_at=_now_iso(),
    )


def fetch_news(ticker: str, limit: int = 8) -> NewsFeed:
    """
    取得最新新聞列表。

    Args:
        ticker: 美股代號（大寫）
        limit:  最多回傳筆數

    Returns:
        NewsFeed

    Raises:
        ApiError: 網路失敗
    """
    try:
        t = yf.Ticker(ticker)
        raw_news = t.news or []
    except Exception as e:
        _raise_network_error(e)

    items: list[NewsItem] = []
    for article in raw_news[:limit]:
        ts = article.get("providerPublishTime", 0)
        published_at = (
            datetime.datetime.utcfromtimestamp(ts).strftime("%Y-%m-%dT%H:%M:%SZ")
            if ts else _now_iso()
        )
        items.append(NewsItem(
            title=article.get("title", "(no title)"),
            publisher=article.get("publisher", "Unknown"),
            published_at=published_at,
            link=article.get("link", ""),
        ))

    return NewsFeed(
        ticker=ticker,
        items=items,
        fetched_at=_now_iso(),
    )
