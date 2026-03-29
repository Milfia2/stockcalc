"""
display.py v2.0 — 輸出格式化模組（v1.0 完全向下相容）

v2.0 新增：
  - print_position_record()    : 單筆持倉紀錄輸出
  - print_position_list()      : 持倉列表輸出
  - print_weighted_avg()       : 加權平均成本摘要
  - print_scenario_result()    : 情境比較表
  v1.0 的 print_stock_info() 新增 52 週位置指示器輸出
"""

from __future__ import annotations

import click

from api import StockInfo, RateInfo
from calculator import (
    CalcResult,
    BreakevenResult,
    WeightedAvgResult,
    ScenarioResult,
    PricePositionResult,
)
from storage import PositionRecord


# ---------------------------------------------------------------------------
# 共用常數（與 v1.0 相同）
# ---------------------------------------------------------------------------

_SEP_MAIN = "=" * 38
_SEP_SUB  = "-" * 38
_LBL_W    = 12


# ===========================================================================
# v1.0 輸出函式（介面完全相同，query 新增技術指標段落）
# ===========================================================================

def print_stock_info(
    stock: StockInfo,
    currency: str = "USD",
    rate_info: RateInfo | None = None,
    price_pos: PricePositionResult | None = None,   # v2.0 新增，預設 None 保持向下相容
) -> None:
    """
    輸出股票即時資訊。

    v2.0 新增 price_pos 參數；若為 None 則輸出格式與 v1.0 完全相同。
    """
    price_str = f"${stock.price_usd:,.2f} USD"
    if currency == "TWD" and rate_info is not None:
        price_twd = stock.price_usd * rate_info.rate
        price_str += f"  (${price_twd:,.0f} TWD)"

    sign = "+" if stock.change >= 0 else ""
    change_str = f"{sign}{stock.change:,.2f} ({sign}{stock.change_pct:.2f}%)"

    click.echo(f"{'Ticker':<{_LBL_W}}: {stock.ticker}")
    click.echo(f"{'Price':<{_LBL_W}}: {price_str}")
    click.echo(f"{'Change':<{_LBL_W}}: {change_str}")
    click.echo(f"{'52W High':<{_LBL_W}}: ${stock.week52_high:,.2f}")
    click.echo(f"{'52W Low':<{_LBL_W}}: ${stock.week52_low:,.2f}")

    # v2.0 技術指標（僅當 price_pos 不為 None 時輸出）
    if price_pos is not None:
        click.echo(f"{'52W Pos':<{_LBL_W}}: {price_pos.ascii_bar}  {price_pos.position_pct:.1f}%")

    click.echo(f"{'Updated':<{_LBL_W}}: {stock.fetched_at}")


def print_rate_info(rate: RateInfo) -> None:
    """輸出匯率資訊（v1.0 介面不變）。"""
    click.echo(f"1 {rate.from_currency} = {rate.rate:,.4f} {rate.to_currency}")
    click.echo(f"Updated: {rate.updated_at}")


def print_calc_result(r: CalcResult) -> None:
    """輸出損益試算結果（v1.0 介面不變）。"""
    click.echo(_SEP_MAIN)
    click.echo(" 損益試算")
    click.echo(_SEP_MAIN)
    click.echo(f"{'Ticker':<10}: {r.ticker}")
    click.echo(f"{'持股數':<10}: {r.shares:,} 股")
    click.echo("")

    click.echo("--- 買入成本 ---")
    click.echo(f"{'買入價格':<10}: ${r.buy_price_usd:,.2f} USD × {r.shares:,} 股")
    click.echo(f"{'手續費（買）':<10}: ${r.buy_fee_usd:,.2f} USD")
    click.echo(f"{'買入匯率':<10}: {r.buy_rate:,.2f} TWD/USD")
    click.echo(f"{'買入總成本':<10}: ${r.cost_twd:,.0f} TWD")
    click.echo("")

    click.echo("--- 賣出試算 ---")
    click.echo(f"{'賣出價格':<10}: ${r.sell_price_usd:,.2f} USD × {r.shares:,} 股")
    click.echo(f"{'手續費（賣）':<10}: ${r.sell_fee_usd:,.2f} USD")
    if r.tax_usd > 0:
        click.echo(f"{'交易稅':<10}: ${r.tax_usd:,.2f} USD")
    click.echo(f"{'賣出匯率':<10}: {r.sell_rate:,.2f} TWD/USD")
    click.echo(f"{'賣出到手':<10}: ${r.revenue_twd:,.0f} TWD")
    click.echo("")

    click.echo("--- 損益結果 ---")
    click.echo(f"{'美元損益':<10}: {_signed_usd(r.profit_usd)}  ({_signed_pct(r.profit_usd_pct)})")
    click.echo(f"{'台幣損益':<10}: {_signed_twd(r.profit_twd)}  ({_signed_pct(r.profit_twd_pct)})")

    if r.fx_impact_twd == 0:
        fx_str = "$0 TWD（匯率無變動）"
    else:
        rate_arrow = f"{r.buy_rate:,.2f} → {r.sell_rate:,.2f}"
        fx_str = f"{_signed_twd(r.fx_impact_twd)}（匯率 {rate_arrow}）"
    click.echo(f"{'匯率影響':<10}: {fx_str}")
    click.echo(_SEP_MAIN)


def print_breakeven_result(r: BreakevenResult) -> None:
    """輸出損益平衡點分析（v1.0 介面不變）。"""
    click.echo(_SEP_MAIN)
    click.echo(" 損益平衡分析")
    click.echo(_SEP_MAIN)
    click.echo(f"{'Ticker':<12}: {r.ticker}")
    click.echo(f"{'持股數':<12}: {r.shares:,} 股")
    click.echo(f"{'買入價':<12}: ${r.buy_price_usd:,.2f} USD")
    click.echo(
        f"{'損益平衡點':<12}: ${r.breakeven_price_usd:,.4f} USD"
        f"  ({_signed_pct(r.breakeven_pct)})"
    )
    fx_note = (
        "匯率無變動"
        if r.buy_rate == r.sell_rate
        else f"匯率 {r.buy_rate:,.2f} → {r.sell_rate:,.2f}"
    )
    click.echo(
        f"{'考量因素':<12}: 手續費（買+賣）= ${r.total_fee_usd:,.2f} USD，{fx_note}"
    )
    click.echo(_SEP_MAIN)


# ===========================================================================
# v2.0 新增輸出函式
# ===========================================================================

def print_position_record(r: PositionRecord, prefix: str = "已新增") -> None:
    """輸出單筆持倉紀錄（新增/確認用）。"""
    note_str = f"  [{r.note}]" if r.note else ""
    click.echo(
        f"{prefix}: [#{r.id}] {r.ticker}  "
        f"{r.shares:,} 股 @ ${r.buy_price_usd:,.2f} USD  "
        f"匯率 {r.buy_rate:,.2f}{note_str}"
    )


def print_position_list(records: list[PositionRecord]) -> None:
    """輸出持倉紀錄列表（表格格式）。"""
    if not records:
        click.echo("（目前沒有持倉紀錄）")
        return

    header = f"{'ID':>4}  {'Ticker':<8}  {'股數':>6}  {'買入價(USD)':>12}  {'匯率':>8}  備註"
    click.echo(_SEP_MAIN)
    click.echo(" 持倉紀錄")
    click.echo(_SEP_MAIN)
    click.echo(header)
    click.echo("-" * len(header))
    for r in records:
        note = r.note[:12] + "…" if len(r.note) > 13 else r.note
        click.echo(
            f"{r.id:>4}  {r.ticker:<8}  {r.shares:>6,}  "
            f"${r.buy_price_usd:>11,.2f}  {r.buy_rate:>8,.2f}  {note}"
        )
    click.echo(_SEP_MAIN)
    click.echo(f"共 {len(records)} 筆")


def print_weighted_avg(wa: WeightedAvgResult) -> None:
    """輸出加權平均成本摘要（多批次買入模式）。"""
    click.echo(_SEP_MAIN)
    click.echo(f" {wa.ticker} 加權平均成本（共 {len(wa.lots)} 批）")
    click.echo(_SEP_MAIN)
    for i, lot in enumerate(wa.lots, 1):
        note = f"  [{lot.note}]" if lot.note else ""
        click.echo(
            f"  批次 {i}: {lot.shares:,} 股 @ ${lot.buy_price_usd:,.2f} USD  "
            f"匯率 {lot.buy_rate:,.2f}{note}"
        )
    click.echo(_SEP_SUB)
    click.echo(f"{'總股數':<12}: {wa.total_shares:,} 股")
    click.echo(f"{'加權均價':<12}: ${wa.avg_buy_price_usd:,.4f} USD")
    click.echo(f"{'加權均匯率':<12}: {wa.avg_buy_rate:,.4f} TWD/USD")
    click.echo(f"{'買入總成本':<12}: ${wa.total_cost_twd:,.0f} TWD（含手續費）")
    click.echo(_SEP_MAIN)


def print_scenario_result(sr: ScenarioResult) -> None:
    """輸出多情境損益比較表。"""
    click.echo(_SEP_MAIN)
    click.echo(f" {sr.ticker} 情境比較（損益平衡點 ${sr.breakeven_price_usd:,.4f} USD）")
    click.echo(_SEP_MAIN)

    hdr = (
        f"{'賣出價(USD)':>12}  {'美元損益':>12}  {'報酬率':>7}  "
        f"{'台幣損益':>12}  {'報酬率':>7}  {'距回本':>10}"
    )
    click.echo(hdr)
    click.echo("-" * len(hdr))

    for row in sr.rows:
        be_sign = "+" if row.vs_breakeven_usd >= 0 else ""
        be_str = f"{be_sign}${row.vs_breakeven_usd:,.4f}"
        click.echo(
            f"${row.sell_price_usd:>11,.2f}  "
            f"{_signed_usd_short(row.profit_usd):>12}  "
            f"{_signed_pct(row.profit_usd_pct):>7}  "
            f"{_signed_twd_short(row.profit_twd):>12}  "
            f"{_signed_pct(row.profit_twd_pct):>7}  "
            f"{be_str:>10}"
        )

    click.echo(_SEP_MAIN)
    click.echo(
        f"  持股: {sr.shares:,} 股  買入均價: ${sr.buy_price_usd:,.2f} USD  "
        f"買入均匯率: {sr.buy_rate:,.2f}  賣出匯率: {sr.sell_rate:,.2f}"
    )


# ===========================================================================
# 格式化工具函式（v1.0 + v2.0 共用）
# ===========================================================================

def _signed_usd(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}${value:,.2f} USD"


def _signed_usd_short(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}${value:,.2f}"


def _signed_twd(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}${value:,.0f} TWD"


def _signed_twd_short(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}${value:,.0f}"


def _signed_pct(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.2f}%"
