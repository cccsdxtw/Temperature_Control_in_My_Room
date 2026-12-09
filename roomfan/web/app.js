const RELEASE_PAGE = "https://github.com/cccsdxtw/Temperature_Control_in_My_Room/releases/tag/";
const themeKey = "roomfan_theme";
const pinKey = "roomfan_pinned_version";
const autoUpdateKey = "roomfan_auto_update";

const onRange = document.querySelector("#onRange");
const offRange = document.querySelector("#offRange");
const onHold = document.querySelector("#onHold");
const offHold = document.querySelector("#offHold");
const minOn = document.querySelector("#minOn");
const summary = document.querySelector("#summary");
const error = document.querySelector("#error");
const intro = document.querySelector("#intro");
const themeToggle = document.querySelector("#themeToggle");
const historyList = document.querySelector("#historyVersionList");
const historyStatus = document.querySelector("#historyStatus");
const autoUpdateCheck = document.querySelector("#autoUpdateCheck");
const checkUpdateBtn = document.querySelector("#checkUpdateBtn");
const versionStatus = document.querySelector("#versionStatus");
const applyBtn = document.querySelector("#applyBtn");
const deviceList = document.querySelector("#deviceList");

let appVersion = "v0.1.1";
let historyItems = [];
let pinned = "";
let checking = false;
let releases = [];

try {
  pinned = localStorage.getItem(pinKey) || "";
} catch (e) {}

function applyTheme(theme) {
  const next = theme === "dark" ? "dark" : "light";
  if (next === "dark") document.documentElement.setAttribute("data-theme", "dark");
  else document.documentElement.removeAttribute("data-theme");
  try {
    localStorage.setItem(themeKey, next);
  } catch (e) {}
  const isDark = next === "dark";
  themeToggle.textContent = isDark ? "白天模式" : "黑夜模式";
  themeToggle.setAttribute("aria-pressed", String(isDark));
}

applyTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light");
themeToggle.addEventListener("click", () => {
  const current = document.documentElement.getAttribute("data-theme");
  applyTheme(current === "dark" ? "light" : "dark");
});

function setCollapsed(section, collapsed) {
  section.classList.toggle("is-collapsed", collapsed);
  const button = section.querySelector(".credits-toggle");
  if (!button) return;
  button.textContent = collapsed ? "展開" : "收合";
  button.setAttribute("aria-expanded", String(!collapsed));
}

function bindCollapse(section) {
  const head = section.querySelector(".credits-head");
  const button = section.querySelector(".credits-toggle");
  head.addEventListener("click", (event) => {
    if (event.target.closest("a")) return;
    setCollapsed(section, !section.classList.contains("is-collapsed"));
    button.blur();
  });
}

for (const section of document.querySelectorAll(".credits")) bindCollapse(section);

const open = new URLSearchParams(location.search).get("open");
if (open) {
  const section = document.querySelector("#" + open);
  if (section) setCollapsed(section, false);
}

function duration(seconds) {
  const value = Number(seconds);
  if (value === 0) return "馬上";
  if (value % 60 === 0 && value >= 60) return `${value / 60} 分鐘`;
  return `${value} 秒`;
}

function paintRange(input) {
  const min = Number(input.min);
  const max = Number(input.max);
  const value = Number(input.value);
  const pct = ((value - min) / (max - min)) * 100;
  input.style.background = `linear-gradient(90deg, var(--leaf) ${pct}%, var(--line) ${pct}%)`;
}

function fillSelect(select, holds, selected) {
  select.replaceChildren();
  let matched = false;
  for (const item of holds) {
    const option = document.createElement("option");
    option.value = String(item.seconds);
    option.textContent = item.label;
    if (Number(item.seconds) === Number(selected)) {
      option.selected = true;
      matched = true;
    }
    select.append(option);
  }
  if (!matched) {
    const option = document.createElement("option");
    option.value = String(selected);
    option.textContent = duration(selected);
    option.selected = true;
    select.append(option);
  }
}

const hoursEnabled = document.querySelector("#hoursEnabled");
const schedule = document.querySelector("#schedule");
const windowRows = document.querySelector("#windowRows");
const dayButtons = [...document.querySelectorAll("#weekdays button")];

function selectedDays() {
  return dayButtons.filter((button) => button.getAttribute("aria-pressed") === "true").map((button) => Number(button.dataset.day));
}

function setDays(days) {
  const chosenDays = new Set(days.map(Number));
  for (const button of dayButtons) {
    button.setAttribute("aria-pressed", chosenDays.has(Number(button.dataset.day)) ? "true" : "false");
  }
}

function addWindowRow(start, end) {
  const row = document.createElement("div");
  row.className = "window-row";
  row.innerHTML = `<input type="time" class="from" value="${start || ""}" /> 到 <input type="time" class="until" value="${end || ""}" /> <button type="button" class="remove">刪除</button>`;
  row.querySelector(".remove").addEventListener("click", () => {
    row.remove();
    refresh();
  });
  for (const input of row.querySelectorAll("input")) {
    input.addEventListener("input", refresh);
    input.addEventListener("change", refresh);
  }
  windowRows.append(row);
}

function windowValues() {
  return [...windowRows.querySelectorAll(".window-row")].map((row) => [
    row.querySelector(".from").value,
    row.querySelector(".until").value,
  ]).filter(([start, end]) => start || end);
}

function chosen() {
  const limited = hoursEnabled.checked;
  return {
    on_celsius: Number(onRange.value),
    off_celsius: Number(offRange.value),
    on_hold_seconds: Number(onHold.value),
    off_hold_seconds: Number(offHold.value),
    min_on_seconds: Number(minOn.value),
    windows: limited ? windowValues() : [],
    weekdays: limited ? selectedDays() : [],
  };
}

function messageFor(values) {
  if (values.on_celsius <= values.off_celsius) {
    return "打開的溫度要高於關掉的溫度，中間留一點空隙，風扇才不會一直開關。";
  }
  if (hoursEnabled.checked && values.weekdays.length === 0 && values.windows.length === 0) {
    return "至少要選一個星期，或加一段時間。";
  }
  if (hoursEnabled.checked && values.weekdays.length === 0) {
    return "至少要選一個星期。1 是星期一。";
  }
  for (const [start, end] of values.windows) {
    if (!start || !end) return "開始和結束時間要一起填。";
    if (start === end) return "結束時間要和開始時間不同。";
  }
  return "";
}

function dayPhrase(days) {
  const sorted = [...days].sort((a, b) => a - b);
  if (sorted.length === 7) return "每天";
  if (sorted.join("") === "12345") return "平日";
  const names = "一二三四五六日";
  return `週${sorted.map((day) => names[day - 1]).join("、")}`;
}

function summaryText(values) {
  const lines = [
    `CPU 到 ${values.on_celsius}°C，並連續 ${duration(values.on_hold_seconds)}，就打開。`,
    `降到 ${values.off_celsius}°C，並連續 ${duration(values.off_hold_seconds)}，就關掉。`,
    `一旦打開，至少轉 ${duration(values.min_on_seconds)}。`,
  ];
  if (values.weekdays.length || values.windows.length) {
    const spans = values.windows.map(([start, end]) => `${start} 到 ${end}`).join("、");
    const day = values.weekdays.length ? dayPhrase(values.weekdays) : "每天";
    lines.push(spans
      ? `只在${day}的 ${spans} 會打開，時間一到就關掉。`
      : `只在${day}會打開，其他日子會關掉。`);
  }
  return lines.join("\n");
}

function refresh() {
  const values = chosen();
  document.querySelector("#onValue").textContent = `${values.on_celsius}°C`;
  document.querySelector("#offValue").textContent = `${values.off_celsius}°C`;
  paintRange(onRange);
  paintRange(offRange);
  const problem = messageFor(values);
  error.textContent = problem;
  summary.textContent = problem ? "" : summaryText(values);
  schedule.hidden = !hoursEnabled.checked;
  applyBtn.disabled = Boolean(problem);
}

for (const input of [onRange, offRange, onHold, offHold, minOn, hoursEnabled]) {
  input.addEventListener("input", refresh);
  input.addEventListener("change", refresh);
}
for (const button of dayButtons) {
  button.addEventListener("click", () => {
    const pressed = button.getAttribute("aria-pressed") === "true";
    button.setAttribute("aria-pressed", pressed ? "false" : "true");
    refresh();
  });
}
document.querySelector("#weekdaysOnly").addEventListener("click", () => {
  setDays([1, 2, 3, 4, 5]);
  refresh();
});
document.querySelector("#everyDay").addEventListener("click", () => {
  setDays([1, 2, 3, 4, 5, 6, 7]);
  refresh();
});
document.querySelector("#addWindow").addEventListener("click", () => {
  const count = windowRows.querySelectorAll(".window-row").length;
  addWindowRow(count === 0 ? "08:00" : "18:00", count === 0 ? "09:00" : "19:00");
  refresh();
});

function releaseNote(release) {
  const tag = String(release.tag_name || "");
  const title = String(release.name || "").trim();
  if (title.toLowerCase().startsWith(tag.toLowerCase())) {
    const rest = title.slice(tag.length).trim();
    if (rest) return rest;
  }
  return title;
}

function renderHistory() {
  historyList.replaceChildren();
  for (const item of historyItems) {
    const li = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    const tag = document.createElement("span");
    tag.className = "history-tag";
    tag.textContent = item.tag;
    const note = document.createElement("span");
    note.className = "history-note";
    note.textContent = item.note;
    button.append(tag, note);
    if (item.tag === pinned || (!pinned && item.tag === appVersion)) button.classList.add("is-selected");
    button.addEventListener("click", () => chooseVersion(item.tag));
    li.append(button);
    historyList.append(li);
  }
}

function chooseVersion(tag) {
  if (tag === appVersion) {
    pinned = tag;
    try {
      localStorage.setItem(pinKey, tag);
    } catch (e) {}
    renderHistory();
    historyStatus.textContent = `現在就是 ${tag}`;
    return;
  }
  historyStatus.textContent = `已打開 ${tag} 的發行頁`;
  window.open(`${RELEASE_PAGE}${encodeURIComponent(tag)}`, "_blank", "noopener");
}

async function loadHistory() {
  historyStatus.textContent = "讀取版本中…";
  try {
    const response = await fetch("/api/releases");
    if (!response.ok) throw new Error(String(response.status));
    releases = await response.json();
    historyItems = (Array.isArray(releases) ? releases : [])
      .filter((release) => release && !release.draft && release.tag_name)
      .map((release) => ({ tag: release.tag_name, note: releaseNote(release) }));
    historyStatus.textContent = historyItems.length ? "" : "目前還沒有版本。";
  } catch (e) {
    historyItems = [];
    historyStatus.textContent = "讀不到版本，稍後再試。";
  }
  renderHistory();
}

function parseVer(tag) {
  const match = String(tag || "").trim().replace(/^v/i, "").match(/^(\d+)\.(\d+)\.(\d+)/);
  if (!match) return null;
  return [Number(match[1]), Number(match[2]), Number(match[3])];
}

function cmpVer(a, b) {
  for (let i = 0; i < 3; i += 1) {
    if (a[i] !== b[i]) return a[i] - b[i];
  }
  return 0;
}

function renderVersionStatus(text, kind) {
  versionStatus.textContent = text;
  versionStatus.classList.toggle("is-ok", kind === "ok");
  versionStatus.classList.toggle("is-warn", kind === "warn");
}

function autoUpdateSavedOn() {
  let saved = "1";
  try {
    saved = localStorage.getItem(autoUpdateKey) ?? "1";
  } catch (e) {}
  return saved !== "0" && saved !== "off";
}

function setAutoUpdate(on) {
  autoUpdateCheck.checked = on;
  try {
    localStorage.setItem(autoUpdateKey, on ? "1" : "0");
  } catch (e) {}
  if (!on) renderVersionStatus(`本機 ${appVersion} · 自動更新已關，仍可按「檢查更新」`);
}

function newestRelease(data, local) {
  let best = null;
  let bestVer = null;
  for (const release of Array.isArray(data) ? data : []) {
    if (!release || release.draft || release.prerelease) continue;
    const remote = parseVer(release.tag_name);
    if (!remote || !local || cmpVer(remote, local) <= 0) continue;
    if (!bestVer || cmpVer(remote, bestVer) > 0) {
      best = release;
      bestVer = remote;
    }
  }
  return best;
}

async function checkLatestVersion(openPage) {
  if (checking) return;
  checking = true;
  checkUpdateBtn.disabled = true;
  renderVersionStatus("檢查中…");
  try {
    if (!releases.length) {
      const response = await fetch("/api/releases");
      if (!response.ok) throw new Error(String(response.status));
      releases = await response.json();
    }
    const newer = newestRelease(releases, parseVer(appVersion));
    if (newer) {
      renderVersionStatus(`有新版本 ${newer.tag_name}`, "warn");
      if (openPage) {
        window.open(`${RELEASE_PAGE}${encodeURIComponent(newer.tag_name)}`, "_blank", "noopener");
      }
    } else {
      renderVersionStatus(`已跟上最新 ${appVersion}`, "ok");
    }
  } catch (e) {
    renderVersionStatus(`本機 ${appVersion} · 檢查失敗（可稍後再試）`, "warn");
  } finally {
    checking = false;
    checkUpdateBtn.disabled = false;
  }
}

async function loadSettings() {
  const response = await fetch("/api/settings");
  if (!response.ok) throw new Error("讀不到設定");
  const data = await response.json();
  appVersion = data.version || appVersion;
  intro.textContent = `CPU 太熱時，打開「${data.name || "排風扇"}」。拉好溫度，按下面的「確定」就存起來。正在跑的時候，存了下一輪就生效。`;
  onRange.value = data.on_celsius;
  offRange.value = data.off_celsius;
  const holds = data.holds || [];
  fillSelect(onHold, holds, data.on_hold_seconds);
  fillSelect(offHold, holds, data.off_hold_seconds);
  fillSelect(minOn, holds, data.min_on_seconds);
  const savedWindows = Array.isArray(data.windows) ? data.windows : [];
  const legacy = data.active_from && data.active_until ? [[data.active_from, data.active_until]] : [];
  const windows = savedWindows.length ? savedWindows : legacy;
  hoursEnabled.checked = windows.length > 0 || (data.weekdays || []).length > 0;
  setDays((data.weekdays || []).length ? data.weekdays : [1, 2, 3, 4, 5, 6, 7]);
  windowRows.replaceChildren();
  for (const pair of windows.length ? windows : [["10:00", "18:00"]]) {
    addWindowRow(pair[0], pair[1]);
  }
  refresh();
  renderDevices(data.devices || []);
  renderVersionStatus(`本機 ${appVersion}`);
}

function renderDevices(devices) {
  deviceList.replaceChildren();
  for (const device of devices) {
    const row = document.createElement("li");
    row.className = "device-row";
    const name = document.createElement("span");
    name.className = "device-name";
    name.textContent = `${device.name} · ${device.label || "裝置"}`;
    const follow = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = device.follow !== false;
    box.addEventListener("change", () => sendDevice({ index: device.index, follow: box.checked }));
    follow.append(box, document.createTextNode("跟溫度一起開"));
    const actions = document.createElement("span");
    actions.className = "device-actions";
    for (const [on, label] of [[true, "打開"], [false, "關掉"]]) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.addEventListener("click", () => sendDevice({ index: device.index, on }));
      actions.append(button);
    }
    row.append(name, follow, actions);
    deviceList.append(row);
  }
}

async function sendDevice(body) {
  error.textContent = "";
  try {
    const response = await fetch("/api/device", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "裝置沒有動");
  } catch (e) {
    error.textContent = e.message || "裝置沒有動";
  }
}

applyBtn.addEventListener("click", async () => {
  const values = chosen();
  const problem = messageFor(values);
  if (problem) {
    error.textContent = problem;
    return;
  }
  applyBtn.disabled = true;
  try {
    const response = await fetch("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "沒有存起來");
    applyBtn.textContent = "已儲存";
    window.setTimeout(() => {
      applyBtn.textContent = "確定";
      applyBtn.disabled = false;
    }, 1200);
  } catch (e) {
    error.textContent = e.message || "沒有存起來";
    applyBtn.disabled = false;
  }
});

setAutoUpdate(autoUpdateSavedOn());
autoUpdateCheck.addEventListener("change", () => {
  setAutoUpdate(autoUpdateCheck.checked);
  if (autoUpdateCheck.checked) checkLatestVersion(false);
});
checkUpdateBtn.addEventListener("click", () => {
  releases = [];
  checkLatestVersion(true);
});

loadSettings()
  .then(() => loadHistory())
  .then(() => {
    if (autoUpdateCheck.checked) return checkLatestVersion(false);
    return null;
  })
  .catch((e) => {
    error.textContent = e.message || "讀不到設定";
  });
