DOMAIN = "plan_vs_fact"

BASE_DATA_URL = "https://raw.githubusercontent.com/uapowerguardkit/outage-data-ua/refs/heads/main/data/{region}.json"

REGIONS = {
    "kyiv": "м. Київ",
    "kyiv-region": "Київська область",
    "dnipro": "Дніпро та обл.",
    "odesa": "Одеса та обл.",
    "poltava": "Полтава та обл.",
}

CONF_REGION = "region"
CONF_GROUP = "group"
CONF_POWER_SENSOR = "power_sensor"
CONF_ON_STATE = "on_state"
