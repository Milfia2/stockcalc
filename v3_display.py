"""
display.py v3.0 — 輸出格式化模組（v1.0 / v2.0 完全向下相容）

v3.0 新增：
  - print_technical_indicators() : 技術指標摘要
  - print_suggest_result()        : 掛單建議
  - print_sentiment_summary()     : 新聞風向摘要（含各則標題）
"""

from __future__ import annotations

import datetime

import click

# ── re-export v2 display（向下相容）─────────────────────────────────────
from display import (  # noqa: F401
    print_stock_info, print_rate_info, print_calc_result, print_breakeven_result,
    print_position_record, print_position_list, print_weighted_avg, print_scenario_result,
    _signed_usd, _signed_twd, _signed_pct,
)

from v3_calculator import TechnicalIndicators, SuggestResult, SentimentSummary, SentimentScore


# ---------------------------------------------------------------------------
# 共用常數
# ---------------------------------------------------------------------------

_SEP = "=" * 44
_SUB = "-" * 44

# 情緒對應的 emoji 標記
_SCORE_ICON = {2: "🟢🟢", 1: "🟢", 0: "🟡", -1: "🔴", -2: "🔴🔴"}
_VERDICT_ICON = {"強多": "🟢🟢", "偏多": "🟢", "中性": "🟡", "偏空": "🔴", "強空": "🔴🔴"}


# ---------------------------------------------------------------------------
# 技術指標輸出
# ---------------------------------------------------------------------------

def print_technical_indicators(ind: TechnicalIndicators) -> None:
    """輸出技術指標摘要（在 print_suggest_result 內呼叫）。"""
    price = ind.current_price

    def _trend(ma: float | None) -> str:
        if ma is None:
            return "(資料不足)"
        diff_pct = (price - ma) / ma * 100
        arrow = "↑" if price >= ma else "↓"
        return f"${ma:,.2f}  {arrow} 現價{'高於' if price >= ma else '低於'}均線 {abs(diff_pct):.1f}%"

    click.echo("--- 技術指標 ---")
    click.echo(f"{'MA5':<12}: {_trend(ind.ma5)}")
    click.echo(f"{'MA20':<12}: {_trend(ind.ma20)}")
    click.echo(f"{'MA60':<12}: {_trend(ind.ma60)}")

    if ind.bb_upper:
        click.echo(f"{'布林上軌':<12}: ${ind.bb_upper:,.2f}")
        click.echo(f"{'布林中軌':<12}: ${ind.bb_middle:,.2f}")
        click.echo(f"{'布林下軌':<12}: ${ind.bb_lower:,.2f}")
    else:
        click.echo(f"{'布林通道':<12}: (資料不足，需 20 根以上)")

    click.echo(f"{'近10日支撐':<12}: ${ind.support:,.2f}")
    click.echo(f"{'近10日壓力':<12}: ${ind.resistance:,.2f}")


# ---------------------------------------------------------------------------
# 掛單建議輸出
# ---------------------------------------------------------------------------

def print_suggest_result(sr: SuggestResult) -> None:
    """輸出今日掛單建議。"""
    click.echo(_SEP)
    click.echo(f" 掛單建議 — {sr.ticker}")
    click.echo(_SEP)
    click.echo(f"{'當前股價':<12}: ${sr.current_price:,.2f} USD")
    click.echo("")

    print_technical_indicators(sr.indicators)
    click.echo("")

    # 買入建議
    click.echo("--- 買入掛單建議 ---")
    if sr.buy_orders:
        for order in sr.buy_orders:
            sign = "+" if order.pct_from_current >= 0 else ""
            click.echo(
                f"  {order.label:<8}: ${order.price_usd:,.4f} USD"
                f"  ({sign}{order.pct_from_current:.1f}%)"
            )
            click.echo(f"  {'':8}  └ {order.reason}")
    else:
        click.echo("  （資料不足，無法產生建議）")

    click.echo("")

    # 賣出建議
    click.echo("--- 賣出掛單建議 ---")
    if sr.sell_orders:
        for order in sr.sell_orders:
            sign = "+" if order.pct_from_current >= 0 else ""
            click.echo(
                f"  {order.label:<8}: ${order.price_usd:,.4f} USD"
                f"  ({sign}{order.pct_from_current:.1f}%)"
            )
            click.echo(f"  {'':8}  └ {order.reason}")
    else:
        click.echo("  （資料不足，無法產生建議）")

    click.echo("")
    click.echo("⚠️  以上建議僅供參考，基於歷史技術指標，不構成投資建議。")
    click.echo(_SEP)


# ---------------------------------------------------------------------------
# 新聞 & 情緒輸出
# ---------------------------------------------------------------------------

def print_sentiment_summary(summary: SentimentSummary) -> None:
    """輸出新聞風向摘要與各則標題。"""
    icon = _VERDICT_ICON.get(summary.verdict, "🟡")

    click.echo(_SEP)
    click.echo(f" {summary.ticker} 最新消息與市場風向")
    click.echo(_SEP)

    if summary.total == 0:
        click.echo("（目前沒有找到相關新聞）")
        click.echo(_SEP)
        return

    # 風向摘要列
    bullish_pct = round(summary.bullish / summary.total * 100) if summary.total else 0
    click.echo(
        f"風向摘要  : {icon} {summary.verdict}"
        f"  （{summary.bullish} 多 / {summary.neutral} 中 / {summary.bearish} 空"
        f"  ·  {bullish_pct}% 偏多）"
    )
    click.echo(f"平均分數  : {'+' if summary.avg_score >= 0 else ''}{summary.avg_score:.2f}"
               f"  （-2 強空 ～ +2 強多）")
    click.echo(_SUB)

    # 各則新聞
    for i, item in enumerate(summary.items, 1):
        s_icon = _SCORE_ICON.get(item.score, "🟡")
        score_str = f"{'+' if item.score > 0 else ''}{item.score}"
        time_str = _relative_time(item.published_at)

        click.echo(f"{i:>2}. {s_icon} [{score_str:>2}]  {item.title}")
        click.echo(f"     └ {item.publisher}  ·  {time_str}")

        # 顯示命中的關鍵字（僅在有命中時）
        if item.matched_keywords:
            kw_str = "  ".join(item.matched_keywords[:5])  # 最多顯示 5 個
            click.echo(f"     └ 關鍵字: {kw_str}")
        click.echo("")

    click.echo("⚠️  情緒評分為關鍵字統計，僅供快速瀏覽，不構成投資建議。")
    click.echo(_SEP)


# ---------------------------------------------------------------------------
# 工具函式
# ---------------------------------------------------------------------------

def _relative_time(iso_str: str) -> str:
    """將 ISO 8601 UTC 時間轉換為相對時間描述（例如「3 小時前」）。"""
    try:
        dt = datetime.datetime.strptime(iso_str, "%Y-%m-%dT%H:%M:%SZ")
        now = datetime.datetime.utcnow()
        delta = now - dt
        seconds = int(delta.total_seconds())
        if seconds < 60:
            return "剛剛"
        elif seconds < 3600:
            return f"{seconds // 60} 分鐘前"
        elif seconds < 86400:
            return f"{seconds // 3600} 小時前"
        else:
            return f"{seconds // 86400} 天前"
    except Exception:
        return iso_str[:10]
