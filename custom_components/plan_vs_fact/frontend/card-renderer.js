import { getColor, getPlanColor, getName, fmtHours, fmtMinutes, buildPillsHtml, getNextChangeText, calcKpiStats, getFactTimeMarkers } from "./card-utils.js?v=3";

export function renderCard(root, config, stateObj) {
  const attrs = stateObj.attributes || {};
  const today = attrs.today || [];

  renderHeaderAndBanner(root, config, attrs, today);
  renderTimelines(root, attrs, today);
  renderKpiAndIntervals(root, stateObj, today);
  renderTomorrowAndAlerts(root, attrs);
  renderHistory(root, attrs);
}

function renderHeaderAndBanner(root, config, attrs, today) {
  const regionName = attrs.region_name || attrs.available_regions?.[attrs.region] || "";
  const groupName = attrs.group_name || attrs.group || "Черга";
  const lastUpd = attrs.last_updated
    ? new Date(attrs.last_updated).toLocaleTimeString("uk-UA", { hour: "2-digit", minute: "2-digit" })
    : "";

  const prefix = regionName ? `${regionName} · ${groupName}` : groupName;
  root.querySelector("#title").textContent = config.title || prefix;
  root.querySelector("#subtitle").textContent = `${prefix}${lastUpd ? ` · Оновлено о ${lastUpd}` : ""}`;

  // Визначаємо реальний стан світла по останньому активному відрізку шкали Факту
  const segs = attrs.fact_segments || [];
  const activeSeg = [...segs].reverse().find((s) => s.state === "on" || s.state === "off");
  const isOn = activeSeg ? activeSeg.state === "on" : false;

  const banner = root.querySelector("#banner");
  banner.className = `pvf-banner ${isOn ? "on" : "off"}`;
  root.querySelector("#banner-title").textContent = isOn ? "⚡ Зараз світло є" : "🔌 Зараз світла немає";
  root.querySelector("#banner-sub").textContent = getNextChangeText(today, isOn);
}

function renderTimelines(root, attrs, today) {
  let hoursHtml = "", ticksHtml = "", planHtml = "";
  [...Array(24).keys()].forEach((h) => {
    hoursHtml += `<span class="pvf-hour">${String(h).padStart(2, "0")}</span>`;
    ticksHtml += `<i class="pvf-tick h"></i><i class="pvf-tick m"></i>`;
  });
  today.forEach((s) => {
    planHtml += `<i class="pvf-slot" title="${s.time} | План: ${getName(s.plan)}" style="background:${getPlanColor(s.plan)}"></i>`;
  });

  root.querySelector("#hours").innerHTML = hoursHtml;
  root.querySelector("#ticks").innerHTML = ticksHtml;
  root.querySelector("#plan-bar").innerHTML = planHtml;

  const segments = attrs.fact_segments || [];
  const factBar = root.querySelector("#fact-bar");
  if (segments.length > 0) {
    const segsHtml = segments
      .map((seg) => {
        const w = (((seg.to - seg.from) / 1440) * 100).toFixed(4);
        return `<div title="${fmtMinutes(seg.from)} – ${fmtMinutes(seg.to)} | Факт: ${getName(seg.state)}" style="width:${w}%; height:24px; background:${getColor(seg.state)};"></div>`;
      })
      .join("");

    const markers = getFactTimeMarkers(segments);
    const markersHtml = markers
      .map((m) => {
        const edgeCls = m.minute > 1350 ? " right-edge" : "";
        return `<span class="pvf-time-mark${edgeCls}" style="left:${m.leftPct}%">${m.time}</span>`;
      })
      .join("");

    factBar.innerHTML = `<div class="pvf-fact-wrap">${segsHtml}${markersHtml}</div>`;
  } else {
    factBar.innerHTML = today
      .map((s) => `<i class="pvf-slot" title="${s.time} | Факт: ${getName(s.fact)}" style="background:${getColor(s.fact)}"></i>`)
      .join("");
  }
}

function renderKpiAndIntervals(root, stateObj, today) {
  const { pOn, fOn } = calcKpiStats(today);
  root.querySelector("#plan-on").textContent = fmtHours(pOn);
  root.querySelector("#fact-on").textContent = fmtHours(fOn);

  const accEl = root.querySelector("#accuracy");
  accEl.textContent = `${stateObj.state}%`;
  accEl.style.color = Number(stateObj.state) >= 80 ? "#4caf50" : "#ff9800";
  root.querySelector("#today-pills").innerHTML = buildPillsHtml(today, "plan");
}

function renderTomorrowAndAlerts(root, attrs) {
  const tomorrow = attrs.tomorrow_plan || null;
  const tSec = root.querySelector("#tomorrow-sec");
  if (tomorrow && tomorrow.length === 48) {
    tSec.style.display = "block";
    root.querySelector("#tomorrow-title").textContent = `План на завтра (${attrs.tomorrow_date || ""})`;
    root.querySelector("#tomorrow-bar").innerHTML = tomorrow
      .map((st) => `<i class="pvf-slot sm" style="background:${getPlanColor(st)}"></i>`)
      .join("");
    root.querySelector("#tomorrow-pills").innerHTML = buildPillsHtml(tomorrow);
  } else {
    tSec.style.display = "none";
  }

  const alertBox = root.querySelector("#alert-box");
  const text = (attrs.attention || "").trim();
  const dismissedText = localStorage.getItem("pvf_dismissed_alert");

  if (!text || text === dismissedText) {
    alertBox.style.display = "none";
    return;
  }

  const isCritical = /екстрені|аварійні|без графіків/i.test(text);
  alertBox.className = isCritical ? "pvf-alert critical" : "pvf-alert";
  alertBox.style.display = "flex";
  alertBox.innerHTML = `
    <span class="pvf-alert-icon">${isCritical ? "🚨" : "⚠️"}</span>
    <span class="pvf-alert-text">${text}</span>
    <button class="pvf-alert-close" title="Приховати повідомлення">✕</button>
  `;

  alertBox.querySelector(".pvf-alert-close").onclick = () => {
    localStorage.setItem("pvf_dismissed_alert", text);
    alertBox.style.display = "none";
  };
}

function renderHistory(root, attrs) {
  const days = attrs.history_days || [];
  const sec = root.querySelector("#history-sec");
  const listEl = root.querySelector("#history-list");

  if (!sec || !listEl || !days.length) {
    if (sec) sec.style.display = "none";
    return;
  }

  const wdays = ["Понеділок", "Вівторок", "Середа", "Четвер", "П'ятниця", "Субота", "Неділя"];
  sec.style.display = "block";

  const toggleBtn = root.querySelector("#history-toggle");
  const arrowEl = root.querySelector("#history-arrow");
  const isCollapsed = localStorage.getItem("pvf_history_collapsed") === "true";

  listEl.style.display = isCollapsed ? "none" : "block";
  if (arrowEl) arrowEl.classList.toggle("collapsed", isCollapsed);

  if (toggleBtn && !toggleBtn.dataset.bound) {
    toggleBtn.dataset.bound = "true";
    toggleBtn.onclick = () => {
      const nextState = listEl.style.display !== "none";
      listEl.style.display = nextState ? "none" : "block";
      if (arrowEl) arrowEl.classList.toggle("collapsed", nextState);
      localStorage.setItem("pvf_history_collapsed", String(nextState));
    };
  }

  // Генеруємо мітки 00..24 з точним позиціонуванням у відсотках
  let hoursScaleHtml = "";
  for (let h = 0; h <= 24; h++) {
    const leftStyle = h > 0 && h < 24 ? ` style="left:${((h * 100) / 24).toFixed(2)}%"` : "";
    hoursScaleHtml += `<span${leftStyle}>${String(h).padStart(2, "0")}</span>`;
  }

  listEl.innerHTML = days
    .map((day, idx) => {
      const [y, m, d] = day.date.split("-");
      const label =
        idx === 0 ? `${d}.${m}.${y} · ${wdays[day.weekday]} · Вчора` : `${d}.${m}.${y} · ${wdays[day.weekday]}`;

      const segsHtml = (day.fact_segments || [])
        .map((seg) => {
          const w = (((seg.to - seg.from) / 1440) * 100).toFixed(4);
          return `<div title="${fmtMinutes(seg.from)} – ${fmtMinutes(seg.to)} | Факт: ${getName(seg.state)}" style="width:${w}%; height:18px; background:${getColor(seg.state)};"></div>`;
        })
        .join("");

      const markersHtml = getFactTimeMarkers(day.fact_segments || [])
        .map((mk) => {
          const edgeCls = mk.minute > 1350 ? " right-edge" : "";
          return `<span class="pvf-time-mark${edgeCls}" style="left:${mk.leftPct}%; font-size:11px;">${mk.time}</span>`;
        })
        .join("");

      const planHtml = (day.plan || [])
        .map((st, sIdx) => {
          const h = String(Math.floor(sIdx / 2)).padStart(2, "0");
          const min = sIdx % 2 === 0 ? "00" : "30";
          return `<i class="pvf-slot xs" title="${h}:${min} | План: ${getName(st)}" style="background:${getPlanColor(st)}"></i>`;
        })
        .join("");

      return `
        <div class="pvf-hist-item">
          <div class="pvf-hist-date">${label}</div>
          <div class="pvf-row sm">
            <div class="pvf-lbl">Факт</div>
            <div class="pvf-bar sm-top"><div class="pvf-fact-wrap" style="height:18px;">${segsHtml}${markersHtml}</div></div>
          </div>
          <div class="pvf-row sm">
            <div class="pvf-lbl">План</div>
            <div class="pvf-bar sm-bot">${planHtml}</div>
          </div>
          <div class="pvf-hist-ticks"></div>
          <div class="pvf-hist-hours">${hoursScaleHtml}</div>
        </div>
      `;
    })
    .join("");
}
