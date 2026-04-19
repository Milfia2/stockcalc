"""
stockcalc v2.0 — 美股匯率損益試算工具
CLI entry point. 完全向下相容 v1.0 所有指令與測試案例。

v2.0 新增：
  - position add / list / delete  : 持倉紀錄管理
  - calc --sell-prices             : 多情境損益比較
  - calc（無 --buy-price 時）     : 從持倉紀錄計算加權平均損益
  - query 輸出新增 52 週位置指示器
"""

import sys
import click

from api import fetch_stock_info, fetch_rate, ApiError
from calculator import (
    calc_profit,
    calc_breakeven,
    calc_weighted_avg,
    calc_scenario,
    calc_price_position,
    CalcInput,
    BreakevenInput,
    LotInfo,
)
from display import (
    print_stock_info,
    print_rate_info,
    print_calc_result,
    print_breakeven_result,
    print_position_record,
    print_position_list,
    print_weighted_avg,
    print_scenario_result,
)
from storage import position_add, position_list, position_delete


# ---------------------------------------------------------------------------
# CLI root
# ---------------------------------------------------------------------------

@click.group()
@click.version_option(version="2.0.0", prog_name="stockcalc")
def cli():
    """stockcalc — 美股匯率損益試算工具 v2.0\n
    即時查詢美股股價與匯率，精確試算含手續費與匯率換算的實際損益。
    支援持倉紀錄管理、多批次加權平均成本、情境比較模式。
    """


# ---------------------------------------------------------------------------
# query（v1.0 介面保留，新增 52 週技術指標）
# ---------------------------------------------------------------------------

@cli.command("query")
@click.option("--ticker", required=True, help="美股代號，例如 AAPL、TSLA")
@click.option(
    "--currency",
    default="USD",
    show_default=True,
    type=click.Choice(["USD", "TWD"], case_sensitive=False),
    help="額外顯示的幣別換算（USD 或 TWD）",
)
def cmd_query(ticker: str, currency: str):
    """查詢美股即時股價與基本資訊（含 52 週區間指示器）。"""
    ticker = ticker.upper()
    currency = currency.upper()

    try:
        rate_info = None
        if currency == "TWD":
            rate_info = fetch_rate("USD", "TWD")
        stock_info = fetch_stock_info(ticker)
    except ApiError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(e.exit_code)

    # v2.0：計算 52 週位置指示器（計算邏輯在 calculator.py，符合設計原則）
    price_pos = None
    if stock_info.week52_high > stock_info.week52_low > 0:
        price_pos = calc_price_position(
            stock_info.price_usd,
            stock_info.week52_low,
            stock_info.week52_high,
        )

    print_stock_info(stock_info, currency=currency, rate_info=rate_info, price_pos=price_pos)


# ---------------------------------------------------------------------------
# rate（v1.0 介面完全保留）
# ---------------------------------------------------------------------------

@cli.command("rate")
@click.option("--from", "from_currency", default="USD", show_default=True, help="來源幣別")
@click.option("--to", "to_currency", default="TWD", show_default=True, help="目標幣別")
def cmd_rate(from_currency: str, to_currency: str):
    """查詢即時匯率。"""
    from_currency = from_currency.upper()
    to_currency = to_currency.upper()

    try:
        rate_info = fetch_rate(from_currency, to_currency)
    except ApiError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(e.exit_code)

    print_rate_info(rate_info)


# ---------------------------------------------------------------------------
# calc（v1.0 介面保留；新增 --sell-prices 與持倉模式）
#
# 模式判斷邏輯（三者互斥，優先級如下）：
#   1. 若 --sell-prices 提供了多個值 → 情境比較模式（搭配直接或持倉買入）
#   2. 若 --shares / --buy-price / --buy-rate 全部提供 → v1.0 直接模式
#   3. 若上述三者均未提供 → 持倉模式（從 storage 讀取該 ticker 的所有紀錄）
# ---------------------------------------------------------------------------

@cli.command("calc")
@click.option("--ticker",      required=True,                                  help="美股代號")
@click.option("--shares",      default=None, type=float,                         help="持股股數（直接模式必填）")
@click.option("--buy-price",   default=None, type=float,                       help="買入價 USD（直接模式必填）")
@click.option("--buy-rate",    default=None, type=float,                       help="買入匯率（直接模式必填）")
@click.option("--sell-price",  default=None, type=float,                       help="賣出價 USD（單一情境）")
@click.option("--sell-prices", multiple=True, type=float,                      help="多個賣出價 USD（情境比較，可重複傳入）")
@click.option("--sell-rate",   default=None, type=float,                       help="賣出匯率（預設同買入匯率）")
@click.option("--fee-rate",    default=0.001425, show_default=True, type=float, help="手續費率")
@click.option("--tax-rate",    default=0.0,   show_default=True, type=float,   help="交易稅率（美股預設 0）")
def cmd_calc(
    ticker: str,
    shares: float | None,
    buy_price: float | None,
    buy_rate: float | None,
    sell_price: float | None,
    sell_prices: tuple[float, ...],
    sell_rate: float | None,
    fee_rate: float,
    tax_rate: float,
):
    """試算買賣損益。支援直接輸入、持倉紀錄、多情境比較三種模式。"""
    ticker = ticker.upper()

    if fee_rate > 0.05:
        click.echo(f"Warning: --fee-rate {fee_rate} seems unusually high. Proceeding anyway.", err=True)

    # ── 判斷買入模式 ──────────────────────────────────────────────────────
    direct_mode = (shares is not None) and (buy_price is not None) and (buy_rate is not None)
    position_mode = not direct_mode

    if position_mode:
        # 持倉模式：從 storage 讀取該 ticker 的所有紀錄
        records = position_list(ticker)
        if not records:
            click.echo(
                f"Error: No position records found for {ticker}. "
                f"Use 'position add' to add records, or provide --shares / --buy-price / --buy-rate for direct mode.",
                err=True,
            )
            sys.exit(1)

        lots = [LotInfo(shares=r.shares, buy_price_usd=r.buy_price_usd,
                        buy_rate=r.buy_rate, note=r.note) for r in records]
        wa = calc_weighted_avg(ticker, lots, fee_rate)
        print_weighted_avg(wa)

        # 用加權平均值作為後續計算的基礎
        eff_shares    = wa.total_shares
        eff_buy_price = wa.avg_buy_price_usd
        eff_buy_rate  = wa.avg_buy_rate
    else:
        # 直接模式：驗證輸入
        errors = _validate_direct_inputs(shares, buy_price, buy_rate, fee_rate, tax_rate)
        if errors:
            for msg in errors:
                click.echo(f"Error: {msg}", err=True)
            sys.exit(3)
        eff_shares    = shares
        eff_buy_price = buy_price
        eff_buy_rate  = buy_rate

    eff_sell_rate = sell_rate if sell_rate is not None else eff_buy_rate

    # ── 判斷賣出模式 ──────────────────────────────────────────────────────
    # sell_prices 優先（情境比較）；否則用 sell_price（單一情境）
    all_sell_prices = list(sell_prices) if sell_prices else (
        [sell_price] if sell_price is not None else []
    )

    if not all_sell_prices:
        click.echo(
            "Error: Provide --sell-price <price> (single) or --sell-prices <p1> --sell-prices <p2> ... (scenario).",
            err=True,
        )
        sys.exit(3)

    for sp in all_sell_prices:
        if sp <= 0:
            click.echo("Error: --sell-price / --sell-prices must be positive numbers.", err=True)
            sys.exit(3)

    # ── 輸出 ──────────────────────────────────────────────────────────────
    if len(all_sell_prices) == 1:
        # 單一賣出價 → 與 v1.0 完全相同的輸出格式
        c_input = CalcInput(
            ticker=ticker,
            shares=eff_shares,
            buy_price_usd=eff_buy_price,
            buy_rate=eff_buy_rate,
            sell_price_usd=all_sell_prices[0],
            sell_rate=eff_sell_rate,
            fee_rate=fee_rate,
            tax_rate=tax_rate,
        )
        result = calc_profit(c_input)
        print_calc_result(result)
    else:
        # 多個賣出價 → 情境比較表
        scenario = calc_scenario(
            ticker=ticker,
            shares=eff_shares,
            buy_price_usd=eff_buy_price,
            buy_rate=eff_buy_rate,
            sell_prices=all_sell_prices,
            sell_rate=eff_sell_rate,
            fee_rate=fee_rate,
            tax_rate=tax_rate,
        )
        print_scenario_result(scenario)


# ---------------------------------------------------------------------------
# breakeven（v1.0 介面完全保留）
# ---------------------------------------------------------------------------

@cli.command("breakeven")
@click.option("--ticker",    required=True,                                   help="美股代號")
@click.option("--shares",    required=True, type=float,                         help="持股股數")
@click.option("--buy-price", required=True, type=float,                       help="買入價（USD）")
@click.option("--buy-rate",  required=True, type=float,                       help="買入時 USD/TWD 匯率")
@click.option("--sell-rate", default=None,  type=float,                       help="預期賣出匯率（預設同買入匯率）")
@click.option("--fee-rate",  default=0.001425, show_default=True, type=float, help="手續費率")
def cmd_breakeven(
    ticker: str,
    shares: float,
    buy_price: float,
    buy_rate: float,
    sell_rate: float | None,
    fee_rate: float,
):
    """計算損益平衡點（需漲多少 % 才能回本）。"""
    ticker = ticker.upper()
    errors = _validate_breakeven_inputs(shares, buy_price, buy_rate, fee_rate)
    if errors:
        for msg in errors:
            click.echo(f"Error: {msg}", err=True)
        sys.exit(3)

    if fee_rate > 0.05:
        click.echo(f"Warning: --fee-rate {fee_rate} seems unusually high. Proceeding anyway.", err=True)

    effective_sell_rate = sell_rate if sell_rate is not None else buy_rate
    be_input = BreakevenInput(
        ticker=ticker,
        shares=shares,
        buy_price_usd=buy_price,
        buy_rate=buy_rate,
        sell_rate=effective_sell_rate,
        fee_rate=fee_rate,
    )
    result = calc_breakeven(be_input)
    print_breakeven_result(result)


# ---------------------------------------------------------------------------
# position（v2.0 新增指令群組）
# ---------------------------------------------------------------------------

@cli.group("position")
def position_group():
    """管理本地持倉買入紀錄。（資料儲存於 ~/.stockcalc/positions.json）"""


@position_group.command("add")
@click.option("--ticker",    required=True,              help="美股代號")
@click.option("--shares",    required=True, type=int,    help="買入股數")
@click.option("--buy-price", required=True, type=float,  help="買入價（USD）")
@click.option("--buy-rate",  required=True, type=float,  help="買入時 USD/TWD 匯率")
@click.option("--note",      default="",                 help="備註（選填，例如：逢低加碼）")
def position_add_cmd(ticker: str, shares: float, buy_price: float, buy_rate: float, note: str):
    """新增一筆買入持倉紀錄。"""
    ticker = ticker.upper()
    try:
        record = position_add(
            ticker=ticker,
            shares=shares,
            buy_price_usd=buy_price,
            buy_rate=buy_rate,
            note=note,
        )
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(3)
    print_position_record(record, prefix="已新增")


@position_group.command("list")
@click.option("--ticker", default=None, help="只顯示指定股票的紀錄（不填則顯示全部）")
def position_list_cmd(ticker: str | None):
    """列出持倉紀錄。"""
    ticker_upper = ticker.upper() if ticker else None
    records = position_list(ticker_upper)
    print_position_list(records)


@position_group.command("delete")
@click.option("--id", "record_id", required=True, type=int, help="要刪除的紀錄 ID")
def position_delete_cmd(record_id: int):
    """刪除指定 ID 的持倉紀錄。"""
    success = position_delete(record_id)
    if success:
        click.echo(f"已刪除紀錄 #{record_id}")
    else:
        click.echo(f"Error: Record #{record_id} not found.", err=True)
        sys.exit(1)


# ---------------------------------------------------------------------------
# 輸入驗證（共用）
# ---------------------------------------------------------------------------

def _validate_direct_inputs(
    shares: float,
    buy_price: float,
    buy_rate: float,
    fee_rate: float,
    tax_rate: float,
) -> list[str]:
    errors: list[str] = []
    if shares <= 0:
        errors.append("--shares must be a positive number.")
    if buy_price <= 0:
        errors.append("--buy-price must be a positive number.")
    if buy_rate <= 0:
        errors.append("--buy-rate must be a positive number.")
    if fee_rate < 0:
        errors.append("--fee-rate must be non-negative.")
    if tax_rate < 0:
        errors.append("--tax-rate must be non-negative.")
    return errors


def _validate_breakeven_inputs(
    shares: float,
    buy_price: float,
    buy_rate: float,
    fee_rate: float,
) -> list[str]:
    errors: list[str] = []
    if shares <= 0:
        errors.append("--shares must be a positive number.")
    if buy_price <= 0:
        errors.append("--buy-price must be a positive number.")
    if buy_rate <= 0:
        errors.append("--buy-rate must be a positive number.")
    if fee_rate < 0:
        errors.append("--fee-rate must be non-negative.")
    return errors


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    cli()
