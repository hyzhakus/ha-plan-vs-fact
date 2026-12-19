import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import logging

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, BASE_DATA_URL, CONF_REGION, CONF_GROUP, CONF_POWER_SENSOR, CONF_ON_STATE
from .database import PlanVsFactDatabase
from .parser import parse_plan_slots, build_segments_from_tl, build_today_comparison

_LOGGER = logging.getLogger(__name__)


class PlanVsFactCoordinator(DataUpdateCoordinator):
    """Координатор для завантаження графіка та запису факту у SQLite."""

    def _kyiv_now(self) -> datetime:
        """Завжди повертає точний локальний час України (UTC+2 / UTC+3)."""
        return dt_util.now(ZoneInfo("Europe/Kyiv"))

    def __init__(self, hass: HomeAssistant, entry):
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(minutes=5))
        self.entry = entry
        cfg = {**entry.data, **entry.options}
        self.region = cfg[CONF_REGION]
        self.group = cfg[CONF_GROUP]
        self.power_sensor = cfg[CONF_POWER_SENSOR]
        self.on_state = cfg.get(CONF_ON_STATE, "on")

        self.db = PlanVsFactDatabase(hass, entry.entry_id)
        self._active_date = self._kyiv_now().strftime("%Y-%m-%d")
        self.today_slots = {}
        self.today_timeline = []
        self.today_plan = []

        self._last_check = self._kyiv_now()
        self._unsub_state = None
        self._unsub_timer = None

    async def async_init_storage(self):
        await self.db.async_init()
        self._active_date = self._kyiv_now().strftime("%Y-%m-%d")
        day_data = await self.db.async_get_day(self._active_date)
        self.today_slots = day_data["slots"]
        self.today_timeline = day_data["timeline"]
        self.today_plan = day_data["plan"]

        self._last_check = self._kyiv_now()
        self._unsub_state = async_track_state_change_event(self.hass, [self.power_sensor], self._handle_state_change)
        self._unsub_timer = async_track_time_interval(self.hass, self._handle_minute_tick, timedelta(minutes=1))
        self.hass.async_create_task(self.async_request_refresh())

    async def async_shutdown(self):
        if self._unsub_state:
            self._unsub_state()
        if self._unsub_timer:
            self._unsub_timer()
        await self.db.async_save_day(self._active_date, slots=self.today_slots, timeline=self.today_timeline, plan=self.today_plan)

    async def async_update_settings(self, region: str | None, group: str | None, power_sensor: str | None):
        new_data = dict(self.entry.data)
        if region:
            new_data[CONF_REGION] = region
            self.region = region
        if group:
            new_data[CONF_GROUP] = group
            self.group = group
        if power_sensor:
            new_data[CONF_POWER_SENSOR] = power_sensor
            self.power_sensor = power_sensor
            if self._unsub_state:
                self._unsub_state()
            self._unsub_state = async_track_state_change_event(self.hass, [self.power_sensor], self._handle_state_change)

        self.hass.config_entries.async_update_entry(self.entry, data=new_data)
        await self.async_request_refresh()

    def _check_day_rollover(self, now: datetime):
        date_str = now.strftime("%Y-%m-%d")
        if date_str != self._active_date:
            self.hass.async_create_task(
                self.db.async_save_day(self._active_date, slots=dict(self.today_slots), timeline=list(self.today_timeline), plan=list(self.today_plan))
            )
            self._active_date = date_str
            self.today_slots = {}
            self.today_timeline = []
            self.today_plan = []

    def _is_power_on(self, state_obj) -> bool:
        if state_obj is None or state_obj.state in ("unknown", "unavailable"):
            return False
        val, cond = state_obj.state, str(self.on_state).strip()
        if cond.startswith(">") or cond.startswith("<"):
            try:
                return float(val) > float(cond[1:].strip()) if cond.startswith(">") else float(val) < float(cond[1:].strip())
            except ValueError:
                return False
        return val.lower() == cond.lower()

    def _record_elapsed(self, now: datetime, was_on: bool):
        self._check_day_rollover(now)
        elapsed = (now - self._last_check).total_seconds()
        self._last_check = now
        if elapsed <= 0 or elapsed > 3600:
            return
        slot_idx = str(now.hour * 2 + (1 if now.minute >= 30 else 0))
        slot_data = self.today_slots.setdefault(slot_idx, {"on_sec": 0, "total_sec": 0})
        slot_data["total_sec"] = min(1800, slot_data["total_sec"] + int(elapsed))
        if was_on:
            slot_data["on_sec"] = min(1800, slot_data["on_sec"] + int(elapsed))

    def _record_timeline_point(self, now: datetime, state_str: str):
        self._check_day_rollover(now)
        curr_min = now.hour * 60 + now.minute
        if not self.today_timeline:
            self.today_timeline.append({"m": curr_min, "s": state_str})
        elif self.today_timeline[-1]["s"] != state_str:
            if self.today_timeline[-1]["m"] == curr_min:
                self.today_timeline[-1]["s"] = state_str
            else:
                self.today_timeline.append({"m": curr_min, "s": state_str})

    def _push_live_timeline(self, now: datetime):
        if self.data:
            new_data = dict(self.data)
            new_data["fact_segments"] = build_segments_from_tl(self.today_timeline, now.hour * 60 + now.minute)
            self.async_set_updated_data(new_data)

    @callback
    def _handle_state_change(self, event):
        now = self._kyiv_now()
        self._record_elapsed(now, self._is_power_on(event.data.get("old_state")))
        self._record_timeline_point(now, "on" if self._is_power_on(event.data.get("new_state")) else "off")
        self._push_live_timeline(now)
        self.hass.async_create_task(self.db.async_save_day(self._active_date, slots=self.today_slots, timeline=self.today_timeline))

    @callback
    def _handle_minute_tick(self, _now):
        now = self._kyiv_now()
        is_on = self._is_power_on(self.hass.states.get(self.power_sensor))
        self._record_elapsed(now, is_on)
        self._record_timeline_point(now, "on" if is_on else "off")

        if now.minute % 5 == 0:
            self.hass.async_create_task(
                self.db.async_save_day(self._active_date, slots=self.today_slots, timeline=self.today_timeline)
            )

        # Кожні 3 хвилини примусово запитуємо свіжий графік Плану з GitHub
        if now.minute % 3 == 0:
            self.hass.async_create_task(self.async_request_refresh())
        else:
            self._push_live_timeline(now)

    async def _async_update_data(self):
        """Завантаження JSON з GitHub, оновлення SQLite та формування даних картки."""
        now = self._kyiv_now()
        self._check_day_rollover(now)
        today_str = now.strftime("%Y-%m-%d")
        tomorrow = now + timedelta(days=1)
        tomorrow_str = tomorrow.strftime("%Y-%m-%d")

        url = f"{BASE_DATA_URL.format(region=self.region)}?t={int(now.timestamp())}"
        headers = {"Cache-Control": "no-cache", "Pragma": "no-cache"}
        session = async_get_clientsession(self.hass)

        raw, last_err = None, None
        for attempt in range(3):
            try:
                async with session.get(url, headers=headers, timeout=20) as resp:
                    if resp.status == 200:
                        raw = await resp.json(content_type=None)
                        break
                    last_err = f"HTTP {resp.status}"
            except Exception as err:
                last_err = str(err)
            if attempt < 2:
                await asyncio.sleep(2)

        if raw is None:
            raise UpdateFailed(f"Не вдалося завантажити графік після 3 спроб: {last_err}")

        plan_today = parse_plan_slots(raw, self.group, now)
        plan_tomorrow = parse_plan_slots(raw, self.group, tomorrow)

        if plan_today:
            self.today_plan = plan_today
            await self.db.async_save_day(today_str, slots=self.today_slots, timeline=self.today_timeline, plan=self.today_plan)
        if plan_tomorrow:
            await self.db.async_save_day(tomorrow_str, plan=plan_tomorrow)

        comparison_today, accuracy = build_today_comparison(now, plan_today, self.today_slots)
        fact_segments = build_segments_from_tl(self.today_timeline, now.hour * 60 + now.minute)

        recent_rows = await self.db.async_get_recent_days(today_str, limit=6)
        history_days = [
            {
                "date": r["date"],
                "weekday": datetime.strptime(r["date"], "%Y-%m-%d").weekday(),
                "plan": r["plan"] if r["plan"] else ["unknown"] * 48,
                "fact_segments": build_segments_from_tl(r["timeline"], 1440),
            }
            for r in recent_rows
        ]

        raw_attention = (raw.get("attention") or {}).get("text") or ""
        ignore_phrases = (
            "технічні роботи",
            "деякі сервіси тимчасово недоступні",
            "чат-боті Viber або Telegram",
        )
        if any(phrase in raw_attention.lower() for phrase in ignore_phrases):
            clean_attention = ""
        else:
            clean_attention = raw_attention.strip()

        return {
            "last_updated": raw.get("lastUpdated"),
            "group_name": raw.get("preset", {}).get("sch_names", {}).get(self.group, self.group),
            "available_groups": raw.get("preset", {}).get("sch_names", {}),
            "attention": clean_attention,
            "accuracy": accuracy,
            "today_date": today_str,
            "today": comparison_today,
            "fact_segments": fact_segments,
            "history_days": history_days,
            "tomorrow_date": tomorrow_str,
            "tomorrow_plan": plan_tomorrow,
        }
