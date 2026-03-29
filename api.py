"""
api.py — 外部 API 呼叫模組

負責：
  - 透過 yfinance 取得美股即時股價
  - 透過 yfinance 外匯行情（如 TWD=X）取得匯率
  - 備援：requests 呼叫 exchangerate-api.com 免費端點

所有函式在失敗時拋出 ApiError，由 main.py 統一捕捉並輸出錯誤訊息。
"""

from __future__ import annotations

import datetime
import requests
import yfinance as yf

from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# 設定
# ---------------------------------------------------------------------------

RATE_SOURCE = "yfinance"          # 切換匯率來源："yfinance" 或 "exchangerate-api"
REQUEST_TIMEOUT = 10              # API 請求超時秒數
SUPPORTED_CURRENCIES = {"USD", "TWD", "JPY", "EUR", "GBP", "CNY", "HKD"}


# ---------------------------------------------------------------------------
# 資料模型
# ---------------------------------------------------------------------------

@dataclass
class StockInfo:
    """股票即時資訊。"""
    ticker: str
    price_usd: float
    change: float
    change_pct: float
    week52_high: float
    week52_low: float
    fetched_at: str
    metadata: dict = field(default_factory=dict)   # 保留欄位，供未來版本擴充


@dataclass
class RateInfo:
    """匯率資訊。"""
    from_currency: str
    to_currency: str
    rate: float
    updated_at: str
    metadata: dict = field(default_factory=dict)   # 保留欄位，供未來版本擴充


# ---------------------------------------------------------------------------
# 自訂例外
# ---------------------------------------------------------------------------

class ApiError(Exception):
    """所有 API 層錯誤的基底例外，帶有建議的 CLI 退出碼。"""

    def __init__(self, message: str, exit_code: int = 1):
        super().__init__(message)
        self.exit_code = exit_code


# ---------------------------------------------------------------------------
# 股票查詢
# ---------------------------------------------------------------------------

def fetch_stock_info(ticker: str) -> StockInfo:
    """
    透過 yfinance 取得美股即時資訊。

    Args:
        ticker: 美股代號（大寫），例如 "AAPL"。

    Returns:
        StockInfo dataclass。

    Raises:
        ApiError: 代號無效、網路失敗或超時。
    """
    try:
        t = yf.Ticker(ticker)
        info = t.info
    except Exception as e:
        _raise_network_error(e)

    # yfinance 在代號無效時通常回傳不含 currentPrice 的空 dict
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    if price is None:
        raise ApiError(
            f'Ticker "{ticker}" not found or market data unavailable.',
            exit_code=1,
        )

    prev_close = info.get("previousClose") or info.get("regularMarketPreviousClose") or price
    change = round(price - prev_close, 4)
    change_pct = round((change / prev_close) * 100, 2) if prev_close else 0.0

    return StockInfo(
        ticker=ticker,
        price_usd=float(price),
        change=change,
        change_pct=change_pct,
        week52_high=float(info.get("fiftyTwoWeekHigh", 0.0)),
        week52_low=float(info.get("fiftyTwoWeekLow", 0.0)),
        fetched_at=_now_iso(),
    )


# ---------------------------------------------------------------------------
# 匯率查詢
# ---------------------------------------------------------------------------

def fetch_rate(from_currency: str, to_currency: str) -> RateInfo:
    """
    取得即時匯率。

    依 RATE_SOURCE 常數決定使用 yfinance 或 exchangerate-api 作為資料來源，
    方便 v2.0 切換時只需修改此常數。

    Args:
        from_currency: 來源幣別（大寫），例如 "USD"。
        to_currency:   目標幣別（大寫），例如 "TWD"。

    Returns:
        RateInfo dataclass。

    Raises:
        ApiError: 幣別不支援、網路失敗或超時。
    """
    _validate_currencies(from_currency, to_currency)

    if from_currency == to_currency:
        return RateInfo(
            from_currency=from_currency,
            to_currency=to_currency,
            rate=1.0,
            updated_at=_now_iso(),
        )

    if RATE_SOURCE == "yfinance":
        return _fetch_rate_yfinance(from_currency, to_currency)
    else:
        return _fetch_rate_exchangerate_api(from_currency, to_currency)


def _fetch_rate_yfinance(from_currency: str, to_currency: str) -> RateInfo:
    """使用 yfinance 外匯行情取得匯率（例如 TWD=X 代表 USD/TWD）。"""
    # yfinance 的外匯格式：目標幣別 + "=X" 代表 1 USD 換多少目標幣別
    # 若 from 非 USD，先取 from/USD 再取 USD/to 做交叉換算
    try:
        if from_currency == "USD":
            symbol = f"{to_currency}=X"
            rate = _yf_fx_rate(symbol)
        elif to_currency == "USD":
            symbol = f"{from_currency}=X"
            rate = round(1.0 / _yf_fx_rate(symbol), 6)
        else:
            # 交叉匯率：from → USD → to
            usd_to_to = _yf_fx_rate(f"{to_currency}=X")
            usd_to_from = _yf_fx_rate(f"{from_currency}=X")
            rate = round(usd_to_to / usd_to_from, 6)
    except ApiError:
        raise
    except Exception as e:
        _raise_network_error(e)

    return RateInfo(
        from_currency=from_currency,
        to_currency=to_currency,
        rate=rate,
        updated_at=_now_iso(),
    )


def _yf_fx_rate(symbol: str) -> float:
    """取得單一 yfinance FX symbol 的即時匯率數值。"""
    ticker = yf.Ticker(symbol)
    info = ticker.info
    rate = info.get("regularMarketPrice") or info.get("bid")
    if rate is None or rate == 0:
        raise ApiError(
            f'Unable to retrieve exchange rate for symbol "{symbol}".',
            exit_code=1,
        )
    return float(rate)


def _fetch_rate_exchangerate_api(from_currency: str, to_currency: str) -> RateInfo:
    """備援：使用 exchangerate-api.com 免費端點取得匯率。"""
    url = f"https://api.exchangerate-api.com/v4/latest/{from_currency}"
    try:
        resp = requests.get(url, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
    except requests.Timeout:
        raise ApiError(
            f"Request timed out after {REQUEST_TIMEOUT} seconds.",
            exit_code=2,
        )
    except requests.ConnectionError:
        raise ApiError(
            "Failed to fetch data. Please check your network connection.",
            exit_code=2,
        )
    except Exception as e:
        _raise_network_error(e)

    rates = data.get("rates", {})
    if to_currency not in rates:
        raise ApiError(
            f'Currency pair "{from_currency}/{to_currency}" is not supported.',
            exit_code=1,
        )

    return RateInfo(
        from_currency=from_currency,
        to_currency=to_currency,
        rate=float(rates[to_currency]),
        updated_at=_now_iso(),
    )


# ---------------------------------------------------------------------------
# 工具函式
# ---------------------------------------------------------------------------

def _validate_currencies(from_currency: str, to_currency: str) -> None:
    """確認幣別在支援清單內，否則拋出 ApiError。"""
    for currency in (from_currency, to_currency):
        if currency not in SUPPORTED_CURRENCIES:
            raise ApiError(
                f'Currency pair "{from_currency}/{to_currency}" is not supported.',
                exit_code=1,
            )


def _raise_network_error(exc: Exception) -> None:
    """將底層網路例外轉換為 ApiError。"""
    msg = str(exc).lower()
    if "timed out" in msg or "timeout" in msg:
        raise ApiError(
            f"Request timed out after {REQUEST_TIMEOUT} seconds.",
            exit_code=2,
        )
    raise ApiError(
        "Failed to fetch data. Please check your network connection.",
        exit_code=2,
    ) from exc


def _now_iso() -> str:
    """回傳目前 UTC 時間的 ISO 8601 字串。"""
    return datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
