# SDD v2.0 — 美股匯率損益試算工具

## 1. 專案概覽（Project Overview）

- **程式名稱**：`stockcalc`
- **版本**：v2.0
- **一句話描述（Elevator Pitch）**：在 v1.0 即時查詢與損益試算的基礎上，新增本地持倉紀錄管理、多批次加權平均成本計算、多情境損益比較，以及 52 週技術位置指示器。
- **目標使用者**：長期持有美股、習慣分批建倉的台灣個人投資者。
- **核心價值**：從「一次性試算工具」進化為「個人投資紀錄與情境分析工具」，不再需要每次手動輸入歷史買入資料。

---

## 2. CLI 介面規格（Interface Specification）

### v1.0 指令（完全保留，行為不變）

| 指令 | 說明 |
|---|---|
| `query` | 查詢美股即時股價（v2.0 新增 52 週位置指示器，原有輸出欄位不變） |
| `rate` | 查詢即時匯率（不變） |
| `calc` | 試算損益（v2.0 新增持倉模式與情境比較模式，原有參數全數保留） |
| `breakeven` | 損益平衡點試算（不變） |

### v2.0 新增指令

| 指令 | 說明 |
|---|---|
| `position add` | 新增買入持倉紀錄 |
| `position list` | 列出持倉紀錄 |
| `position delete` | 刪除持倉紀錄 |

---

### `query`（v1.0 保留 + v2.0 新增輸出行）

```
python main.py query --ticker <TICKER> [--currency TWD]
```

| 參數 | 型別 | 必填 | 說明 | 預設值 |
|---|---|---|---|---|
| `--ticker` | str | ✅ | 美股代號，如 `AAPL`、`TSLA` | — |
| `--currency` | str | ❌ | 顯示價格的幣別（`USD` 或 `TWD`） | `USD` |

**v2.0 新增輸出行**（在 52W Low 之後）：
```
52W Pos     : [────────────●─────────────]  73.2%
```

---

### `calc`（v1.0 參數全保留 + v2.0 新增 `--sell-prices`）

```
# v1.0 直接模式（完全相容）
python main.py calc --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5 --sell-price 200

# v2.0 情境比較（新增 --sell-prices，可重複）
python main.py calc --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5 \
  --sell-prices 190 --sell-prices 200 --sell-prices 210

# v2.0 持倉模式（--shares / --buy-price / --buy-rate 均不填時自動啟用）
python main.py calc --ticker AAPL --sell-price 200 --sell-rate 32.0
```

| 參數 | 型別 | 必填 | 說明 | 預設值 | v2.0 變更 |
|---|---|---|---|---|---|
| `--ticker` | str | ✅ | 美股代號 | — | 不變 |
| `--shares` | int | ❌ | 持股股數（直接模式必填） | `None` | 改為選填 |
| `--buy-price` | float | ❌ | 買入價 USD（直接模式必填） | `None` | 改為選填 |
| `--buy-rate` | float | ❌ | 買入匯率（直接模式必填） | `None` | 改為選填 |
| `--sell-price` | float | ❌ | 單一賣出價 USD | `None` | 改為選填 |
| `--sell-prices` | float | ❌ | 多個賣出價（新增，可重複傳入） | `()` | **v2.0 新增** |
| `--sell-rate` | float | ❌ | 賣出匯率 | 同買入匯率 | 不變 |
| `--fee-rate` | float | ❌ | 手續費率 | `0.001425` | 不變 |
| `--tax-rate` | float | ❌ | 交易稅率 | `0.0` | 不變 |

**模式判斷邏輯**：
1. 若 `--sell-prices` 非空 → 情境比較模式
2. 若 `--shares` + `--buy-price` + `--buy-rate` 均提供 → 直接模式（v1.0 相容）
3. 否則 → 持倉模式（讀取 storage）

---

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

## 3. 資料模型（Data Model）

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

### 資料模型

`StockInfo`、`RateInfo`、`CalcInput`、`CalcResult`、`BreakevenInput`、`BreakevenResult` 所有欄位與型別均未修改。

---

## 4. 模組架構（Module Design）

```
v2/
├── main.py          ← CLI 入口（擴充，向下相容）
├── api.py           ← 與 v1.0 完全相同（未修改）
├── calculator.py    ← v1.0 函式全保留，新增三個函式
├── display.py       ← v1.0 函式全保留，新增四個函式
├── storage.py       ← v2.0 新增：持倉 JSON CRUD
└── requirements.txt ← 與 v1.0 相同（不需新增套件）
```

### 系統架構圖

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

---

## 5. 錯誤處理規格（Error Handling）

| 情境 | 預期輸出 | 退出碼 |
|---|---|---|
| v1.0 所有原有錯誤情境 | 同 v1.0 | 同 v1.0 |
| 持倉模式但該 ticker 無紀錄 | `Error: No position records found for XXXX.` | 1 |
| `position add` 股數 ≤ 0 | `Error: --shares must be a positive integer.` | 3 |
| `position delete` ID 不存在 | `Error: Record #N not found.` | 1 |
| `calc` 未提供任何賣出價 | `Error: Provide --sell-price or --sell-prices.` | 3 |

---

## 6. 測試案例（Test Cases）

### v1.0 測試案例（全數保留，v2.0 必須通過）

| # | 輸入指令 | 預期輸出 | 通過條件 |
|---|---|---|---|
| 1 | `python main.py query --ticker AAPL` | 股價、漲跌幅、52W 高低 | stdout 含 `Ticker` 與 `Price`，退出碼 0 |
| 2 | `python main.py rate --from USD --to TWD` | `1 USD = <數字> TWD` | stdout 含 `USD` 與 `TWD`，退出碼 0 |
| 3 | `python main.py calc --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5 --sell-price 200` | 買入成本、賣出試算、台幣損益 | stdout 含 `損益結果` 且台幣損益為正，退出碼 0 |
| 4 | `python main.py breakeven --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5` | 損益平衡點（USD）與漲幅 | stdout 含 `損益平衡點`，退出碼 0 |
| 5 | `python main.py query --ticker INVALIDXXX` | `Error: Ticker "INVALIDXXX" not found...` | stderr 含 `Error`，退出碼 1 |
| 6 | `python main.py calc --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5 --sell-price 200 --sell-rate 32.0` | stdout 含 `匯率影響` 且為正 | stdout 含 `匯率影響`，退出碼 0 |
| 7 | `python main.py calc --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5 --sell-price 185` | 台幣損益為負（手續費虧損） | stdout 含 `損益結果` 且台幣損益為負，退出碼 0 |
| 8 | `python main.py query --ticker AAPL --currency TWD` | 同時含 USD 與 TWD 換算 | stdout 含 `USD` 與 `TWD`，退出碼 0 |
| 9 | `python main.py calc --shares 10 --buy-price 185 --buy-rate 31.5 --sell-price 200` | Missing `--ticker` error | stderr 含 `Missing`，退出碼 3 |
| 10 | `python main.py --help` | 列出所有指令 | stdout 含 `query`、`rate`、`calc`、`breakeven`，退出碼 0 |

### v2.0 新增測試案例

| # | 輸入指令 | 預期輸出 | 通過條件 |
|---|---|---|---|
| 11 | `python main.py position add --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5` | `已新增: [#N] AAPL ...` | stdout 含 `已新增`，退出碼 0 |
| 12 | `python main.py position list` | 表格列出所有持倉 | stdout 含 `持倉紀錄`，退出碼 0 |
| 13 | `python main.py position delete --id 1` | `已刪除紀錄 #1` | stdout 含 `已刪除`，退出碼 0 |
| 14 | `python main.py position add --ticker AAPL --shares 0 --buy-price 185 --buy-rate 31.5` | `Error: --shares must be a positive integer.` | stderr 含 `Error`，退出碼 3 |
| 15 | `python main.py calc --ticker AAPL --shares 10 --buy-price 185 --buy-rate 31.5 --sell-prices 190 --sell-prices 200 --sell-prices 210` | 三列情境比較表 | stdout 含 `情境比較` 且有 3 列，退出碼 0 |
| 16 | `python main.py query --ticker AAPL` | 輸出含 52W Pos 行與 ASCII 示意圖 | stdout 含 `52W Pos` 與 `●`，退出碼 0 |

---

## 7. 向下相容性設計（Backward Compatibility）

### 保留的 v1.0 介面

| v1.0 指令 / 參數 | v2.0 行為 | 是否相容 |
|---|---|---|
| `query --ticker --currency` | 完全相同，新增輸出行不影響既有行 | ✅ 完全相容 |
| `rate --from --to` | 完全相同 | ✅ 完全相容 |
| `calc --ticker --shares --buy-price --buy-rate --sell-price --sell-rate --fee-rate --tax-rate` | 所有 v1.0 參數保留，`--shares`/`--buy-price`/`--buy-rate` 改為選填但行為相同 | ✅ 完全相容 |
| `breakeven --ticker --shares --buy-price --buy-rate --sell-rate --fee-rate` | 完全相同 | ✅ 完全相容 |

### 破壞性變更（Breaking Changes）

> 本版本無 Breaking Changes。

`calc` 指令將 `--shares`、`--buy-price`、`--buy-rate` 從 `required=True` 改為 `required=False`，在 click 的層面是參數鬆化，不會破壞現有呼叫方式。

### 模組變更摘要

| 模組 | 變更類型 | 說明 |
|---|---|---|
| `api.py` | 無修改 | 完全複製自 v1.0 |
| `calculator.py` | 擴充（純新增） | 三個新函式，v1.0 函式一行不動 |
| `display.py` | 擴充（純新增 + 新增參數） | `print_stock_info` 新增 `price_pos` 選填參數；四個新函式 |
| `main.py` | 擴充 | `calc` 指令新增三個選項；`position` 群組為全新指令，不影響既有指令 |
| `storage.py` | 全新新增 | v1.0 無此模組 |

---

## 8. 外部相依套件

```
yfinance>=0.2.36
click>=8.1.7
requests>=2.31.0
```

> v2.0 不需要新增任何套件。JSON 儲存使用 Python 標準函式庫；`storage.py` 無外部依賴。
