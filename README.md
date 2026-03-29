# SDD v1.0 — 美股匯率損益試算工具

## 1. 專案概覽（Project Overview）

- **程式名稱**：`stockcalc`
- **版本**：v2.0
- **一句話描述（Elevator Pitch）**：透過 CLI 即時查詢美股股價與 USD/TWD 匯率，並精確試算含手續費、匯率換算的實際損益與回本門檻。
- **目標使用者**：台灣個人投資者，習慣使用終端機、希望快速估算美股買賣損益的工程師或進階用戶。
- **核心價值**：一般券商 App 只顯示美元損益；本工具直接換算成台幣、納入手續費與匯差，讓「實際到手多少錢」一目了然。

---

## 2. CLI 介面規格（Interface Specification）

所有指令透過 `python main.py <command> [options]` 執行。

### 指令總覽

| 指令 | 說明 |
|---|---|
| `query` | 查詢美股即時股價與基本資訊 |
| `rate` | 查詢即時匯率 |
| `calc` | 試算買賣損益（含手續費與匯率） |
| `breakeven` | 計算損益平衡點（至少需漲多少 % 才回本） |
| `position add` | 新增買入持倉紀錄 |
| `position list` | 列出持倉紀錄 |
| `position delete` | 刪除持倉紀錄 |

---

### `query` — 查詢股票即時資訊

```
python main.py query --ticker <TICKER> [--currency TWD]
```

| 參數 | 型別 | 必填 | 說明 | 預設值 |
|---|---|---|---|---|
| `--ticker` | str | ✅ | 美股代號，如 `AAPL`、`TSLA` | — |
| `--currency` | str | ❌ | 顯示價格的幣別（`USD` 或 `TWD`） | `USD` |

**輸出範例：**
```
Ticker  : AAPL
Price   : $189.84 USD  ($5,994 TWD)
Change  : +1.23 (+0.65%)
52W High: $199.62
52W Low : $164.08
```

---

### `rate` — 查詢匯率

```
python main.py rate --from <CURRENCY> --to <CURRENCY>
```

| 參數 | 型別 | 必填 | 說明 | 預設值 |
|---|---|---|---|---|
| `--from` | str | ❌ | 來源幣別 | `USD` |
| `--to` | str | ❌ | 目標幣別 | `TWD` |

**輸出範例：**
```
1 USD = 31.58 TWD
Updated: 2026-03-13 10:32:00 UTC
```

---

### `calc` — 損益試算

```
python main.py calc \
  --ticker <TICKER> \
  --shares <INT> \
  --buy-price <FLOAT> \
  --buy-rate <FLOAT> \
  --sell-price <FLOAT> \
  [--sell-rate <FLOAT>] \
  [--fee-rate <FLOAT>] \
  [--tax-rate <FLOAT>]
```

| 參數 | 型別 | 必填 | 說明 | 預設值 |
|---|---|---|---|---|
| `--ticker` | str | ✅ | 美股代號 | — |
| `--shares` | int | ❌ | 持股股數（直接模式必填） | `None` |
| `--buy-price` | float | ❌ | 買入價 USD（直接模式必填） | `None` |
| `--buy-rate` | float | ❌ | 買入匯率（直接模式必填） | `None` |
| `--sell-price` | float | ❌ | 單一賣出價 USD | `None` |
| `--sell-prices` | float | ❌ | 多個賣出價（新增，可重複傳入） | `()` | 
| `--sell-rate` | float | ❌ | 賣出匯率 | 同買入匯率 |
| `--fee-rate` | float | ❌ | 手續費率 | `0.001425` |
| `--tax-rate` | float | ❌ | 交易稅率 | `0.0` |

**模式判斷邏輯**：
1. 若 `--sell-prices` 非空 → 情境比較模式
2. 若 `--shares` + `--buy-price` + `--buy-rate` 均提供 → 直接模式（v1.0 相容）
3. 否則 → 持倉模式（讀取 storage）

**輸出範例：**
```
========== 損益試算 ==========
Ticker      : AAPL
持股數      : 10 股

--- 買入成本 ---
買入價格    : $185.00 USD × 10 股
手續費（買）: $2.64 USD
買入匯率    : 31.50 TWD/USD
買入總成本  : $58,552 TWD

--- 賣出試算 ---
賣出價格    : $200.00 USD × 10 股
手續費（賣）: $2.85 USD
賣出匯率    : 31.80 TWD/USD
賣出到手    : $63,545 TWD

--- 損益結果 ---
美元損益    : +$149.51 USD  (+8.08%)
台幣損益    : +$4,993 TWD   (+8.53%)
匯率影響    : +$300 TWD（匯率由 31.50 → 31.80）
==============================
```

### `position add`（v2.0 新增）

```
python main.py position add \
  --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5 [--note "第一批"]
```

| 參數 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `--ticker` | str | ✅ | 美股代號 |
| `--shares` | int | ✅ | 買入股數 |
| `--buy-price` | float | ✅ | 買入價（USD） |
| `--buy-rate` | float | ✅ | 買入時 USD/TWD 匯率 |
| `--note` | str | ❌ | 備註 |

**輸出範例**：
```
已新增: [#1] AAPL  10 股 @ $185.00 USD  匯率 31.50  [第一批]
```

---

### `position list`（v2.0 新增）

```
python main.py position list [--ticker AAPL]
```

| 參數 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `--ticker` | str | ❌ | 篩選股票（不填顯示全部） |

**輸出範例**：
```
======================================
 持倉紀錄
======================================
  ID  Ticker    股數    買入價(USD)      匯率  備註
----  --------  ------  ----------  --------  -----
   1  AAPL          10     $185.00     31.50  第一批
   2  AAPL           5     $192.00     31.80  逢低加碼
======================================
共 2 筆
```

---

### `position delete`（v2.0 新增）

```
python main.py position delete --id 1
```

| 參數 | 型別 | 必填 | 說明 |
|---|---|---|---|
| `--id` | int | ✅ | 要刪除的紀錄 ID |

---


---

### `breakeven` — 損益平衡點試算

```
python main.py breakeven \
  --ticker <TICKER> \
  --shares <INT> \
  --buy-price <FLOAT> \
  --buy-rate <FLOAT> \
  [--sell-rate <FLOAT>] \
  [--fee-rate <FLOAT>]
```

| 參數 | 型別 | 必填 | 說明 | 預設值 |
|---|---|---|---|---|
| `--ticker` | str | ✅ | 美股代號 | — |
| `--shares` | int | ✅ | 持股股數 | — |
| `--buy-price` | float | ✅ | 買入價（USD） | — |
| `--buy-rate` | float | ✅ | 買入時 USD/TWD 匯率 | — |
| `--sell-rate` | float | ❌ | 預期賣出匯率 | 同 `--buy-rate` |
| `--fee-rate` | float | ❌ | 手續費率 | `0.001425` |

**輸出範例：**
```
========== 損益平衡分析 ==========
Ticker          : AAPL
買入價          : $185.00 USD
損益平衡點      : $185.53 USD（+0.29%）
考量因素        : 手續費（買+賣）= $5.27 USD，匯率無變動
==================================
```

---

## 3. 資料模型（Data Model）

### `StockInfo` — 股票即時資訊

| 欄位 | 型別 | 說明 | 必填 |
|---|---|---|---|
| `ticker` | str | 股票代號 | ✅ |
| `price_usd` | float | 即時股價（USD） | ✅ |
| `change` | float | 當日漲跌（USD） | ✅ |
| `change_pct` | float | 當日漲跌幅（%） | ✅ |
| `week52_high` | float | 52 週最高價 | ✅ |
| `week52_low` | float | 52 週最低價 | ✅ |
| `fetched_at` | str | 資料擷取時間（ISO 8601） | ✅ |
| `metadata` | dict | 保留欄位，供未來版本擴充使用 | ❌ |

### `RateInfo` — 匯率資訊

| 欄位 | 型別 | 說明 | 必填 |
|---|---|---|---|
| `from_currency` | str | 來源幣別 | ✅ |
| `to_currency` | str | 目標幣別 | ✅ |
| `rate` | float | 匯率數值 | ✅ |
| `updated_at` | str | 資料更新時間（ISO 8601） | ✅ |
| `metadata` | dict | 保留欄位，供未來版本擴充使用 | ❌ |

### `CalcResult` — 損益計算結果

| 欄位 | 型別 | 說明 | 必填 |
|---|---|---|---|
| `ticker` | str | 股票代號 | ✅ |
| `shares` | int | 股數 | ✅ |
| `buy_price_usd` | float | 買入價（USD） | ✅ |
| `buy_rate` | float | 買入匯率 | ✅ |
| `sell_price_usd` | float | 賣出價（USD） | ✅ |
| `sell_rate` | float | 賣出匯率 | ✅ |
| `fee_rate` | float | 手續費率 | ✅ |
| `tax_rate` | float | 交易稅率 | ✅ |
| `cost_twd` | float | 買入總成本（TWD） | ✅ |
| `revenue_twd` | float | 賣出到手（TWD） | ✅ |
| `profit_usd` | float | 美元損益 | ✅ |
| `profit_twd` | float | 台幣損益 | ✅ |
| `fx_impact_twd` | float | 匯率變動影響（TWD） | ✅ |
| `metadata` | dict | 保留欄位，供未來版本擴充使用 | ❌ |

### 新增：`PositionRecord`（storage.py）

| 欄位 | 型別 | 說明 | 必填 |
|---|---|---|---|
| `id` | int | 唯一識別碼，自動遞增 | ✅ |
| `ticker` | str | 股票代號（大寫） | ✅ |
| `shares` | int | 買入股數 | ✅ |
| `buy_price_usd` | float | 買入價（USD） | ✅ |
| `buy_rate` | float | 買入時 USD/TWD 匯率 | ✅ |
| `note` | str | 備註 | ❌ |
| `created_at` | str | 建立時間（ISO 8601 UTC） | ✅ |
| `metadata` | dict | 保留欄位 | ❌ |

### 新增：`WeightedAvgResult`（calculator.py）

| 欄位 | 型別 | 說明 |
|---|---|---|
| `ticker` | str | 股票代號 |
| `total_shares` | int | 合計股數 |
| `avg_buy_price_usd` | float | 加權平均買入價（USD） |
| `avg_buy_rate` | float | 加權平均買入匯率 |
| `total_cost_twd` | float | 買入總成本含手續費（TWD） |
| `lots` | list[LotInfo] | 各批次原始資料 |

### 新增：`ScenarioResult` + `ScenarioRow`（calculator.py）

| 欄位 | 型別 | 說明 |
|---|---|---|
| `breakeven_price_usd` | float | 損益平衡點價格 |
| `rows` | list[ScenarioRow] | 各情境結果 |

每個 `ScenarioRow` 包含：`sell_price_usd`、`profit_usd`、`profit_usd_pct`、`profit_twd`、`profit_twd_pct`、`vs_breakeven_usd`。

### 新增：`PricePositionResult`（calculator.py）

| 欄位 | 型別 | 說明 |
|---|---|---|
| `position_pct` | float | 0.0 ～ 100.0 |
| `ascii_bar` | str | 28 字元寬的 ASCII 示意圖 |

---

## 4. 模組架構（Module Design）

```
v1/
├── main.py          ← CLI 入口（click 指令定義）
├── api.py           ← 外部 API 呼叫（yfinance + 匯率）
├── calculator.py    ← 純計算邏輯（無 I/O，易於測試）
├── display.py       ← 輸出格式化
├── storage.py       ← 持倉 JSON CRUD
└── requirements.txt ← 需求套件
```

### 模組依賴關係

```mermaid
graph TD
    A[main.py / CLI Entry v2.0] --> B[api.py]
    A --> C[calculator.py]
    A --> D[display.py]
    A --> S[storage.py]

    B --> E[yfinance]
    B --> F[requests]

    C --> G[v1.0 functions: calc_profit, calc_breakeven]
    C --> H[v2.0 functions: calc_weighted_avg, calc_scenario, calc_price_position]

    D --> I[v1.0 functions: print_stock_info, print_calc_result, ...]
    D --> J[v2.0 functions: print_position_list, print_scenario_result, ...]

    S --> K[~/.stockcalc/positions.json]
```

### 核心流程圖：`calc` 持倉模式

```mermaid
sequenceDiagram
    participant User
    participant CLI as main.py
    participant Store as storage.py
    participant Calc as calculator.py
    participant Disp as display.py

    User->>CLI: calc --ticker AAPL --sell-price 200
    CLI->>Store: position_list("AAPL")
    Store-->>CLI: [PositionRecord × N]
    CLI->>Calc: calc_weighted_avg(ticker, lots)
    Calc-->>CLI: WeightedAvgResult
    CLI->>Disp: print_weighted_avg(wa)
    CLI->>Calc: calc_profit(CalcInput with avg_price, avg_rate)
    Calc-->>CLI: CalcResult
    CLI->>Disp: print_calc_result(result)
    Disp-->>User: 輸出加權平均摘要 + 損益試算
```

### 各模組職責說明

| 模組 | 職責 | 對外依賴 |
|---|---|---|
| `main.py` | 解析 CLI 指令、串接各模組 | click |
| `api.py` | 呼叫 yfinance 取得股價；呼叫匯率 API 取得即時匯率 | yfinance, requests |
| `calculator.py` | 計算買入成本、賣出收益、損益、匯率影響；回傳 `CalcResult` dataclass | 無外部依賴 |
| `display.py` | 將 dataclass 格式化為對齊的 CLI 表格輸出 | click |

> **設計原則**：`calculator.py` 刻意設計為**純函式**（無 API 呼叫、無副作用），使 v2.0 可輕易替換底層儲存層或加入快取，而不需修改計算邏輯。

---

## 5. 錯誤處理規格（Error Handling）

| 情境 | 預期輸出 | 退出碼 |
|---|---|---|
| 無效股票代號（API 回傳空值） | `Error: Ticker "XXXX" not found or market data unavailable.` | 1 |
| 不支援的幣別組合 | `Error: Currency pair "XXX/YYY" is not supported.` | 1 |
| 網路連線失敗 | `Error: Failed to fetch data. Please check your network connection.` | 2 |
| API 回應超時（> 10s） | `Error: Request timed out after 10 seconds.` | 2 |
| 必填參數缺失 | `Error: Missing required option "--<param>". Use --help for usage.` | 3 |
| 數值參數輸入非數字 | `Error: Invalid value for "--<param>": expected a number.` | 3 |
| 股數 ≤ 0 | `Error: --shares must be a positive integer.` | 3 |
| 手續費率超出合理範圍（> 0.05） | `Warning: --fee-rate <value> seems unusually high. Proceeding anyway.` | 0（警告，不中止） |
| 持倉模式但該 ticker 無紀錄 | `Error: No position records found for XXXX.` | 1 |
| `position add` 股數 ≤ 0 | `Error: --shares must be a positive integer.` | 3 |
| `position delete` ID 不存在 | `Error: Record #N not found.` | 1 |
| `calc` 未提供任何賣出價 | `Error: Provide --sell-price or --sell-prices.` | 3 |

---

## 6. 測試案例（Test Cases）

| # | 輸入指令 | 預期輸出 | 通過條件 |
|---|---|---|---|
| 1 | `python main.py query --ticker AAPL` | 顯示 AAPL 股價、漲跌幅、52 週高低點 | stdout 含 `Ticker` 與 `Price`，退出碼 0 |
| 2 | `python main.py rate --from USD --to TWD` | 顯示 `1 USD = <數字> TWD` | stdout 含 `USD` 與 `TWD`，退出碼 0 |
| 3 | `python main.py calc --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5 --sell-price 200` | 顯示買入成本、賣出試算、台幣損益 | stdout 含 `損益結果` 且台幣損益為正數，退出碼 0 |
| 4 | `python main.py breakeven --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5` | 顯示損益平衡點價格（USD）與需漲幅度（%） | stdout 含 `損益平衡點`，退出碼 0 |
| 5 | `python main.py query --ticker INVALIDXXX` | `Error: Ticker "INVALIDXXX" not found...` | stderr 含 `Error`，退出碼 1 |
| 6 | `python main.py calc --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5 --sell-price 200 --sell-rate 32.0` | 台幣損益高於無匯率變動版本，且 stdout 含 `匯率影響` | stdout 含 `匯率影響` 且數值為正，退出碼 0 |
| 7 | `python main.py calc --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5 --sell-price 185` | 台幣損益為負（手續費造成虧損） | stdout 含 `損益結果` 且台幣損益為負數，退出碼 0 |
| 8 | `python main.py query --ticker AAPL --currency TWD` | 除 USD 外，另外顯示 TWD 換算價格 | stdout 同時含 `USD` 與 `TWD`，退出碼 0 |
| 9 | `python main.py calc --shares 10 --buy-price 185 --buy-rate 31.5 --sell-price 200` | `Error: Missing required option "--ticker"` | stderr 含 `Missing`，退出碼 3 |
| 10 | `python main.py --help` | 顯示所有可用指令清單 | stdout 含 `query`、`rate`、`calc`、`breakeven`，退出碼 0 |
| 11 | `python main.py position add --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5` | `已新增: [#N] AAPL ...` | stdout 含 `已新增`，退出碼 0 |
| 12 | `python main.py position list` | 表格列出所有持倉 | stdout 含 `持倉紀錄`，退出碼 0 |
| 13 | `python main.py position delete --id 1` | `已刪除紀錄 #1` | stdout 含 `已刪除`，退出碼 0 |
| 14 | `python main.py position add --ticker AAPL --shares 0 --buy-price 185 --buy-rate 31.5` | `Error: --shares must be a positive integer.` | stderr 含 `Error`，退出碼 3 |
| 15 | `python main.py calc --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5 --sell-prices 190 --sell-prices 200 --sell-prices 210` | 三列情境比較表 | stdout 含 `情境比較` 且有 3 列，退出碼 0 |
| 16 | `python main.py query --ticker AAPL` | 輸出含 52W Pos 行與 ASCII 示意圖 | stdout 含 `52W Pos` 與 `●`，退出碼 0 |

---

## 7. 外部相依套件

```
yfinance>=0.2.36
click>=8.1.7
requests>=2.31.0
```

> **匯率 API 說明**：優先使用 `yfinance` 的外匯行情（`TWD=X`）以減少外部依賴；若該資料源不穩定，備援改用 `exchangerate-api.com` 免費端點。匯率來源在 `api.py` 中以常數 `RATE_SOURCE` 控制，方便 v2.0 替換。
