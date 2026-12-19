import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    DOMAIN,
    BASE_DATA_URL,
    REGIONS,
    CONF_REGION,
    CONF_GROUP,
    CONF_POWER_SENSOR,
    CONF_ON_STATE,
)

class PlanVsFactConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self):
        self._region = None
        self._groups = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return PlanVsFactOptionsFlow(config_entry)

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            self._region = user_input[CONF_REGION]
            session = async_get_clientsession(self.hass)
            url = BASE_DATA_URL.format(region=self._region)
            try:
                async with session.get(url, timeout=10) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        self._groups = data.get("preset", {}).get("sch_names", {})
                        if self._groups:
                            return await self.async_step_details()
                        errors["base"] = "no_groups"
                    else:
                        errors["base"] = "cannot_connect"
            except Exception:
                errors["base"] = "cannot_connect"

        schema = vol.Schema({
            vol.Required(CONF_REGION, default="kyiv-region"): vol.In(REGIONS)
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_details(self, user_input=None):
        if user_input is not None:
            group_id = user_input[CONF_GROUP]
            group_name = self._groups.get(group_id, group_id)
            title = f"{REGIONS[self._region]} ({group_name})"
            data = {
                CONF_REGION: self._region,
                CONF_GROUP: group_id,
                CONF_POWER_SENSOR: user_input[CONF_POWER_SENSOR],
                CONF_ON_STATE: user_input.get(CONF_ON_STATE, "on"),
            }
            return self.async_create_entry(title=title, data=data)

        schema = vol.Schema({
            vol.Required(CONF_GROUP): vol.In(self._groups),
            vol.Required(CONF_POWER_SENSOR): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["binary_sensor", "sensor", "switch", "device_tracker"])
            ),
            vol.Optional(CONF_ON_STATE, default="on"): str,
        })
        return self.async_show_form(step_id="details", data_schema=schema)


class PlanVsFactOptionsFlow(config_entries.OptionsFlow):
    """Вікно зміни налаштувань без видалення інтеграції."""

    def __init__(self, config_entry):
        self.config_entry = config_entry

    async def async_step_init(self, user_input=None):
        curr_data = {**self.config_entry.data, **self.config_entry.options}
        region = curr_data.get(CONF_REGION, "kyiv-region")

        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        # Завантажуємо актуальний список черг для обраного регіону
        groups = {curr_data.get(CONF_GROUP): curr_data.get(CONF_GROUP)}
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(BASE_DATA_URL.format(region=region), timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    fetched = data.get("preset", {}).get("sch_names", {})
                    if fetched:
                        groups = fetched
        except Exception:
            pass

        schema = vol.Schema({
            vol.Required(CONF_GROUP, default=curr_data.get(CONF_GROUP)): vol.In(groups),
            vol.Required(CONF_POWER_SENSOR, default=curr_data.get(CONF_POWER_SENSOR)): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["binary_sensor", "sensor", "switch", "device_tracker"])
            ),
            vol.Optional(CONF_ON_STATE, default=curr_data.get(CONF_ON_STATE, "on")): str,
        })
        return self.async_show_form(step_id="init", data_schema=schema)
