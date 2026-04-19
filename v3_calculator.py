"""
calculator.py v3.0 — 純計算邏輯模組（v1.0 / v2.0 完全向下相容）

v3.0 新增（均為純函式，零 I/O 依賴）：
  - calc_technical_indicators() : MA5 / MA20 / MA60 + 布林通道
  - calc_suggest_orders()       : 基於技術指標推算掛單建議價
  - score_sentiment()           : 關鍵字情緒評分（無外部 NLP 套件）
  - calc_sentiment_summary()    : 彙總多則新聞的整體風向
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

# ── 保留 v1.0 / v2.0 所有 import（向下相容）──────────────────────────────
# v3 的 main.py 統一從此模組 import，使用者不需另行 import v2_calculator
from calculator import (  # noqa: F401  (re-export)
    CalcInput, BreakevenInput, CalcResult, BreakevenResult,
    LotInfo, WeightedAvgResult, ScenarioRow, ScenarioResult, PricePositionResult,
    calc_profit, calc_breakeven, calc_weighted_avg, calc_scenario, calc_price_position,
    _round2, _round4,
)


# ===========================================================================
# v3.0 資料模型
# ===========================================================================

@dataclass
class TechnicalIndicators:
    """MA + 布林通道計算結果。"""
    ticker: str
    current_price: float

    ma5: float | None           # 5 日均線（資料不足時為 None）
    ma20: float | None          # 20 日均線
    ma60: float | None          # 60 日均線

    bb_upper: float | None      # 布林上軌（MA20 + 2σ）
    bb_middle: float | None     # 布林中軌（MA20）
    bb_lower: float | None      # 布林下軌（MA20 - 2σ）

    support: float              # 近 10 日最低收盤價
    resistance: float           # 近 10 日最高收盤價

    metadata: dict = field(default_factory=dict)


@dataclass
class OrderLevel:
    """單一掛單建議。"""
    label: str                  # 例如「積極買入」
    price_usd: float
    pct_from_current: float     # 相對當前價格的百分比（負 = 低於現價）
    reason: str                 # 說明依據


@dataclass
class SuggestResult:
    """掛單建議結果。"""
    ticker: str
    current_price: float
    indicators: TechnicalIndicators
    buy_orders: list[OrderLevel]
    sell_orders: list[OrderLevel]
    metadata: dict = field(default_factory=dict)


@dataclass
class SentimentScore:
    """單則新聞的情緒評分。"""
    title: str
    publisher: str
    published_at: str
    score: int                  # -2 (強空) / -1 (偏空) / 0 (中性) / +1 (偏多) / +2 (強多)
    label: str                  # 顯示用標籤
    matched_keywords: list[str]


@dataclass
class SentimentSummary:
    """整體風向摘要。"""
    ticker: str
    total: int
    bullish: int                # score > 0
    bearish: int                # score < 0
    neutral: int                # score == 0
    avg_score: float
    verdict: str                # 整體風向文字（強多 / 偏多 / 中性 / 偏空 / 強空）
    items: list[SentimentScore]
    metadata: dict = field(default_factory=dict)


# ===========================================================================
# v3.0 計算函式
# ===========================================================================

def calc_technical_indicators(
    ticker: str,
    current_price: float,
    closes: list[float],        # 歷史收盤價，依日期升冪（最新在最後）
) -> TechnicalIndicators:
    """
    計算 MA5 / MA20 / MA60 + 布林通道 + 近 10 日支撐/壓力。

    Args:
        ticker:        股票代號
        current_price: 當前即時價格
        closes:        歷史收盤價列表（至少需要 5 筆；60 筆以上才能計算 MA60）

    Returns:
        TechnicalIndicators

    設計說明：
      - MA_N = 最近 N 筆收盤價的簡單平均
      - 布林通道以 MA20 ± 2 × 標準差計算
      - 支撐/壓力取近 10 根收盤的最低/最高值（而非影線），
        避免單日異常波動造成失真
    """
    n = len(closes)

    def _sma(period: int) -> float | None:
        if n < period:
            return None
        window = closes[-period:]
        return _round4(sum(window) / period)

    def _std(period: int) -> float | None:
        if n < period:
            return None
        window = closes[-period:]
        mean = sum(window) / period
        variance = sum((x - mean) ** 2 for x in window) / period
        return math.sqrt(variance)

    ma5  = _sma(5)
    ma20 = _sma(20)
    ma60 = _sma(60)

    std20 = _std(20)
    bb_middle = ma20
    bb_upper  = _round4(ma20 + 2 * std20) if (ma20 and std20) else None
    bb_lower  = _round4(ma20 - 2 * std20) if (ma20 and std20) else None

    recent10 = closes[-10:] if n >= 10 else closes
    support    = _round4(min(recent10))
    resistance = _round4(max(recent10))

    return TechnicalIndicators(
        ticker=ticker,
        current_price=current_price,
        ma5=ma5, ma20=ma20, ma60=ma60,
        bb_upper=bb_upper, bb_middle=bb_middle, bb_lower=bb_lower,
        support=support, resistance=resistance,
    )


def calc_suggest_orders(ind: TechnicalIndicators) -> SuggestResult:
    """
    基於技術指標推算今日掛單建議價格。

    買入三檔邏輯（由積極到保守）：
      - 積極：MA5 × 0.990（趨勢順風，回測 5 日均線）
      - 穩健：MA20 × 0.995（回測月線，較穩固支撐）
      - 保守：BB 下軌 × 1.005（超賣反彈，安全邊際最大）

    賣出兩檔邏輯（由保守到積極）：
      - 穩健：BB 上軌 × 0.995（布林通道上緣，強壓力區）
      - 積極：近 10 日最高價 × 1.010（突破壓力區後獲利了結）

    若某指標不足（資料少於 N 根），該建議項目略過。

    Args:
        ind: TechnicalIndicators（由 calc_technical_indicators 計算）

    Returns:
        SuggestResult
    """
    price = ind.current_price

    def _pct(target: float) -> float:
        return _round2((target - price) / price * 100)

    buy_orders: list[OrderLevel] = []
    sell_orders: list[OrderLevel] = []

    # ── 買入建議 ──────────────────────────────────────────────────────────
    if ind.ma5 is not None:
        target = _round4(ind.ma5 * 0.990)
        buy_orders.append(OrderLevel(
            label="積極買入",
            price_usd=target,
            pct_from_current=_pct(target),
            reason=f"MA5 ({ind.ma5:.2f}) × 0.99，短線回測均線",
        ))

    if ind.ma20 is not None:
        target = _round4(ind.ma20 * 0.995)
        buy_orders.append(OrderLevel(
            label="穩健買入",
            price_usd=target,
            pct_from_current=_pct(target),
            reason=f"MA20 ({ind.ma20:.2f}) × 0.995，月線支撐",
        ))

    if ind.bb_lower is not None:
        target = _round4(ind.bb_lower * 1.005)
        buy_orders.append(OrderLevel(
            label="保守買入",
            price_usd=target,
            pct_from_current=_pct(target),
            reason=f"布林下軌 ({ind.bb_lower:.2f}) × 1.005，超賣反彈區",
        ))

    # ── 賣出建議 ──────────────────────────────────────────────────────────
    if ind.bb_upper is not None:
        target = _round4(ind.bb_upper * 0.995)
        sell_orders.append(OrderLevel(
            label="穩健賣出",
            price_usd=target,
            pct_from_current=_pct(target),
            reason=f"布林上軌 ({ind.bb_upper:.2f}) × 0.995，通道頂部壓力",
        ))

    if ind.resistance:
        target = _round4(ind.resistance * 1.010)
        sell_orders.append(OrderLevel(
            label="積極賣出",
            price_usd=target,
            pct_from_current=_pct(target),
            reason=f"近 10 日高點 ({ind.resistance:.2f}) × 1.01，突破後了結",
        ))

    return SuggestResult(
        ticker=ind.ticker,
        current_price=price,
        indicators=ind,
        buy_orders=buy_orders,
        sell_orders=sell_orders,
    )


# ---------------------------------------------------------------------------
# 情緒分析（無外部 NLP 依賴）
# ---------------------------------------------------------------------------

# 關鍵字字典：正面 → 正分，負面 → 負分
# 設計考量：使用金融領域的慣用詞彙而非通用英文情緒詞
_BULLISH_KEYWORDS: dict[str, int] = {
    # 強正面（+2）
    "record": 2, "beat": 2, "surge": 2, "soar": 2, "rally": 2,
    "breakthrough": 2, "profit": 2, "growth": 2, "upgrade": 2,
    "outperform": 2, "strong": 2, "exceeds": 2, "jumps": 2,
    # 偏正面（+1）
    "rise": 1, "gain": 1, "higher": 1, "positive": 1, "optimistic": 1,
    "buy": 1, "bullish": 1, "above": 1, "increases": 1, "upbeat": 1,
    "expand": 1, "recover": 1, "rebound": 1, "boost": 1,
}

_BEARISH_KEYWORDS: dict[str, int] = {
    # 強負面（-2）
    "crash": 2, "plunge": 2, "collapse": 2, "loss": 2, "miss": 2,
    "downgrade": 2, "layoff": 2, "lawsuit": 2, "recall": 2, "fraud": 2,
    "slump": 2, "tumble": 2, "warning": 2, "cut": 2,
    # 偏負面（-1）
    "fall": 1, "drop": 1, "decline": 1, "lower": 1, "concern": 1,
    "sell": 1, "bearish": 1, "below": 1, "weak": 1, "disappoints": 1,
    "risk": 1, "uncertainty": 1, "volatile": 1, "pressure": 1,
}

_SCORE_LABELS: dict[tuple[int, int], str] = {
    (2, 99):  "強多",
    (1, 1):   "偏多",
    (0, 0):   "中性",
    (-1, -1): "偏空",
    (-99, -2):"強空",
}


def score_sentiment(title: str, publisher: str = "", published_at: str = "") -> SentimentScore:
    """
    對單則新聞標題進行情緒評分（純函式，零 I/O）。

    評分邏輯：
      - 將標題轉為小寫後逐字比對關鍵字字典
      - 正面關鍵字 +weight，負面關鍵字 -weight
      - 最終分數 clamp 至 [-2, +2]

    Args:
        title:        新聞標題
        publisher:    發布來源
        published_at: 發布時間

    Returns:
        SentimentScore
    """
    words = title.lower().replace(",", " ").replace(".", " ").split()
    raw_score = 0
    matched: list[str] = []

    def _match_kw(word: str, kw_dict: dict) -> tuple[str, int] | None:
        """精確比對優先，其次前綴比對（關鍵字至少 4 字元避免誤觸）。"""
        if word in kw_dict:
            return word, kw_dict[word]
        for kw, weight in kw_dict.items():
            if len(kw) >= 4 and word.startswith(kw):
                return kw, weight
        return None

    for word in words:
        bull = _match_kw(word, _BULLISH_KEYWORDS)
        bear = _match_kw(word, _BEARISH_KEYWORDS)
        if bull and bear:
            # 衝突時取絕對值較大者，相等時略過（中性）
            if bull[1] > bear[1]:
                raw_score += bull[1]; matched.append(f"+{bull[0]}")
            elif bear[1] > bull[1]:
                raw_score -= bear[1]; matched.append(f"-{bear[0]}")
        elif bull:
            raw_score += bull[1]; matched.append(f"+{bull[0]}")
        elif bear:
            raw_score -= bear[1]; matched.append(f"-{bear[0]}")

    score = max(-2, min(2, raw_score))

    label = "中性"
    for (lo, hi), lbl in _SCORE_LABELS.items():
        if lo <= score <= hi:
            label = lbl
            break

    return SentimentScore(
        title=title,
        publisher=publisher,
        published_at=published_at,
        score=score,
        label=label,
        matched_keywords=matched,
    )


def calc_sentiment_summary(ticker: str, scores: list[SentimentScore]) -> SentimentSummary:
    """
    彙總多則新聞的整體風向。

    Args:
        ticker: 股票代號
        scores: 各則新聞的 SentimentScore 列表

    Returns:
        SentimentSummary
    """
    if not scores:
        return SentimentSummary(
            ticker=ticker, total=0, bullish=0, bearish=0, neutral=0,
            avg_score=0.0, verdict="無資料", items=[],
        )

    bullish = sum(1 for s in scores if s.score > 0)
    bearish = sum(1 for s in scores if s.score < 0)
    neutral = sum(1 for s in scores if s.score == 0)
    avg = _round2(sum(s.score for s in scores) / len(scores))

    if avg >= 1.5:
        verdict = "強多"
    elif avg >= 0.5:
        verdict = "偏多"
    elif avg > -0.5:
        verdict = "中性"
    elif avg > -1.5:
        verdict = "偏空"
    else:
        verdict = "強空"

    return SentimentSummary(
        ticker=ticker,
        total=len(scores),
        bullish=bullish,
        bearish=bearish,
        neutral=neutral,
        avg_score=avg,
        verdict=verdict,
        items=scores,
    )
