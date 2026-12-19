from datetime import datetime


def parse_plan_slots(raw_data: dict, group_id: str, target_date: datetime) -> list[str] | None:
    """Перетворює погодинний графік (1..24) у 48 півгодинних слотів: 'on', 'off', 'maybe'."""
    fact_data = raw_data.get("fact", {}).get("data", {})
    day_start = target_date.replace(hour=0, minute=0, second=0, microsecond=0)
    target_ts = int(day_start.timestamp())

    matched_day = None
    for ts_str, groups in fact_data.items():
        if abs(int(ts_str) - target_ts) <= 3600:
            matched_day = groups.get(group_id)
            break

    if not matched_day:
        return None

    slots = []
    for hour in range(1, 25):
        status = matched_day.get(str(hour), "yes")
        if status == "yes":
            slots.extend(["on", "on"])
        elif status == "no":
            slots.extend(["off", "off"])
        elif status == "first":
            slots.extend(["off", "on"])
        elif status == "second":
            slots.extend(["on", "off"])
        elif status == "mfirst":
            slots.extend(["maybe", "on"])
        elif status == "msecond":
            slots.extend(["on", "maybe"])
        else:
            slots.extend(["maybe", "maybe"])
    return slots


def build_segments_from_tl(raw_tl: list[dict], end_limit: int) -> list[dict]:
    """Формує масив відрізків для суцільної хвилинної шкали Факту."""
    segs = []
    if not raw_tl:
        if end_limit > 0:
            segs.append({"from": 0, "to": end_limit, "state": "unknown"})
    else:
        if raw_tl[0]["m"] > 0:
            segs.append({"from": 0, "to": raw_tl[0]["m"], "state": "unknown"})
        for i, item in enumerate(raw_tl):
            end_m = raw_tl[i + 1]["m"] if i + 1 < len(raw_tl) else end_limit
            if end_m > item["m"]:
                segs.append({"from": item["m"], "to": end_m, "state": item["s"]})

    if end_limit < 1440:
        segs.append({"from": end_limit, "to": 1440, "state": "future"})
    return segs


def build_today_comparison(now: datetime, plan_today: list[str] | None, today_slots: dict) -> tuple[list[dict], int]:
    """Формує 48 півгодинних слотів на сьогодні та рахує відсоток збігу графіка."""
    curr_slot_idx = now.hour * 2 + (1 if now.minute >= 30 else 0)
    comparison = []
    matched = 0
    evaluated = 0

    for idx in range(48):
        h, m = divmod(idx * 30, 60)
        p_val = plan_today[idx] if plan_today else "unknown"

        if idx > curr_slot_idx:
            f_val = "future"
        else:
            s_info = today_slots.get(str(idx))
            if not s_info or s_info["total_sec"] < 60:
                f_val = "unknown"
            else:
                ratio = s_info["on_sec"] / s_info["total_sec"]
                if ratio >= 0.85:
                    f_val = "on"
                elif ratio <= 0.15:
                    f_val = "off"
                else:
                    f_val = "partial"

        if idx < curr_slot_idx and p_val in ("on", "off") and f_val in ("on", "off"):
            evaluated += 1
            if p_val == f_val:
                matched += 1

        comparison.append({
            "slot": idx,
            "time": f"{h:02d}:{m:02d}",
            "plan": p_val,
            "fact": f_val,
        })

    accuracy = round((matched / evaluated) * 100) if evaluated > 0 else 100
    return comparison, accuracy
