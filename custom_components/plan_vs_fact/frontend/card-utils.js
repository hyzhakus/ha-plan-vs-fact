export const COLORS = {
  on: "#4caf50",
  off: "#f44336",
  maybe: "#ff9800",
  partial: "#ffeb3b",
  future: "rgba(128,128,128,0.14)",
};

export const STATUS_NAMES = {
  on: "Світло є",
  off: "Немає світла",
  maybe: "Можливо",
  partial: "Частково",
  future: "Очікується",
};

export const PLAN_COLORS = {
  on: "#eab308",       // Світло є за планом (темно-жовтий)
  off: "#64748b",      // Відключення за планом (сірий)
  maybe: "#f97316",    // Можливе відключення (помаранчевий)
};

export const getColor = (st) => COLORS[st] || "rgba(128,128,128,0.28)";
export const getName = (st) => STATUS_NAMES[st] || "Невідомо";
export const fmtHours = (slots) => `${(slots * 0.5).toFixed(1).replace(".0", "")} год`;
export const fmtMinutes = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
export const getPlanColor = (st) => PLAN_COLORS[st] || "rgba(128,128,128,0.28)";

export function buildPillsHtml(arr, key = null) {
  const res = [];
  let st = null;
  for (let i = 0; i <= arr.length; i++) {
    const v = i < arr.length ? (key ? arr[i][key] : arr[i]) : "on";
    if ((v === "off" || v === "maybe") && st === null) st = i;
    if (v !== "off" && v !== "maybe" && st !== null) {
      const f = (x) => (x >= 48 ? "24:00" : `${String(Math.floor(x / 2)).padStart(2, "0")}:${x % 2 === 0 ? "00" : "30"}`);
      const tp = key ? arr[st][key] : arr[st];
      res.push(`<span class="pvf-pill ${tp}">${f(st)} – ${f(i)}</span>`);
      st = null;
    }
  }
  return res.length ? res.join("") : `<span class="pvf-ok">Без відключень</span>`;
}

export function getNextChangeText(today, currIdx, currPlan, isFactOn, nowMinutes) {
  for (let i = currIdx + 1; i < today.length; i++) {
    if (today[i].plan !== currPlan) {
      const mins = (i - currIdx) * 30 - (nowMinutes % 30);
      const h = Math.floor(mins / 60);
      const m = mins % 60;
      const tStr = h > 0 ? `${h} год ${m} хв` : `${m} хв`;
      const nextPlanOn = today[i].plan === "on";

      if (isFactOn && nextPlanOn) {
        return `Світло за графіком з ${today[i].time} (через ${tStr})`;
      }
      if (!isFactOn && !nextPlanOn) {
        return `Відключення за графіком з ${today[i].time} (через ${tStr})`;
      }
      const action = nextPlanOn ? "Увімкнення за планом" : "Відключення за планом";
      return `${action} о ${today[i].time} (через ${tStr})`;
    }
  }
  return "До кінця доби без змін за планом";
}

export function calcKpiStats(today) {
  let pOn = 0, fOn = 0, fKnown = 0;
  today.forEach((s) => {
    if (s.plan === "on") pOn++;
    if (s.fact === "on") fOn++;
    if (s.fact === "partial") fOn += 0.5;
    if (["on", "off", "partial"].includes(s.fact)) fKnown++;
  });
  return { pOn, fOn, fKnown };
}

export function getFactTimeMarkers(segments) {
  if (!segments || segments.length === 0) return [];

  // Розгортаємо відрізки у хвилинний масив доби ('1' = є, '0' = немає, '?' = невідомо/майбутнє)
  const mins = new Array(1440).fill("?");
  segments.forEach((seg) => {
    const ch = seg.state === "on" ? "1" : seg.state === "off" ? "0" : "?";
    for (let m = seg.from; m < seg.to && m < 1440; m++) {
      mins[m] = ch;
    }
  });

  const markers = [];
  let lastMarkerMin = -30;

  for (let k = 1; k < 1440; k++) {
    const curr = mins[k];
    const prev = mins[k - 1];
    if ((curr !== "0" && curr !== "1") || (prev !== "0" && prev !== "1") || curr === prev) {
      continue;
    }

    // 1. Перевірка стабільності попереднього стану (мінімум 10 з 15 хв або старт з початку)
    const prevSlice = mins.slice(Math.max(0, k - 15), k);
    const prevSameCount = prevSlice.filter((x) => x === prev).length;
    const prevOk = (k <= 15 && prevSameCount === k && k >= 5) || prevSameCount >= 10;

    // 2. Перевірка стабільності нового стану (мінімум 10 з 15 хв або це поточний актуальний відрізок)
    const nextSlice = mins.slice(k, Math.min(1440, k + 15));
    const knownNext = nextSlice.filter((x) => x === "0" || x === "1");
    const nextSameCount = knownNext.filter((x) => x === curr).length;
    const nextOk = nextSameCount >= 10 || (knownNext.length > 0 && nextSameCount === knownNext.length);

    // 3. Відступ мінімум 20 хвилин між мітками, щоб текст не налізав один на одного
    if (prevOk && nextOk && k - lastMarkerMin >= 20) {
      lastMarkerMin = k;
      markers.push({
        minute: k,
        leftPct: ((k / 1440) * 100).toFixed(2),
        time: fmtMinutes(k),
        type: curr === "1" ? "on" : "off",
      });
    }
  }

  return markers;
}
