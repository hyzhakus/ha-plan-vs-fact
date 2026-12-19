const REGION_GROUPS_CACHE = {};

export function buildStubConfig(hass) {
  if (!hass || !hass.states) {
    return { is_catalog_preview: true };
  }
  const entityId = Object.keys(hass.states).find(
    (id) => id.startsWith("sensor.") && hass.states[id].attributes?.available_groups
  );
  return {
    entity: entityId || "",
    title: "Світло вдома",
  };
}

class PlanVsFactCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { ...config };
    if (this._config.region && !REGION_GROUPS_CACHE[this._config.region]) {
      this._fetchRegionGroups(this._config.region);
    }
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  async _fetchRegionGroups(region) {
    if (!region || this._fetchingRegion === region) return;

    const states = this._hass?.states || {};
    const entityId =
      this._config?.entity ||
      Object.keys(states).find((id) => id.startsWith("sensor.") && states[id].attributes?.data_url);
    const urlTpl = entityId ? states[entityId]?.attributes?.data_url : null;
    if (!urlTpl) return;

    this._fetchingRegion = region;
    this._loadingGroups = true;
    this._render();

    try {
      const resp = await fetch(`${urlTpl.replace("{region}", region)}?t=${Date.now()}`);
      if (resp.ok) {
        const data = await resp.json();
        const schNames = data?.preset?.sch_names || {};
        if (Object.keys(schNames).length > 0) {
          REGION_GROUPS_CACHE[region] = schNames;
        }
      }
    } catch (e) {
      // Резервний список при відсутності мережі
    } finally {
      this._fetchingRegion = null;
      this._loadingGroups = false;
      this._render();
    }
  }

  _getRegionsOptions() {
    const states = this._hass?.states || {};
    const entityId =
      this._config?.entity ||
      Object.keys(states).find((id) => id.startsWith("sensor.") && states[id].attributes?.available_regions);

    const rawRegions = entityId ? states[entityId]?.attributes?.available_regions : null;
    if (rawRegions && Object.keys(rawRegions).length > 0) {
      return Object.entries(rawRegions).map(([value, label]) => ({ value, label }));
    }
    return [
      { value: "kyiv", label: "м. Київ" },
      { value: "kyiv-region", label: "Київська область" },
      { value: "dnipro", label: "Дніпро та обл." },
      { value: "odesa", label: "Одеса та обл." },
      { value: "poltava", label: "Полтава та обл." },
    ];
  }

  _getGroupsOptions() {
    const region = this._config?.region;
    if (this._loadingGroups) {
      return [{ value: this._config?.group || "loading", label: "Завантаження черг..." }];
    }

    // 1. Беремо з кешу завантаженого регіону
    if (region && REGION_GROUPS_CACHE[region]) {
      return Object.entries(REGION_GROUPS_CACHE[region]).map(([value, label]) => ({ value, label }));
    }

    // 2. Або з атрибутів сенсора, якщо регіон збігається з поточним у сенсорі
    const states = this._hass?.states || {};
    const entityObj = this._config?.entity ? states[this._config.entity] : null;
    if (entityObj && entityObj.attributes?.region === region && entityObj.attributes?.available_groups) {
      const sch = entityObj.attributes.available_groups;
      REGION_GROUPS_CACHE[region] = sch;
      return Object.entries(sch).map(([value, label]) => ({ value, label }));
    }

    if (this._config?.group) {
      return [{ value: this._config.group, label: this._config.group }];
    }
    return [{ value: "", label: "Спочатку оберіть регіон" }];
  }

  _render() {
    if (!this._hass || !this._config) return;

    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (schema) => {
        const labels = {
          entity: "Сенсор графіка",
          title: "Заголовок картки",
          region: "Регіон / Область",
          group: "Черга відключень",
          power_sensor: "Сенсор наявності світла",
        };
        return labels[schema.name] || schema.name;
      };
      this._form.addEventListener("value-changed", (ev) => this._handleValueChanged(ev));
      this.appendChild(this._form);
    }

    this._form.hass = this._hass;
    this._form.data = this._config;
    this._form.schema = [
      { name: "entity", required: true, selector: { entity: { domain: "sensor" } } },
      { name: "title", selector: { text: {} } },
      { name: "region", required: true, selector: { select: { options: this._getRegionsOptions(), mode: "dropdown" } } },
      { name: "group", required: true, selector: { select: { options: this._getGroupsOptions(), mode: "dropdown" } } },
      {
        name: "power_sensor",
        required: true,
        selector: { entity: { domain: ["binary_sensor", "sensor", "switch", "device_tracker"] } },
      },
    ];
  }

  _handleValueChanged(ev) {
    const newConfig = ev.detail.value;
    const regionChanged = newConfig.region && newConfig.region !== this._config.region;

    this._config = newConfig;

    // Якщо змінився регіон — одразу вантажимо його реальні черги з GitHub
    if (regionChanged) {
      this._config = { ...newConfig, group: "" };
      this._fetchRegionGroups(newConfig.region);
    }

    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config: this._config },
        bubbles: true,
        composed: true,
      })
    );
  }
}

customElements.define("plan-vs-fact-card-editor", PlanVsFactCardEditor);
