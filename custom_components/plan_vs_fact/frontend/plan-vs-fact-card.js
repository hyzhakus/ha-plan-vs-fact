import { buildStubConfig } from "./card-editor.js?v=7";
import { renderCard } from "./card-renderer.js?v=10";

class PlanVsFactCard extends HTMLElement {
  setConfig(config) {
    if (!config) return;
    const prev = this.config || {};
    this.config = config;
    this._tplLoaded = this._tplLoaded || false;

    if (config.is_catalog_preview) {
      this._renderPreview();
      return;
    }

    if (!config.entity) return;

    if (
      this._hass &&
      (prev.region !== config.region || prev.group !== config.group || prev.power_sensor !== config.power_sensor)
    ) {
      this._hass.callService("plan_vs_fact", "update_settings", {
        entity_id: config.entity,
        region: config.region,
        group: config.group,
        power_sensor: config.power_sensor,
      });
    }
  }

  _renderPreview() {
    this.innerHTML = `
      <ha-card style="padding:14px; background:var(--card-background-color); border:1px solid var(--divider-color);">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
          <span style="font-weight:700; font-size:14px;">⚡ Світло вдома</span>
          <span style="font-size:11px; color:#4caf50; background:rgba(76,175,80,0.15); padding:2px 8px; border-radius:10px; font-weight:600;">94% збіг</span>
        </div>
        <div style="font-size:10px; color:var(--secondary-text-color); margin-bottom:3px;">Факт</div>
        <div style="display:flex; height:14px; border-radius:4px; overflow:hidden; margin-bottom:8px;">
          <div style="width:35%; background:#4caf50;"></div>
          <div style="width:20%; background:#f44336;"></div>
          <div style="width:30%; background:#4caf50;"></div>
          <div style="width:15%; background:rgba(128,128,128,0.2);"></div>
        </div>
        <div style="font-size:10px; color:var(--secondary-text-color); margin-bottom:3px;">План</div>
        <div style="display:flex; height:14px; border-radius:4px; overflow:hidden; gap:1px;">
          <div style="width:35%; background:#eab308;"></div>
          <div style="width:20%; background:#64748b;"></div>
          <div style="width:30%; background:#eab308;"></div>
          <div style="width:15%; background:#64748b;"></div>
        </div>
      </ha-card>
    `;
  }

  getLayoutOptions() {
    return { grid_columns: 4, grid_min_columns: 1, grid_rows: "auto", grid_min_rows: 1 };
  }

  async _loadTemplate() {
    if (this._tplPromise) return this._tplPromise;
    this._tplPromise = fetch(`/plan_vs_fact_static/card.html?t=${Date.now()}`)
      .then((resp) => resp.text())
      .then((html) => {
        this.innerHTML = html;
        this._tplLoaded = true;
      });
    return this._tplPromise;
  }

  set hass(hass) {
    this._hass = hass;
    if (this.config?.is_catalog_preview || !this.config?.entity) return;

    const stateObj = hass.states[this.config.entity];
    if (!stateObj) return;

    if (!this._tplLoaded) {
      this._loadTemplate().then(() => this._update(stateObj));
      return;
    }
    this._update(stateObj);
  }

  _update(stateObj) {
    if (!this._tplLoaded || !stateObj) return;
    renderCard(this, this.config, stateObj);
  }

  getCardSize() {
    return 6;
  }

  static getStubConfig(hass) {
    return buildStubConfig(hass);
  }

  static getConfigElement() {
    return document.createElement("plan-vs-fact-card-editor");
  }
}

customElements.define("plan-vs-fact-card", PlanVsFactCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: "plan-vs-fact-card",
  name: "План vs Факт (Відключення)",
  description: "Порівняння графіка відключень з реальною наявністю світла",
  preview: true,
});
