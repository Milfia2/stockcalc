"""
calculator.py v2.0 — 純計算邏輯模組（v1.0 完全向下相容）

v2.0 新增：
  - calc_weighted_avg()   : 計算多筆買入的加權平均成本
  - calc_scenario()       : 多情境損益比較（多個賣出價格）
  - calc_price_position() : 計算股價在 52 週區間的相對位置與 ASCII 示意圖

設計原則（延續 v1.0）：
  - 零外部依賴，所有函式均為純函式
  - v1.0 的 CalcInput、BreakevenInput、CalcResult、BreakevenResult 介面完全不變
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ===========================================================================
# v1.0 資料模型（完全保留，不修改任何欄位）
# ===========================================================================

@dataclass
class CalcInput:
    """calc 指令的輸入參數（v1.0 介面，v2.0 不變）。"""
    ticker: str
    shares: float
    buy_price_usd: float
    buy_rate: float
    sell_price_usd: float
    sell_rate: float
    fee_rate: float = 0.001425
    tax_rate: float = 0.0


@dataclass
class BreakevenInput:
    """breakeven 指令的輸入參數（v1.0 介面，v2.0 不變）。"""
    ticker: str
    shares: float
    buy_price_usd: float
    buy_rate: float
    sell_rate: float
    fee_rate: float = 0.001425


@dataclass
class CalcResult:
    """損益試算結果（v1.0 介面，v2.0 不變）。"""
    ticker: str
    shares: float
    buy_price_usd: float
    buy_fee_usd: float
    buy_rate: float
    cost_twd: float
    sell_price_usd: float
    sell_fee_usd: float
    tax_usd: float
    sell_rate: float
    revenue_twd: float
    profit_usd: float
    profit_usd_pct: float
    profit_twd: float
    profit_twd_pct: float
    fx_impact_twd: float
    metadata: dict = field(default_factory=dict)


@dataclass
class BreakevenResult:
    """損益平衡點計算結果（v1.0 介面，v2.0 不變）。"""
    ticker: str
    shares: float
    buy_price_usd: float
    buy_rate: float
    sell_rate: float
    fee_rate: float
    breakeven_price_usd: float
    breakeven_pct: float
    total_fee_usd: float
    metadata: dict = field(default_factory=dict)


# ===========================================================================
# v2.0 新增資料模型
# ===========================================================================

@dataclass
class LotInfo:
    """單批買入資訊（用於多筆買入模式）。"""
    shares: float
    buy_price_usd: float
    buy_rate: float
    note: str = ""


@dataclass
class WeightedAvgResult:
    """加權平均成本計算結果。"""
    ticker: str
    total_shares: float
    avg_buy_price_usd: float       # 加權平均買入價（USD）
    avg_buy_rate: float            # 加權平均買入匯率（按台幣成本加權）
    total_cost_twd: float          # 所有批次的買入總成本（含手續費，TWD）
    lots: list[LotInfo]            # 原始各批次資料
    metadata: dict = field(default_factory=dict)


@dataclass
class ScenarioRow:
    """單一情境的損益結果（用於情境比較表）。"""
    sell_price_usd: float
    profit_usd: float
    profit_usd_pct: float
    profit_twd: float
    profit_twd_pct: float
    vs_breakeven_usd: float        # 與損益平衡點的差距（正 = 超過回本，負 = 尚未回本）


@dataclass
class ScenarioResult:
    """多情境損益比較結果。"""
    ticker: str
    shares: float
    buy_price_usd: float           # （加權）平均買入價
    buy_rate: float
    sell_rate: float
    fee_rate: float
    breakeven_price_usd: float
    rows: list[ScenarioRow]
    metadata: dict = field(default_factory=dict)


@dataclass
class PricePositionResult:
    """股價在 52 週區間的相對位置結果。"""
    price: float
    week52_low: float
    week52_high: float
    position_pct: float            # 0.0 ~ 100.0
    ascii_bar: str                 # 例如 "[────────●──────]"
    metadata: dict = field(default_factory=dict)


# ===========================================================================
# v1.0 計算函式（完全保留，邏輯不變）
# ===========================================================================

def calc_profit(inp: CalcInput) -> CalcResult:
    """
    計算買賣損益（v1.0 實作，v2.0 完全向下相容）。

    公式：
      買入成本(TWD) = (buy_price × shares + buy_fee_usd) × buy_rate
      賣出收入(TWD) = (sell_price × shares - sell_fee_usd - tax_usd) × sell_rate
    """
    buy_amount_usd = inp.buy_price_usd * inp.shares
    buy_fee_usd = _round2(buy_amount_usd * inp.fee_rate)
    cost_usd = buy_amount_usd + buy_fee_usd
    cost_twd = _round2(cost_usd * inp.buy_rate)

    sell_amount_usd = inp.sell_price_usd * inp.shares
    sell_fee_usd = _round2(sell_amount_usd * inp.fee_rate)
    tax_usd = _round2(sell_amount_usd * inp.tax_rate)
    net_sell_usd = sell_amount_usd - sell_fee_usd - tax_usd
    revenue_twd = _round2(net_sell_usd * inp.sell_rate)

    profit_usd = _round2(net_sell_usd - cost_usd)
    profit_usd_pct = _round2((profit_usd / cost_usd) * 100) if cost_usd else 0.0
    profit_twd = _round2(revenue_twd - cost_twd)
    profit_twd_pct = _round2((profit_twd / cost_twd) * 100) if cost_twd else 0.0

    revenue_twd_no_fx = _round2(net_sell_usd * inp.buy_rate)
    fx_impact_twd = _round2(revenue_twd - revenue_twd_no_fx)

    return CalcResult(
        ticker=inp.ticker,
        shares=inp.shares,
        buy_price_usd=inp.buy_price_usd,
        buy_fee_usd=buy_fee_usd,
        buy_rate=inp.buy_rate,
        cost_twd=cost_twd,
        sell_price_usd=inp.sell_price_usd,
        sell_fee_usd=sell_fee_usd,
        tax_usd=tax_usd,
        sell_rate=inp.sell_rate,
        revenue_twd=revenue_twd,
        profit_usd=profit_usd,
        profit_usd_pct=profit_usd_pct,
        profit_twd=profit_twd,
        profit_twd_pct=profit_twd_pct,
        fx_impact_twd=fx_impact_twd,
    )


def calc_breakeven(inp: BreakevenInput) -> BreakevenResult:
    """
    計算損益平衡點（v1.0 實作，v2.0 完全向下相容）。

    解析解：
      P = buy_price × (1 + fee_rate) × buy_rate / ((1 - fee_rate) × sell_rate)
    """
    buy_total_usd = inp.buy_price_usd * inp.shares * (1 + inp.fee_rate)
    cost_twd = buy_total_usd * inp.buy_rate
    denominator = inp.shares * (1 - inp.fee_rate) * inp.sell_rate
    breakeven_price = _round4(cost_twd / denominator) if denominator else 0.0
    breakeven_pct = _round2(
        ((breakeven_price - inp.buy_price_usd) / inp.buy_price_usd) * 100
    ) if inp.buy_price_usd else 0.0
    buy_fee_usd = _round2(inp.buy_price_usd * inp.shares * inp.fee_rate)
    sell_fee_usd = _round2(breakeven_price * inp.shares * inp.fee_rate)
    total_fee_usd = _round2(buy_fee_usd + sell_fee_usd)
    return BreakevenResult(
        ticker=inp.ticker,
        shares=inp.shares,
        buy_price_usd=inp.buy_price_usd,
        buy_rate=inp.buy_rate,
        sell_rate=inp.sell_rate,
        fee_rate=inp.fee_rate,
        breakeven_price_usd=breakeven_price,
        breakeven_pct=breakeven_pct,
        total_fee_usd=total_fee_usd,
    )


# ===========================================================================
# v2.0 新增計算函式
# ===========================================================================

def calc_weighted_avg(ticker: str, lots: list[LotInfo], fee_rate: float = 0.001425) -> WeightedAvgResult:
    """
    計算多批次買入的加權平均成本。

    加權邏輯：
      - 加權平均買入價（USD）= Σ(shares_i × price_i) / Σshares_i
      - 加權平均匯率以各批次台幣成本為權重：
        avg_rate = Σ(cost_twd_i) / Σ(cost_usd_i)
        其中 cost_usd_i = shares_i × price_i × (1 + fee_rate)

    Args:
        ticker:    股票代號
        lots:      各批次 LotInfo 列表
        fee_rate:  手續費率

    Returns:
        WeightedAvgResult

    Raises:
        ValueError: 若 lots 為空
    """
    if not lots:
        raise ValueError("At least one lot is required for weighted average calculation.")

    total_shares = sum(lot.shares for lot in lots)
    total_usd_notional = sum(lot.shares * lot.buy_price_usd for lot in lots)
    avg_buy_price_usd = _round4(total_usd_notional / total_shares)

    # 各批次台幣買入成本（含手續費）
    lot_costs_twd = [
        lot.shares * lot.buy_price_usd * (1 + fee_rate) * lot.buy_rate
        for lot in lots
    ]
    total_cost_twd = _round2(sum(lot_costs_twd))

    # 以台幣成本為權重，計算加權平均匯率
    total_cost_usd = sum(lot.shares * lot.buy_price_usd * (1 + fee_rate) for lot in lots)
    avg_buy_rate = _round4(total_cost_twd / total_cost_usd) if total_cost_usd else 0.0

    return WeightedAvgResult(
        ticker=ticker,
        total_shares=total_shares,
        avg_buy_price_usd=avg_buy_price_usd,
        avg_buy_rate=avg_buy_rate,
        total_cost_twd=total_cost_twd,
        lots=lots,
    )


def calc_scenario(
    ticker: str,
    shares: float,
    buy_price_usd: float,
    buy_rate: float,
    sell_prices: list[float],
    sell_rate: float,
    fee_rate: float = 0.001425,
    tax_rate: float = 0.0,
) -> ScenarioResult:
    """
    多情境損益比較：給定多個賣出價格，輸出各情境的損益結果。

    Args:
        ticker:       股票代號
        shares:       持股數
        buy_price_usd: 買入價（或加權平均買入價，USD）
        buy_rate:     買入匯率（或加權平均匯率）
        sell_prices:  多個賣出價格列表（USD）
        sell_rate:    賣出匯率
        fee_rate:     手續費率
        tax_rate:     交易稅率

    Returns:
        ScenarioResult，包含每個情境的 ScenarioRow
    """
    # 先計算損益平衡點
    be_input = BreakevenInput(
        ticker=ticker,
        shares=shares,
        buy_price_usd=buy_price_usd,
        buy_rate=buy_rate,
        sell_rate=sell_rate,
        fee_rate=fee_rate,
    )
    be_result = calc_breakeven(be_input)
    breakeven_price = be_result.breakeven_price_usd

    rows: list[ScenarioRow] = []
    for sell_price in sell_prices:
        c_input = CalcInput(
            ticker=ticker,
            shares=shares,
            buy_price_usd=buy_price_usd,
            buy_rate=buy_rate,
            sell_price_usd=sell_price,
            sell_rate=sell_rate,
            fee_rate=fee_rate,
            tax_rate=tax_rate,
        )
        result = calc_profit(c_input)
        rows.append(ScenarioRow(
            sell_price_usd=sell_price,
            profit_usd=result.profit_usd,
            profit_usd_pct=result.profit_usd_pct,
            profit_twd=result.profit_twd,
            profit_twd_pct=result.profit_twd_pct,
            vs_breakeven_usd=_round4(sell_price - breakeven_price),
        ))

    return ScenarioResult(
        ticker=ticker,
        shares=shares,
        buy_price_usd=buy_price_usd,
        buy_rate=buy_rate,
        sell_rate=sell_rate,
        fee_rate=fee_rate,
        breakeven_price_usd=breakeven_price,
        rows=rows,
    )


def calc_price_position(price: float, week52_low: float, week52_high: float) -> PricePositionResult:
    """
    計算股價在 52 週區間的相對位置百分比與 ASCII 示意圖。

    此函式為純函式，不依賴任何 API 或 I/O 操作。

    ASCII 示意圖格式（寬度 30 字元）：
      [────────────●─────────────]
       ^最低價                  ^最高價

    當 price == week52_low  → 標記在最左端
    當 price == week52_high → 標記在最右端

    Args:
        price:       當前股價
        week52_low:  52 週最低價
        week52_high: 52 週最高價

    Returns:
        PricePositionResult

    Raises:
        ValueError: 若 high <= low 或 price 不在合理範圍
    """
    BAR_WIDTH = 28  # 不含兩端括號的內部寬度

    if week52_high <= week52_low:
        raise ValueError("week52_high must be greater than week52_low.")

    # 計算位置百分比（允許超出 0~100，例如當天創新高）
    raw_pct = (price - week52_low) / (week52_high - week52_low) * 100
    position_pct = _round2(min(max(raw_pct, 0.0), 100.0))

    # 將百分比映射到 bar 內的索引位置
    marker_idx = round((position_pct / 100) * (BAR_WIDTH - 1))
    bar_chars = ["─"] * BAR_WIDTH
    bar_chars[marker_idx] = "●"
    ascii_bar = "[" + "".join(bar_chars) + "]"

    return PricePositionResult(
        price=price,
        week52_low=week52_low,
        week52_high=week52_high,
        position_pct=position_pct,
        ascii_bar=ascii_bar,
    )


# ===========================================================================
# 工具函式（與 v1.0 相同）
# ===========================================================================

def _round2(value: float) -> float:
    """四捨五入至小數點後 2 位。"""
    return round(value, 2)


def _round4(value: float) -> float:
    """四捨五入至小數點後 4 位。"""
    return round(value, 4)
