"""
stockcalc v3.0 — 美股匯率損益試算工具
CLI entry point. 完全向下相容 v1.0 / v2.0 所有指令。

v3.0 新增：
  - suggest  : 今日掛單建議（MA + 布林通道）
  - news     : 最新消息與市場風向（關鍵字情緒評分）
"""

import sys
import click

from api import fetch_stock_info, fetch_rate, ApiError
from v3_news_api import fetch_history, fetch_news
from v3_calculator import (
    # v1.0 / v2.0（re-export）
    calc_profit, calc_breakeven, calc_weighted_avg, calc_scenario, calc_price_position,
    CalcInput, BreakevenInput, LotInfo,
    # v3.0 新增
    calc_technical_indicators, calc_suggest_orders,
    score_sentiment, calc_sentiment_summary,
)
from v3_display import (
    # v1.0 / v2.0（re-export）
    print_stock_info, print_rate_info, print_calc_result, print_breakeven_result,
    print_position_record, print_position_list, print_weighted_avg, print_scenario_result,
    # v3.0 新增
    print_suggest_result, print_sentiment_summary,
)
from storage import position_add, position_list, position_delete


# ---------------------------------------------------------------------------
# CLI root
# ---------------------------------------------------------------------------

@click.group()
@click.version_option(version="3.0.0", prog_name="stockcalc")
def cli():
    """stockcalc — 美股匯率損益試算工具 v3.0\n
    查詢股價/匯率、損益試算、持倉管理、掛單建議、市場風向一站搞定。
    """


# ===========================================================================
# v1.0 指令（完全保留）
# ===========================================================================

@cli.command("query")
@click.option("--ticker", required=True, help="美股代號，例如 AAPL、TSLA")
@click.option(
    "--currency", default="USD", show_default=True,
    type=click.Choice(["USD", "TWD"], case_sensitive=False),
    help="額外顯示的幣別換算（USD 或 TWD）",
)
def cmd_query(ticker: str, currency: str):
    """查詢美股即時股價與基本資訊（含 52 週區間指示器）。"""
    ticker = ticker.upper()
    currency = currency.upper()
    try:
        rate_info = fetch_rate("USD", "TWD") if currency == "TWD" else None
        stock_info = fetch_stock_info(ticker)
    except ApiError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(e.exit_code)

    price_pos = None
    if stock_info.week52_high > stock_info.week52_low > 0:
        price_pos = calc_price_position(
            stock_info.price_usd, stock_info.week52_low, stock_info.week52_high
        )
    print_stock_info(stock_info, currency=currency, rate_info=rate_info, price_pos=price_pos)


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


@cli.command("calc")
@click.option("--ticker",      required=True,                                   help="美股代號")
@click.option("--shares",      default=None, type=float,                          help="持股股數（直接模式必填）")
@click.option("--buy-price",   default=None, type=float,                        help="買入價 USD（直接模式必填）")
@click.option("--buy-rate",    default=None, type=float,                        help="買入匯率（直接模式必填）")
@click.option("--sell-price",  default=None, type=float,                        help="賣出價 USD（單一情境）")
@click.option("--sell-prices", multiple=True, type=float,                       help="多個賣出價（情境比較，可重複傳入）")
@click.option("--sell-rate",   default=None, type=float,                        help="賣出匯率（預設同買入匯率）")
@click.option("--fee-rate",    default=0.001425, show_default=True, type=float, help="手續費率")
@click.option("--tax-rate",    default=0.0,   show_default=True, type=float,    help="交易稅率")
def cmd_calc(ticker, shares, buy_price, buy_rate, sell_price, sell_prices,
             sell_rate, fee_rate, tax_rate):
    """試算買賣損益。支援直接輸入、持倉紀錄、多情境比較三種模式。"""
    ticker = ticker.upper()

    if fee_rate > 0.05:
        click.echo(f"Warning: --fee-rate {fee_rate} seems unusually high. Proceeding anyway.", err=True)

    direct_mode = (shares is not None) and (buy_price is not None) and (buy_rate is not None)

    if not direct_mode:
        records = position_list(ticker)
        if not records:
            click.echo(
                f"Error: No position records found for {ticker}. "
                f"Use 'position add' to add records, or provide --shares / --buy-price / --buy-rate.",
                err=True,
            )
            sys.exit(1)
        lots = [LotInfo(shares=r.shares, buy_price_usd=r.buy_price_usd,
                        buy_rate=r.buy_rate, note=r.note) for r in records]
        wa = calc_weighted_avg(ticker, lots, fee_rate)
        print_weighted_avg(wa)
        eff_shares, eff_buy_price, eff_buy_rate = wa.total_shares, wa.avg_buy_price_usd, wa.avg_buy_rate
    else:
        errors = _validate_direct_inputs(shares, buy_price, buy_rate, fee_rate, tax_rate)
        if errors:
            for msg in errors:
                click.echo(f"Error: {msg}", err=True)
            sys.exit(3)
        eff_shares, eff_buy_price, eff_buy_rate = shares, buy_price, buy_rate

    eff_sell_rate = sell_rate if sell_rate is not None else eff_buy_rate
    all_sell_prices = list(sell_prices) if sell_prices else ([sell_price] if sell_price else [])

    if not all_sell_prices:
        click.echo("Error: Provide --sell-price <price> or --sell-prices <p1> --sell-prices <p2> ...", err=True)
        sys.exit(3)

    if len(all_sell_prices) == 1:
        result = calc_profit(CalcInput(
            ticker=ticker, shares=eff_shares,
            buy_price_usd=eff_buy_price, buy_rate=eff_buy_rate,
            sell_price_usd=all_sell_prices[0], sell_rate=eff_sell_rate,
            fee_rate=fee_rate, tax_rate=tax_rate,
        ))
        print_calc_result(result)
    else:
        scenario = calc_scenario(
            ticker=ticker, shares=eff_shares,
            buy_price_usd=eff_buy_price, buy_rate=eff_buy_rate,
            sell_prices=all_sell_prices, sell_rate=eff_sell_rate,
            fee_rate=fee_rate, tax_rate=tax_rate,
        )
        print_scenario_result(scenario)


@cli.command("breakeven")
@click.option("--ticker",    required=True,                                    help="美股代號")
@click.option("--shares",    required=True, type=float,                          help="持股股數")
@click.option("--buy-price", required=True, type=float,                        help="買入價（USD）")
@click.option("--buy-rate",  required=True, type=float,                        help="買入時 USD/TWD 匯率")
@click.option("--sell-rate", default=None,  type=float,                        help="預期賣出匯率")
@click.option("--fee-rate",  default=0.001425, show_default=True, type=float,  help="手續費率")
def cmd_breakeven(ticker, shares, buy_price, buy_rate, sell_rate, fee_rate):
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
    result = calc_breakeven(BreakevenInput(
        ticker=ticker, shares=shares,
        buy_price_usd=buy_price, buy_rate=buy_rate,
        sell_rate=effective_sell_rate, fee_rate=fee_rate,
    ))
    print_breakeven_result(result)


# ===========================================================================
# v2.0 指令（完全保留）
# ===========================================================================

@cli.group("position")
def position_group():
    """管理本地持倉買入紀錄。（資料儲存於 ~/.stockcalc/positions.json）"""


@position_group.command("add")
@click.option("--ticker",    required=True,             help="美股代號")
@click.option("--shares",    required=True, type=float,   help="買入股數")
@click.option("--buy-price", required=True, type=float, help="買入價（USD）")
@click.option("--buy-rate",  required=True, type=float, help="買入時 USD/TWD 匯率")
@click.option("--note",      default="",                help="備註（選填）")
def position_add_cmd(ticker, shares, buy_price, buy_rate, note):
    """新增一筆買入持倉紀錄。"""
    ticker = ticker.upper()
    try:
        record = position_add(ticker=ticker, shares=shares,
                              buy_price_usd=buy_price, buy_rate=buy_rate, note=note)
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(3)
    print_position_record(record, prefix="已新增")


@position_group.command("list")
@click.option("--ticker", default=None, help="只顯示指定股票（不填則顯示全部）")
def position_list_cmd(ticker):
    """列出持倉紀錄。"""
    records = position_list(ticker.upper() if ticker else None)
    print_position_list(records)


@position_group.command("delete")
@click.option("--id", "record_id", required=True, type=int, help="要刪除的紀錄 ID")
def position_delete_cmd(record_id):
    """刪除指定 ID 的持倉紀錄。"""
    if position_delete(record_id):
        click.echo(f"已刪除紀錄 #{record_id}")
    else:
        click.echo(f"Error: Record #{record_id} not found.", err=True)
        sys.exit(1)


# ===========================================================================
# v3.0 新增指令
# ===========================================================================

@cli.command("suggest")
@click.option("--ticker",  required=True,                               help="美股代號")
@click.option("--period",  default="3mo", show_default=True,
              type=click.Choice(["1mo", "3mo", "6mo", "1y"], case_sensitive=False),
              help="用於計算技術指標的歷史資料期間")
def cmd_suggest(ticker: str, period: str):
    """今日掛單建議（基於 MA5 / MA20 / MA60 + 布林通道）。"""
    ticker = ticker.upper()

    try:
        stock_info = fetch_stock_info(ticker)
        history    = fetch_history(ticker, period=period)
    except ApiError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(e.exit_code)

    closes = [bar.close for bar in history.bars]

    if len(closes) < 5:
        click.echo(
            f"Error: Not enough historical data for {ticker} "
            f"(need ≥ 5 bars, got {len(closes)}).",
            err=True,
        )
        sys.exit(1)

    indicators = calc_technical_indicators(
        ticker=ticker,
        current_price=stock_info.price_usd,
        closes=closes,
    )
    suggest = calc_suggest_orders(indicators)
    print_suggest_result(suggest)


@cli.command("news")
@click.option("--ticker", required=True,                    help="美股代號")
@click.option("--limit",  default=8, show_default=True,
              type=click.IntRange(1, 20),                   help="顯示新聞筆數（1–20）")
def cmd_news(ticker: str, limit: int):
    """顯示最新消息與市場風向（關鍵字情緒評分）。"""
    ticker = ticker.upper()

    try:
        feed = fetch_news(ticker, limit=limit)
    except ApiError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(e.exit_code)

    scores = [
        score_sentiment(
            title=item.title,
            publisher=item.publisher,
            published_at=item.published_at,
        )
        for item in feed.items
    ]

    summary = calc_sentiment_summary(ticker, scores)
    print_sentiment_summary(summary)


# ---------------------------------------------------------------------------
# 輸入驗證（共用）
# ---------------------------------------------------------------------------

def _validate_direct_inputs(shares, buy_price, buy_rate, fee_rate, tax_rate) -> list[str]:
    errors = []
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


def _validate_breakeven_inputs(shares, buy_price, buy_rate, fee_rate) -> list[str]:
    errors = []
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
