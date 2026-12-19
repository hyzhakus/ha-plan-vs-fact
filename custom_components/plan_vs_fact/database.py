import json
import os
import sqlite3
from datetime import datetime, timedelta
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

STORAGE_VERSION = 1


class PlanVsFactDatabase:
    """Клас для надійного зберігання історії Плану та Факту в SQLite."""

    def __init__(self, hass: HomeAssistant, entry_id: str):
        self.hass = hass
        self.entry_id = entry_id
        self.db_path = hass.config.path(".storage", "plan_vs_fact.db")
        self._legacy_store = Store(hass, STORAGE_VERSION, f"plan_vs_fact_{entry_id}")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db_sync(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_records (
                    entry_id TEXT NOT NULL,
                    date_str TEXT NOT NULL,
                    slots_json TEXT DEFAULT '{}',
                    timeline_json TEXT DEFAULT '[]',
                    plan_json TEXT DEFAULT '[]',
                    PRIMARY KEY (entry_id, date_str)
                )
            """)

    async def async_init(self):
        """Ініціалізація таблиці та одноразова міграція зі старого JSON-сховища."""
        await self.hass.async_add_executor_job(self._init_db_sync)

        saved = await self._legacy_store.async_load()
        if saved and isinstance(saved, dict):
            history = saved.get("history", saved) if "history" in saved else saved
            timeline = saved.get("timeline", {})
            plan_hist = saved.get("plan_history", {})

            all_dates = set(history.keys()) | set(timeline.keys()) | set(plan_hist.keys())
            for d_str in sorted(all_dates):
                if len(d_str) == 10 and d_str[4] == "-":
                    await self.async_save_day(
                        d_str,
                        slots=history.get(d_str),
                        timeline=timeline.get(d_str),
                        plan=plan_hist.get(d_str),
                    )
            await self._legacy_store.async_remove()

    def _get_day_sync(self, date_str: str) -> dict:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT slots_json, timeline_json, plan_json FROM daily_records WHERE entry_id = ? AND date_str = ?",
                (self.entry_id, date_str),
            ).fetchone()
            if not row:
                return {"slots": {}, "timeline": [], "plan": []}
            return {
                "slots": json.loads(row["slots_json"] or "{}"),
                "timeline": json.loads(row["timeline_json"] or "[]"),
                "plan": json.loads(row["plan_json"] or "[]"),
            }

    async def async_get_day(self, date_str: str) -> dict:
        return await self.hass.async_add_executor_job(self._get_day_sync, date_str)

    def _save_day_sync(self, date_str: str, slots=None, timeline=None, plan=None):
        curr = self._get_day_sync(date_str)
        new_slots = json.dumps(slots if slots is not None else curr["slots"], ensure_ascii=False)
        new_tl = json.dumps(timeline if timeline is not None else curr["timeline"], ensure_ascii=False)
        new_plan = json.dumps(plan if plan is not None else curr["plan"], ensure_ascii=False)

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO daily_records (entry_id, date_str, slots_json, timeline_json, plan_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(entry_id, date_str) DO UPDATE SET
                    slots_json = excluded.slots_json,
                    timeline_json = excluded.timeline_json,
                    plan_json = excluded.plan_json
                """,
                (self.entry_id, date_str, new_slots, new_tl, new_plan),
            )

    async def async_save_day(self, date_str: str, slots=None, timeline=None, plan=None):
        await self.hass.async_add_executor_job(self._save_day_sync, date_str, slots, timeline, plan)

    def _get_recent_days_sync(self, today_str: str, limit: int = 6) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT date_str, slots_json, timeline_json, plan_json
                FROM daily_records
                WHERE entry_id = ? AND date_str < ?
                ORDER BY date_str DESC
                LIMIT ?
                """,
                (self.entry_id, today_str, limit),
            ).fetchall()
            res = []
            for r in rows:
                res.append({
                    "date": r["date_str"],
                    "slots": json.loads(r["slots_json"] or "{}"),
                    "timeline": json.loads(r["timeline_json"] or "[]"),
                    "plan": json.loads(r["plan_json"] or "[]"),
                })
            return res

    async def async_get_recent_days(self, today_str: str, limit: int = 6) -> list[dict]:
        return await self.hass.async_add_executor_job(self._get_recent_days_sync, today_str, limit)
