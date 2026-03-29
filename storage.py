"""
storage.py — 持倉紀錄本地儲存模組（v2.0 新增）

儲存位置：~/.stockcalc/positions.json
選擇 JSON 而非 SQLite 的理由：
  - 不需要額外依賴（sqlite3 雖為內建，但 JSON 對此規模更輕量）
  - 人類可讀，用戶可直接用文字編輯器查看或備份資料
  - 資料量小（個人持倉通常不超過數百筆），不需要關聯式查詢
  - v3.0 若需要複雜查詢再遷移至 SQLite，storage.py 是唯一需要改的地方

檔案結構：
{
  "positions": [
    {
      "id": 1,
      "ticker": "AAPL",
      "shares": 10,
      "buy_price_usd": 185.0,
      "buy_rate": 31.5,
      "note": "第一批建倉",
      "created_at": "2026-03-21T10:00:00Z"
    }
  ],
  "next_id": 2
}
"""

from __future__ import annotations

import json
import datetime
from dataclasses import dataclass, field, asdict
from pathlib import Path


# ---------------------------------------------------------------------------
# 設定
# ---------------------------------------------------------------------------

STORAGE_DIR = Path.home() / ".stockcalc"
STORAGE_FILE = STORAGE_DIR / "positions.json"

_EMPTY_DB: dict = {"positions": [], "next_id": 1}


# ---------------------------------------------------------------------------
# 資料模型
# ---------------------------------------------------------------------------

@dataclass
class PositionRecord:
    """單筆買入持倉紀錄。"""
    id: int
    ticker: str
    shares: int
    buy_price_usd: float
    buy_rate: float
    note: str
    created_at: str
    metadata: dict = field(default_factory=dict)   # 保留欄位


# ---------------------------------------------------------------------------
# 內部 I/O
# ---------------------------------------------------------------------------

def _load() -> dict:
    """讀取 JSON 儲存檔，若不存在則回傳空結構。"""
    if not STORAGE_FILE.exists():
        return dict(_EMPTY_DB)
    with open(STORAGE_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    # 向前相容：若舊版本缺少 next_id，重新計算
    if "next_id" not in data:
        ids = [p["id"] for p in data.get("positions", [])]
        data["next_id"] = (max(ids) + 1) if ids else 1
    return data


def _save(data: dict) -> None:
    """將資料寫回 JSON 儲存檔。"""
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    with open(STORAGE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _to_record(raw: dict) -> PositionRecord:
    """將 dict 轉換為 PositionRecord dataclass。"""
    return PositionRecord(
        id=raw["id"],
        ticker=raw["ticker"],
        shares=raw["shares"],
        buy_price_usd=raw["buy_price_usd"],
        buy_rate=raw["buy_rate"],
        note=raw.get("note", ""),
        created_at=raw.get("created_at", ""),
        metadata=raw.get("metadata", {}),
    )


# ---------------------------------------------------------------------------
# 公開 CRUD 函式
# ---------------------------------------------------------------------------

def position_add(
    ticker: str,
    shares: int,
    buy_price_usd: float,
    buy_rate: float,
    note: str = "",
) -> PositionRecord:
    """
    新增一筆買入持倉紀錄。

    Args:
        ticker:        股票代號（大寫）
        shares:        買入股數（必須為正整數）
        buy_price_usd: 買入價（USD）
        buy_rate:      買入時 USD/TWD 匯率
        note:          備註（選填）

    Returns:
        新增後的 PositionRecord（含自動分配的 id）

    Raises:
        ValueError: 若 shares <= 0 或價格/匯率 <= 0
    """
    if shares <= 0:
        raise ValueError("--shares must be a positive integer.")
    if buy_price_usd <= 0:
        raise ValueError("--buy-price must be a positive number.")
    if buy_rate <= 0:
        raise ValueError("--buy-rate must be a positive number.")

    data = _load()
    record_dict = {
        "id": data["next_id"],
        "ticker": ticker,
        "shares": shares,
        "buy_price_usd": buy_price_usd,
        "buy_rate": buy_rate,
        "note": note,
        "created_at": _now_iso(),
        "metadata": {},
    }
    data["positions"].append(record_dict)
    data["next_id"] += 1
    _save(data)
    return _to_record(record_dict)


def position_list(ticker: str | None = None) -> list[PositionRecord]:
    """
    列出持倉紀錄。

    Args:
        ticker: 若提供，只回傳該股票的紀錄；若為 None，回傳全部。

    Returns:
        PositionRecord 列表，依 id 升冪排列。
    """
    data = _load()
    records = data.get("positions", [])
    if ticker:
        records = [r for r in records if r["ticker"] == ticker.upper()]
    return [_to_record(r) for r in records]


def position_delete(record_id: int) -> bool:
    """
    刪除指定 id 的持倉紀錄。

    Args:
        record_id: 要刪除的紀錄 id

    Returns:
        True 表示刪除成功，False 表示 id 不存在。
    """
    data = _load()
    original_count = len(data["positions"])
    data["positions"] = [p for p in data["positions"] if p["id"] != record_id]
    if len(data["positions"]) == original_count:
        return False
    _save(data)
    return True


# ---------------------------------------------------------------------------
# 工具函式
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    """回傳目前 UTC 時間的 ISO 8601 字串。"""
    return datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
