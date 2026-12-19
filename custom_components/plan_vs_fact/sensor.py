from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, BASE_DATA_URL, CONF_REGION, CONF_GROUP, REGIONS

async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([PlanVsFactSensor(coordinator, entry)])


class PlanVsFactSensor(CoordinatorEntity, SensorEntity):
    """Головний сенсор інтеграції з даними План vs Факт."""

    _attr_has_entity_name = True
    _attr_name = "Графік План vs Факт"
    _attr_icon = "mdi:transmission-tower"
    _attr_native_unit_of_measurement = "%"

    def __init__(self, coordinator, entry):
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_plan_vs_fact"
        self._region = entry.data[CONF_REGION]
        self._group = entry.data[CONF_GROUP]

    @property
    def native_value(self):
        """Основний стан сенсора — точність збігу графіка у відсотках."""
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get("accuracy")

    @property
    def extra_state_attributes(self):
        """Усі актуальні дані та налаштування для картки Lovelace."""
        if not self.coordinator.data:
            return {}
        return {
            "region": self.coordinator.region,
            "region_name": REGIONS.get(self.coordinator.region, self.coordinator.region),
            "available_regions": REGIONS,
            "group": self.coordinator.group,
            "power_sensor": self.coordinator.power_sensor,
            "group_name": self.coordinator.data.get("group_name"),
            "available_groups": self.coordinator.data.get("available_groups", {}),
            "attention": self.coordinator.data.get("attention"),
            "last_updated": self.coordinator.data.get("last_updated"),
            "today_date": self.coordinator.data.get("today_date"),
            "today": self.coordinator.data.get("today"),
            "fact_segments": self.coordinator.data.get("fact_segments", []),
            "history_days": self.coordinator.data.get("history_days", []),
            "tomorrow_date": self.coordinator.data.get("tomorrow_date"),
            "tomorrow_plan": self.coordinator.data.get("tomorrow_plan"),
            "data_url": BASE_DATA_URL,
        }

