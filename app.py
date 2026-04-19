"""
app.py — stockcalc Web UI
啟動方式：streamlit run app.py
"""

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
from dataclasses import asdict

# ── 從既有模組 import（需與 app.py 放在同一目錄）─────────────────────────
from api import fetch_stock_info, fetch_rate, ApiError, StockInfo, RateInfo
from v3_news_api import fetch_history, fetch_news
from v3_calculator import (
    calc_profit, calc_breakeven, calc_weighted_avg, calc_scenario,
    calc_price_position, calc_technical_indicators, calc_suggest_orders,
    score_sentiment, calc_sentiment_summary,
    CalcInput, BreakevenInput, LotInfo,
)
from storage import position_add, position_list, position_delete, PositionRecord


# ============================================================
# 全域設定
# ============================================================

st.set_page_config(
    page_title="stockcalc",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── 深色金融終端美學 ────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@300;400;600&display=swap');

:root {
  --bg:        #0a0e17;
  --surface:   #111827;
  --surface2:  #1a2235;
  --border:    #1e3a5f;
  --accent:    #00d4aa;
  --accent2:   #3b82f6;
  --bull:      #00d4aa;
  --bear:      #f43f5e;
  --text:      #e2e8f0;
  --muted:     #64748b;
  --mono:      'IBM Plex Mono', monospace;
  --sans:      'IBM Plex Sans', sans-serif;
}

html, body, [data-testid="stAppViewContainer"] {
  background-color: var(--bg) !important;
  color: var(--text) !important;
  font-family: var(--sans) !important;
}

[data-testid="stSidebar"] {
  background-color: var(--surface) !important;
  border-right: 1px solid var(--border) !important;
}

[data-testid="stSidebar"] * { color: var(--text) !important; }

h1, h2, h3 { font-family: var(--mono) !important; letter-spacing: -0.02em; }
h1 { color: var(--accent) !important; }
h2 { color: var(--text) !important; border-bottom: 1px solid var(--border); padding-bottom: .4rem; }
h3 { color: var(--accent2) !important; font-size: 1rem !important; }

/* inputs */
[data-testid="stTextInput"] input,
[data-testid="stNumberInput"] input,
[data-testid="stSelectbox"] select {
  background: var(--surface2) !important;
  border: 1px solid var(--border) !important;
  color: var(--text) !important;
  font-family: var(--mono) !important;
  border-radius: 4px !important;
}

/* buttons */
.stButton > button {
  background: var(--accent) !important;
  color: #0a0e17 !important;
  font-family: var(--mono) !important;
  font-weight: 600 !important;
  border: none !important;
  border-radius: 4px !important;
  transition: opacity .15s;
}
.stButton > button:hover { opacity: .85 !important; }

/* metric cards */
[data-testid="stMetricValue"] {
  font-family: var(--mono) !important;
  font-size: 1.6rem !important;
  color: var(--accent) !important;
}
[data-testid="stMetricLabel"] { color: var(--muted) !important; font-size: .75rem !important; }
[data-testid="stMetricDelta"] { font-family: var(--mono) !important; }

/* dataframe */
[data-testid="stDataFrame"] { background: var(--surface) !important; }

/* divider */
hr { border-color: var(--border) !important; }

/* expander */
details > summary { color: var(--accent2) !important; font-family: var(--mono) !important; }

/* tabs */
button[data-baseweb="tab"] {
  font-family: var(--mono) !important;
  color: var(--muted) !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
  color: var(--accent) !important;
  border-bottom-color: var(--accent) !important;
}

/* alert boxes */
[data-testid="stAlert"] { border-radius: 4px !important; }
</style>
""", unsafe_allow_html=True)


# ============================================================
# Sidebar 導航
# ============================================================

with st.sidebar:
    st.markdown("# 📈 stockcalc")
    st.markdown("<small style='color:#64748b;font-family:monospace'>v3.0 · 美股損益試算</small>",
                unsafe_allow_html=True)
    st.markdown("---")

    page = st.radio(
        "功能選單",
        ["📊 股票查詢", "💰 損益試算", "⚖️ 損益平衡", "🎯 情境比較",
         "📁 持倉管理", "💡 掛單建議", "📰 市場風向"],
        label_visibility="collapsed",
    )
    st.markdown("---")
    st.markdown(
        "<small style='color:#64748b'>資料來源：Yahoo Finance<br>⚠️ 僅供參考，不構成投資建議</small>",
        unsafe_allow_html=True,
    )


# ============================================================
# 共用工具
# ============================================================

def _bull(v): return f"<span style='color:#00d4aa;font-family:monospace'>{v}</span>"
def _bear(v): return f"<span style='color:#f43f5e;font-family:monospace'>{v}</span>"
def _mono(v): return f"<span style='font-family:monospace'>{v}</span>"

def _signed_color(value: float, fmt: str = "+,.2f") -> str:
    s = format(value, fmt)
    if not s.startswith("-"):
        s = "+" + s
    return _bull(s) if value >= 0 else _bear(s)

@st.cache_data(ttl=60, show_spinner=False)
def _get_stock(ticker):
    return fetch_stock_info(ticker)

@st.cache_data(ttl=300, show_spinner=False)
def _get_rate(f, t):
    return fetch_rate(f, t)

@st.cache_data(ttl=300, show_spinner=False)
def _get_history(ticker, period):
    return fetch_history(ticker, period)

@st.cache_data(ttl=300, show_spinner=False)
def _get_news(ticker, limit):
    return fetch_news(ticker, limit)

rate_default = _get_rate("USD", "TWD").rate if _get_rate("USD", "TWD") else 31.5
# ============================================================
# 頁面：股票查詢
# ============================================================

if page == "📊 股票查詢":
    st.title("股票查詢")

    col1, col2 = st.columns([2, 1])
    with col1:
        ticker = st.text_input("股票代號", value="AAPL", placeholder="AAPL / TSLA / NVDA").upper()
    with col2:
        currency = st.selectbox("顯示幣別", ["USD", "TWD"])

    if st.button("查詢"):
        with st.spinner("載入中..."):
            try:
                rate_info = _get_rate("USD", "TWD") if currency == "TWD" else None
                stock = _get_stock(ticker)
            except ApiError as e:
                st.error(str(e)); st.stop()

        twd_price = stock.price_usd * rate_info.rate if rate_info else None

        # ── 頂部 KPI 卡片 ─────────────────────────────────
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("現價 (USD)", f"${stock.price_usd:,.2f}",
                  f"{stock.change:+,.2f} ({stock.change_pct:+.2f}%)")
        if twd_price:
            c2.metric("現價 (TWD)", f"${twd_price:,.0f}",
                      f"匯率 {rate_info.rate:.2f}")
        else:
            c2.metric("52W High", f"${stock.week52_high:,.2f}")
        c3.metric("52W High", f"${stock.week52_high:,.2f}")
        c4.metric("52W Low",  f"${stock.week52_low:,.2f}")

        # ── 52 週位置條 ───────────────────────────────────
        if stock.week52_high > stock.week52_low > 0:
            pos = calc_price_position(stock.price_usd, stock.week52_low, stock.week52_high)
            st.markdown(f"**52 週位置** &nbsp; `{pos.ascii_bar}` &nbsp; **{pos.position_pct:.1f}%**",
                        unsafe_allow_html=True)

        st.markdown("---")

        # ── 歷史 K 線圖 ───────────────────────────────────
        st.subheader("近 3 個月走勢")
        try:
            history = _get_history(ticker, "3mo")
            df = pd.DataFrame([
                {"date": b.date, "open": b.open, "high": b.high,
                 "low": b.low, "close": b.close, "volume": b.volume}
                for b in history.bars
            ])
            df["date"] = pd.to_datetime(df["date"])

            fig = go.Figure()

            # K 線
            fig.add_trace(go.Candlestick(
                x=df["date"], open=df["open"], high=df["high"],
                low=df["low"], close=df["close"],
                increasing_line_color="#00d4aa", decreasing_line_color="#f43f5e",
                increasing_fillcolor="#00d4aa", decreasing_fillcolor="#f43f5e",
                name="OHLC",
            ))

            # MA20
            df["ma20"] = df["close"].rolling(20).mean()
            fig.add_trace(go.Scatter(
                x=df["date"], y=df["ma20"], mode="lines",
                line=dict(color="#3b82f6", width=1.2, dash="dot"),
                name="MA20",
            ))

            fig.update_layout(
                paper_bgcolor="#0a0e17", plot_bgcolor="#111827",
                font=dict(family="IBM Plex Mono", color="#e2e8f0"),
                xaxis=dict(gridcolor="#1e3a5f", showgrid=True, rangeslider_visible=False),
                yaxis=dict(gridcolor="#1e3a5f", showgrid=True),
                legend=dict(bgcolor="#0a0e17", bordercolor="#1e3a5f"),
                margin=dict(l=0, r=0, t=20, b=0),
                height=380,
            )
            st.plotly_chart(fig, use_container_width=True)

            # 成交量長條
            colors = ["#00d4aa" if c >= o else "#f43f5e"
                      for c, o in zip(df["close"], df["open"])]
            vfig = go.Figure(go.Bar(
                x=df["date"], y=df["volume"], marker_color=colors,
                name="Volume",
            ))
            vfig.update_layout(
                paper_bgcolor="#0a0e17", plot_bgcolor="#111827",
                font=dict(family="IBM Plex Mono", color="#64748b"),
                xaxis=dict(gridcolor="#1e3a5f"),
                yaxis=dict(gridcolor="#1e3a5f"),
                margin=dict(l=0, r=0, t=8, b=0),
                height=100, showlegend=False,
            )
            st.plotly_chart(vfig, use_container_width=True)

        except ApiError:
            st.info("歷史資料暫時無法載入")

        st.caption(f"資料更新時間：{stock.fetched_at}")


# ============================================================
# 頁面：損益試算
# ============================================================

elif page == "💰 損益試算":
    st.title("損益試算")
    with st.form("calc_form"):
        c1, c2 = st.columns(2)
        ticker    = c1.text_input("股票代號", "AAPL").upper()
        shares    = c2.number_input("持股股數", min_value=0.00001, value=1.0, format="%.5f",step=0.00001)

        c3, c4 = st.columns(2)
        buy_price = c3.number_input("買入價 (USD)", min_value=0.01, value=185.0, step=0.5, format="%.2f")
        buy_rate  = c4.number_input("買入匯率 (TWD/USD)", min_value=0.01, value=rate_default, step=0.1, format="%.2f")

        c5, c6 = st.columns(2)
        sell_price = c5.number_input("賣出價 (USD)", min_value=0.01, value=200.0, step=0.5, format="%.2f")
        sell_rate  = c6.number_input("賣出匯率 (TWD/USD)", min_value=0.01, value=rate_default, step=0.1, format="%.2f")

        c7, c8 = st.columns(2)
        fee_rate = c7.number_input("手續費率", min_value=0.0, value=0.001425, step=0.0001, format="%.6f")
        tax_rate = c8.number_input("交易稅率", min_value=0.0, value=0.0, step=0.0001, format="%.6f")

        submitted = st.form_submit_button("開始計算")

    if submitted:
        result = calc_profit(CalcInput(
            ticker=ticker, shares=shares,
            buy_price_usd=buy_price, buy_rate=buy_rate,
            sell_price_usd=sell_price, sell_rate=sell_rate,
            fee_rate=fee_rate, tax_rate=tax_rate,
        ))

        # KPI 列
        st.markdown("---")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("買入總成本", f"${result.cost_twd:,.0f} TWD")
        c2.metric("賣出到手",   f"${result.revenue_twd:,.0f} TWD")
        delta_sign = "+" if result.profit_twd >= 0 else ""
        c3.metric("台幣損益",
                  f"{delta_sign}${result.profit_twd:,.0f} TWD",
                  f"{delta_sign}{result.profit_twd_pct:.2f}%")
        delta_sign2 = "+" if result.profit_usd >= 0 else ""
        c4.metric("美元損益",
                  f"{delta_sign2}${result.profit_usd:,.2f} USD",
                  f"{delta_sign2}{result.profit_usd_pct:.2f}%")

        # 詳細表
        st.markdown("---")
        cola, colb = st.columns(2)
        with cola:
            st.subheader("買入明細")
            st.markdown(f"""
| 項目 | 金額 |
|---|---|
| 買入金額 | `${buy_price * shares:,.2f} USD` |
| 手續費（買） | `${result.buy_fee_usd:,.2f} USD` |
| 買入匯率 | `{result.buy_rate:,.2f} TWD/USD` |
| **買入總成本** | **`${result.cost_twd:,.0f} TWD`** |
""")

        with colb:
            st.subheader("賣出明細")
            st.markdown(f"""
| 項目 | 金額 |
|---|---|
| 賣出金額 | `${sell_price * shares:,.2f} USD` |
| 手續費（賣） | `${result.sell_fee_usd:,.2f} USD` |
| 賣出匯率 | `{result.sell_rate:,.2f} TWD/USD` |
| **賣出到手** | **`${result.revenue_twd:,.0f} TWD`** |
""")

        # 匯率影響
        fx = result.fx_impact_twd
        fx_str = f"+${fx:,.0f}" if fx >= 0 else f"-${abs(fx):,.0f}"
        color = "#00d4aa" if fx >= 0 else "#f43f5e"
        st.markdown(
            f"**匯率影響**：<span style='color:{color};font-family:monospace'>{fx_str} TWD</span>"
            f"（匯率 {buy_rate:.2f} → {sell_rate:.2f}）",
            unsafe_allow_html=True,
        )

        # 損益圓餅圖
        labels = ["股票獲利", "手續費成本", "匯率影響"]
        stock_gain = result.profit_twd - fx
        fee_cost   = -(result.buy_fee_usd + result.sell_fee_usd) * sell_rate
        values     = [max(stock_gain, 0), abs(fee_cost), abs(fx)]
        fig = go.Figure(go.Pie(
            labels=labels, values=values,
            marker_colors=["#00d4aa", "#f43f5e", "#3b82f6"],
            textfont=dict(family="IBM Plex Mono"),
            hole=0.55,
        ))
        fig.update_layout(
            paper_bgcolor="#0a0e17", font=dict(color="#e2e8f0"),
            legend=dict(bgcolor="#0a0e17"),
            margin=dict(l=0, r=0, t=20, b=0), height=260,
        )
        st.plotly_chart(fig, use_container_width=True)


# ============================================================
# 頁面：損益平衡
# ============================================================

elif page == "⚖️ 損益平衡":
    st.title("損益平衡點試算")

    with st.form("be_form"):
        c1, c2 = st.columns(2)
        ticker    = c1.text_input("股票代號", "AAPL").upper()
        shares    = c2.number_input("持股股數", min_value=0.00001, value=1.0, format="%.5f", step=0.00001)

        c3, c4 = st.columns(2)
        buy_price = c3.number_input("買入價 (USD)", min_value=0.01, value=185.0, step=0.5, format="%.2f")
        buy_rate  = c4.number_input("買入匯率", min_value=0.01, value=rate_default, step=0.1, format="%.2f")

        c5, c6 = st.columns(2)
        sell_rate = c5.number_input("預期賣出匯率", min_value=0.01, value=rate_default, step=0.1, format="%.2f")
        fee_rate  = c6.number_input("手續費率", min_value=0.0, value=0.001425, step=0.0001, format="%.6f")

        submitted = st.form_submit_button("計算回本門檻")

    if submitted:
        result = calc_breakeven(BreakevenInput(
            ticker=ticker, shares=shares,
            buy_price_usd=buy_price, buy_rate=buy_rate,
            sell_rate=sell_rate, fee_rate=fee_rate,
        ))
        be = result.breakeven_price_usd
        pct = result.breakeven_pct

        st.markdown("---")
        c1, c2, c3 = st.columns(3)
        c1.metric("買入價", f"${buy_price:,.2f} USD")
        c2.metric("損益平衡點", f"${be:,.4f} USD", f"{pct:+.2f}%")
        c3.metric("手續費合計", f"${result.total_fee_usd:,.2f} USD")

        # 視覺化：從買入價到平衡點的距離
        gap = be - buy_price
        fig = go.Figure()
        fig.add_shape(type="line", x0=buy_price, x1=buy_price, y0=0, y1=1,
                      line=dict(color="#3b82f6", width=2, dash="dot"))
        fig.add_shape(type="line", x0=be, x1=be, y0=0, y1=1,
                      line=dict(color="#00d4aa", width=2))
        fig.add_annotation(x=buy_price, y=0.5, text=f"買入<br>${buy_price:.2f}",
                           font=dict(color="#3b82f6", family="IBM Plex Mono"), showarrow=False)
        fig.add_annotation(x=be, y=0.8, text=f"回本<br>${be:.4f}",
                           font=dict(color="#00d4aa", family="IBM Plex Mono"), showarrow=False)
        fig.add_annotation(x=(buy_price + be) / 2, y=0.2,
                           text=f"需漲 {pct:+.2f}%",
                           font=dict(color="#e2e8f0", family="IBM Plex Mono"), showarrow=False)
        fig.update_layout(
            paper_bgcolor="#0a0e17", plot_bgcolor="#111827",
            xaxis=dict(gridcolor="#1e3a5f"),
            yaxis=dict(visible=False),
            margin=dict(l=0, r=0, t=20, b=0),
            height=200,
        )
        st.plotly_chart(fig, use_container_width=True)


# ============================================================
# 頁面：情境比較
# ============================================================

elif page == "🎯 情境比較":
    st.title("多情境損益比較")

    with st.form("scenario_form"):
        c1, c2 = st.columns(2)
        ticker    = c1.text_input("股票代號", "AAPL").upper()
        shares    = c2.number_input("持股股數", min_value=0.00001, value=1.0, format="%.5f", step=0.00001)

        c3, c4 = st.columns(2)
        buy_price = c3.number_input("買入價 (USD)", min_value=0.01, value=185.0, step=0.5, format="%.2f")
        buy_rate  = c4.number_input("買入匯率", min_value=0.01, value=rate_default, step=0.1, format="%.2f")

        c5, c6 = st.columns(2)
        sell_rate = c5.number_input("賣出匯率", min_value=0.01, value=rate_default, step=0.1, format="%.2f")
        fee_rate  = c6.number_input("手續費率", min_value=0.0, value=0.001425, step=0.0001, format="%.6f")

        st.markdown("**賣出價情境（用逗號分隔，例如：190, 200, 210, 220）**")
        sell_prices_str = st.text_input("", value="190, 195, 200, 205, 210")
        submitted = st.form_submit_button("比較各情境")

    if submitted:
        try:
            sell_prices = [float(x.strip()) for x in sell_prices_str.split(",") if x.strip()]
        except ValueError:
            st.error("賣出價格格式有誤，請用逗號分隔數字"); st.stop()

        if len(sell_prices) < 2:
            st.error("請至少輸入 2 個賣出價格"); st.stop()

        from v3_calculator import calc_scenario
        scenario = calc_scenario(
            ticker=ticker, shares=shares,
            buy_price_usd=buy_price, buy_rate=buy_rate,
            sell_prices=sell_prices, sell_rate=sell_rate, fee_rate=fee_rate,
        )

        st.markdown("---")
        st.info(f"損益平衡點：**${scenario.breakeven_price_usd:,.4f} USD**")

        rows = []
        for r in scenario.rows:
            rows.append({
                "賣出價 (USD)": f"${r.sell_price_usd:,.2f}",
                "台幣損益":      f"{'+'if r.profit_twd>=0 else ''}${r.profit_twd:,.0f}",
                "TWD 報酬率":   f"{'+'if r.profit_twd_pct>=0 else ''}{r.profit_twd_pct:.2f}%",
                "美元損益":      f"{'+'if r.profit_usd>=0 else ''}${r.profit_usd:,.2f}",
                "USD 報酬率":   f"{'+'if r.profit_usd_pct>=0 else ''}{r.profit_usd_pct:.2f}%",
                "距回本 (USD)": f"{'+'if r.vs_breakeven_usd>=0 else ''}{r.vs_breakeven_usd:,.4f}",
            })

        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        # 台幣損益折線圖
        fig = go.Figure()
        profits = [r.profit_twd for r in scenario.rows]
        colors  = ["#00d4aa" if p >= 0 else "#f43f5e" for p in profits]
        fig.add_trace(go.Bar(
            x=sell_prices, y=profits, marker_color=colors, name="台幣損益",
        ))
        fig.add_hline(y=0, line_color="#64748b", line_dash="dot")
        fig.update_layout(
            paper_bgcolor="#0a0e17", plot_bgcolor="#111827",
            font=dict(family="IBM Plex Mono", color="#e2e8f0"),
            xaxis=dict(title="賣出價 (USD)", gridcolor="#1e3a5f"),
            yaxis=dict(title="台幣損益 (TWD)", gridcolor="#1e3a5f"),
            margin=dict(l=0, r=0, t=20, b=0), height=300,
        )
        st.plotly_chart(fig, use_container_width=True)


# ============================================================
# 頁面：持倉管理
# ============================================================

elif page == "📁 持倉管理":
    st.title("持倉紀錄管理")

    tab1, tab2 = st.tabs(["📋 查看 / 刪除", "➕ 新增紀錄"])

    with tab1:

        filter_ticker = st.text_input("篩選股票（留空顯示全部）", "").upper() or None
        records = position_list(filter_ticker)

        if not records:
            st.info("目前沒有持倉紀錄")
        else:
            # 建立 dataframe
            df = pd.DataFrame([{
                "選取": False,  # 🔥 新增 checkbox 欄
                "ID": r.id,
                "股票": r.ticker,
                "股數": f"${r.shares:,.5f}",
                "買入價(USD)": f"${r.buy_price_usd:,.6f}",
                "匯率": f"{r.buy_rate:,.2f}",
                "買入成本(TWD)": f"${r.shares * r.buy_price_usd * r.buy_rate:,.0f}",
                "備註": r.note,
                "建立時間": r.created_at[:10],
            } for r in records])

            # 🔥 用 data_editor 才能互動（dataframe 不行）
            edited_df = st.data_editor(
                df,
                use_container_width=True,
                hide_index=True,
                key="position_table"
            )
            select_all = st.checkbox("全選")
            if select_all:
                edited_df["選取"] = True

            # 刪除區
            st.markdown("---")
            if st.button("🗑️ 刪除選取項目"):
                selected_ids = edited_df[edited_df["選取"]]["ID"].tolist()
                st.write("將刪除 ID：", selected_ids)
                if not selected_ids:
                    st.warning("請先勾選要刪除的項目")
                else:
                    if st.button("確認刪除"):
                        success_count = 0
                        for _id in selected_ids:
                            if position_delete(int(_id)):
                                success_count += 1

                        st.success(f"已刪除 {success_count} 筆紀錄")
                        st.rerun()
                    

    with tab2:
        with st.form("add_position", clear_on_submit=True):
            c1, c2 = st.columns(2)
            tk = c1.text_input("股票代號", key="tk").upper()
            sh = c2.number_input("買入股數", min_value=0.00001, step=0.00001, format="%.5f",key="sh")

            c3, c4 = st.columns(2)
            bp = c3.number_input("買入價 (USD)", min_value=0.01, step=0.5, format="%.2f", key="bp")
            br = c4.number_input("買入匯率", min_value=0.01,value=rate_default, step=0.1, format="%.2f", key="br")

            note = st.text_input("備註（選填）", key="note")
            add_btn = st.form_submit_button("新增持倉紀錄")

        if add_btn:
            try:
                r = position_add(
                    ticker=tk,
                    shares=sh,
                    buy_price_usd=bp,
                    buy_rate=br,
                    note=note
                )

                st.success(f"✅ 已新增 #{r.id}：{r.ticker} {r.shares:,} 股 @ ${r.buy_price_usd:,.2f}")

                st.rerun()

            except ValueError as e:
                st.error(str(e))


# ============================================================
# 頁面：掛單建議
# ============================================================

elif page == "💡 掛單建議":
    st.title("今日掛單建議")

    c1, c2, c3 = st.columns([2, 1, 1])
    ticker = c1.text_input("股票代號", "AAPL").upper()
    period = c2.selectbox("技術指標期間", ["1mo", "3mo", "6mo", "1y"], index=1)
    go_btn = c3.button("取得建議", use_container_width=True)

    if go_btn:
        with st.spinner("載入歷史資料並計算技術指標..."):
            try:
                stock   = _get_stock(ticker)
                history = _get_history(ticker, period)
            except ApiError as e:
                st.error(str(e)); st.stop()

        closes = [b.close for b in history.bars]
        if len(closes) < 5:
            st.error(f"歷史資料不足（需 ≥5 根，目前 {len(closes)} 根）"); st.stop()

        ind     = calc_technical_indicators(ticker, stock.price_usd, closes)
        suggest = calc_suggest_orders(ind)

        # 當前價格 + 指標概覽
        st.markdown("---")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("當前股價",  f"${stock.price_usd:,.2f} USD")
        c2.metric("MA5",       f"${ind.ma5:,.2f}"  if ind.ma5  else "N/A",
                  f"{(stock.price_usd/ind.ma5-1)*100:+.1f}%" if ind.ma5 else "")
        c3.metric("MA20",      f"${ind.ma20:,.2f}" if ind.ma20 else "N/A",
                  f"{(stock.price_usd/ind.ma20-1)*100:+.1f}%" if ind.ma20 else "")
        c4.metric("MA60",      f"${ind.ma60:,.2f}" if ind.ma60 else "N/A",
                  f"{(stock.price_usd/ind.ma60-1)*100:+.1f}%" if ind.ma60 else "")

        st.markdown("---")
        col_buy, col_sell = st.columns(2)

        with col_buy:
            st.subheader("📥 買入掛單建議")
            for order in suggest.buy_orders:
                color = "#00d4aa"
                pct_s = f"{order.pct_from_current:+.1f}%"
                st.markdown(
                    f"<div style='background:#111827;border:1px solid #1e3a5f;"
                    f"border-left:3px solid {color};padding:12px;border-radius:4px;margin-bottom:8px;'>"
                    f"<b style='color:{color};font-family:monospace'>{order.label}</b>"
                    f"<span style='float:right;font-family:monospace;color:{color}'>"
                    f"${order.price_usd:,.4f} &nbsp; <b>{pct_s}</b></span><br>"
                    f"<small style='color:#64748b'>{order.reason}</small>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

        with col_sell:
            st.subheader("📤 賣出掛單建議")
            for order in suggest.sell_orders:
                color = "#f43f5e"
                pct_s = f"{order.pct_from_current:+.1f}%"
                st.markdown(
                    f"<div style='background:#111827;border:1px solid #1e3a5f;"
                    f"border-left:3px solid {color};padding:12px;border-radius:4px;margin-bottom:8px;'>"
                    f"<b style='color:{color};font-family:monospace'>{order.label}</b>"
                    f"<span style='float:right;font-family:monospace;color:{color}'>"
                    f"${order.price_usd:,.4f} &nbsp; <b>{pct_s}</b></span><br>"
                    f"<small style='color:#64748b'>{order.reason}</small>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

        # 布林通道圖
        if ind.bb_upper and len(closes) >= 20:
            st.markdown("---")
            st.subheader("布林通道走勢")
            df = pd.DataFrame([
                {"date": b.date, "close": b.close}
                for b in history.bars
            ])
            df["date"]   = pd.to_datetime(df["date"])
            df["ma20"]   = df["close"].rolling(20).mean()
            df["std20"]  = df["close"].rolling(20).std()
            df["bb_up"]  = df["ma20"] + 2 * df["std20"]
            df["bb_low"] = df["ma20"] - 2 * df["std20"]

            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=df["date"], y=df["bb_up"], mode="lines",
                line=dict(color="#3b82f6", width=1, dash="dot"), name="BB 上軌",
            ))
            fig.add_trace(go.Scatter(
                x=df["date"], y=df["bb_low"], mode="lines",
                line=dict(color="#3b82f6", width=1, dash="dot"), name="BB 下軌",
                fill="tonexty", fillcolor="rgba(59,130,246,0.07)",
            ))
            fig.add_trace(go.Scatter(
                x=df["date"], y=df["ma20"], mode="lines",
                line=dict(color="#3b82f6", width=1.5), name="MA20",
            ))
            fig.add_trace(go.Scatter(
                x=df["date"], y=df["close"], mode="lines",
                line=dict(color="#00d4aa", width=2), name="收盤價",
            ))

            # 掛單建議水平線
            for order in suggest.buy_orders:
                fig.add_hline(y=order.price_usd, line_color="#00d4aa",
                              line_dash="dot", line_width=1,
                              annotation_text=order.label,
                              annotation_font_color="#00d4aa")
            for order in suggest.sell_orders:
                fig.add_hline(y=order.price_usd, line_color="#f43f5e",
                              line_dash="dot", line_width=1,
                              annotation_text=order.label,
                              annotation_font_color="#f43f5e")

            fig.update_layout(
                paper_bgcolor="#0a0e17", plot_bgcolor="#111827",
                font=dict(family="IBM Plex Mono", color="#e2e8f0"),
                xaxis=dict(gridcolor="#1e3a5f", rangeslider_visible=False),
                yaxis=dict(gridcolor="#1e3a5f"),
                legend=dict(bgcolor="#0a0e17"),
                margin=dict(l=0, r=0, t=20, b=0), height=380,
            )
            st.plotly_chart(fig, use_container_width=True)

        st.caption("⚠️ 以上建議僅基於技術指標，不構成投資建議")


# ============================================================
# 頁面：市場風向
# ============================================================

elif page == "📰 市場風向":
    st.title("最新消息與市場風向")

    c1, c2, c3 = st.columns([2, 1, 1])
    ticker = c1.text_input("股票代號", "AAPL").upper()
    limit  = c2.slider("新聞筆數", 3, 20, 8)
    go_btn = c3.button("分析風向", use_container_width=True)

    if go_btn:
        with st.spinner("載入新聞並分析情緒..."):
            try:
                feed = _get_news(ticker, limit)
            except ApiError as e:
                st.error(str(e)); st.stop()

        scores  = [score_sentiment(i.title, i.publisher, i.published_at) for i in feed.items]
        summary = calc_sentiment_summary(ticker, scores)

        st.markdown("---")

        # 風向儀表板
        verdict_color = {
            "強多": "#00d4aa", "偏多": "#34d399", "中性": "#f59e0b",
            "偏空": "#fb923c", "強空": "#f43f5e",
        }.get(summary.verdict, "#64748b")

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("整體風向",    summary.verdict)
        c2.metric("平均分數",    f"{summary.avg_score:+.2f}")
        c3.metric("偏多新聞",    f"{summary.bullish} 則")
        c4.metric("中性新聞",    f"{summary.neutral} 則")
        c5.metric("偏空新聞",    f"{summary.bearish} 則")

        # 圓環圖
        if summary.total > 0:
            fig = go.Figure(go.Pie(
                labels=["偏多", "中性", "偏空"],
                values=[max(summary.bullish, 0.01), max(summary.neutral, 0.01), max(summary.bearish, 0.01)],
                marker_colors=["#00d4aa", "#f59e0b", "#f43f5e"],
                textfont=dict(family="IBM Plex Mono"),
                hole=0.65,
            ))
            fig.add_annotation(
                text=f"<b>{summary.verdict}</b>",
                font=dict(size=18, color=verdict_color, family="IBM Plex Mono"),
                showarrow=False,
            )
            fig.update_layout(
                paper_bgcolor="#0a0e17", font=dict(color="#e2e8f0"),
                legend=dict(bgcolor="#0a0e17"),
                margin=dict(l=0, r=0, t=10, b=0), height=220,
            )
            st.plotly_chart(fig, use_container_width=True)

        # 各則新聞
        st.markdown("---")
        st.subheader("各則新聞情緒分析")

        score_color = {
            2: "#00d4aa", 1: "#34d399", 0: "#f59e0b", -1: "#fb923c", -2: "#f43f5e"
        }
        score_label = {2: "強多", 1: "偏多", 0: "中性", -1: "偏空", -2: "強空"}

        for item in scores:
            c = score_color.get(item.score, "#64748b")
            lbl = score_label.get(item.score, "?")
            kw = "  ".join(item.matched_keywords[:4]) or "—"

            st.markdown(
                f"<div style='background:#111827;border:1px solid #1e3a5f;"
                f"border-left:4px solid {c};padding:12px 16px;border-radius:4px;margin-bottom:6px;'>"
                f"<div style='display:flex;justify-content:space-between;align-items:center'>"
                f"<span style='font-weight:600'>{item.title}</span>"
                f"<span style='font-family:monospace;color:{c};white-space:nowrap;margin-left:16px'>"
                f"[{item.score:+d}] {lbl}</span>"
                f"</div>"
                f"<div style='margin-top:6px;color:#64748b;font-size:.82rem'>"
                f"{item.publisher} · {item.published_at[:10]} &nbsp;|&nbsp; 關鍵字：<code>{kw}</code>"
                f"</div>"
                f"</div>",
                unsafe_allow_html=True,
            )

        st.caption("⚠️ 情緒評分為關鍵字統計，僅供快速瀏覽，不構成投資建議")
