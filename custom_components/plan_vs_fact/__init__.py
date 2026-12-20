import os
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .coordinator import PlanVsFactCoordinator

PLATFORMS = ["sensor"]
STATIC_URL = "/plan_vs_fact_static"

from PIL import Image, ImageDraw

def _ensure_icons(base_dir: str) -> None:
    """Генерує іконки для світлої та темної теми в папці brand/."""
    brand_dir = os.path.join(base_dir, "brand")
    os.makedirs(brand_dir, exist_ok=True)

    files = [
        ("icon.png", 256),
        ("icon@2x.png", 512),
        ("dark_icon.png", 256),
        ("dark_icon@2x.png", 512),
    ]

    for name, size in files:
        path = os.path.join(brand_dir, name)
        if os.path.exists(path):
            continue
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        pad = int(size * 0.04)
        rad = int(size * 0.22)
        draw.rounded_rectangle(
            [pad, pad, size - pad, size - pad],
            radius=rad,
            fill="#1e293b",
            outline="#334155",
            width=max(2, size // 64),
        )
        s = size / 256.0
        draw.polygon(
            [(142*s, 36*s), (66*s, 142*s), (124*s, 142*s), (110*s, 220*s), (190*s, 112*s), (132*s, 112*s)],
            fill="#eab308",
        )
        draw.polygon(
            [(142*s, 36*s), (66*s, 142*s), (124*s, 142*s), (110*s, 220*s), (128*s, 142*s)],
            fill="#4caf50",
        )
        img.save(path)

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})

    if not hass.data[DOMAIN].get("frontend_registered"):
        base_dir = os.path.dirname(__file__)
        await hass.async_add_executor_job(_ensure_icons, base_dir)
        frontend_path = os.path.join(base_dir, "frontend")
        await hass.http.async_register_static_paths([
            StaticPathConfig(STATIC_URL, frontend_path, cache_headers=False)
        ])
        add_extra_js_url(hass, f"{STATIC_URL}/plan-vs-fact-card.js?v=31")
        hass.data[DOMAIN]["frontend_registered"] = True

    coordinator = PlanVsFactCoordinator(hass, entry)
    await coordinator.async_init_storage()
    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = coordinator

    async def handle_update_settings(call):
        entity_id = call.data.get("entity_id")
        region = call.data.get("region")
        group = call.data.get("group")
        power_sensor = call.data.get("power_sensor")

        target_entry_id = None
        if entity_id:
            ent_reg = er.async_get(hass)
            ent_entry = ent_reg.async_get(entity_id)
            if ent_entry:
                target_entry_id = ent_entry.config_entry_id

        for entry_id, coord in hass.data[DOMAIN].items():
            if not isinstance(coord, PlanVsFactCoordinator):
                continue
            if target_entry_id and entry_id != target_entry_id:
                continue
            await coord.async_update_settings(region, group, power_sensor)

    if not hass.services.has_service(DOMAIN, "update_settings"):
        hass.services.async_register(DOMAIN, "update_settings", handle_update_settings)

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: PlanVsFactCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown()

        has_entries = any(isinstance(v, PlanVsFactCoordinator) for v in hass.data[DOMAIN].values())
        if not has_entries and hass.services.has_service(DOMAIN, "update_settings"):
            hass.services.async_remove(DOMAIN, "update_settings")

    return unload_ok

async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
