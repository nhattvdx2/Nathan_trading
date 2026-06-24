const state = {
  csrf: "",
  scanRoots: [],
  system: null,
  systemPanel: "cpu",
  tradingPanel: "overview",
  settings: null,
  levels: [],
  dailyPlans: {},
  trades: [],
  cashFlows: [],
  currentCapital: 0,
  historyPage: 1,
  historyPageSize: 10,
  reportMonth: new Date(new Date().getFullYear(), new Date().getMonth(), 1),
  planMonth: new Date(new Date().getFullYear(), new Date().getMonth(), 1),
  selectedPlanDate: null,
  editingDailyPlan: false,
  marketView: "news",
  newsMarket: "all",
  newsSource: "all",
  newsSentiment: "all",
  newsSort: "latest",
  newsLanguage: "en",
  savedNews: [],
  marketNews: [],
  marketSources: {},
  youtubeSummary: null,
  economicEvents: [],
  economicCalendarStatus: {},
  calendarPeriod: "today",
  calendarCountry: "United States",
  nextEconomicEvent: null,
};
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const labels = {
  status: {
    draft: "Bản nháp",
    waiting: "Đang chờ",
    active: "Đã kích hoạt",
    completed: "Hoàn thành",
    cancelled: "Đã hủy",
  },
  direction: { buy: "Buy", sell: "Sell", both: "Hai chiều", wait: "Chờ" },
  trend: {
    bullish: "Tăng",
    bearish: "Giảm",
    sideways: "Sideway",
    unclear: "Chưa rõ",
  },
};

function escapeHtml(value) {
  return String(value ?? "").replace(
    /[&<>'"]/g,
    (char) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[
        char
      ],
  );
}
function bytes(value) {
  if (!value) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(
    Math.floor(Math.log(value) / Math.log(1024)),
    units.length - 1,
  );
  return `${(value / 1024 ** index).toFixed(index > 1 ? 1 : 0)} ${units[index]}`;
}
function duration(seconds) {
  if (seconds == null) return "Không rõ";
  const days = Math.floor(seconds / 86400),
    hours = Math.floor((seconds % 86400) / 3600);
  return days ? `${days} ngày ${hours} giờ` : `${hours} giờ`;
}
function showToast(message, error = false) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.className = `toast${error ? " error" : ""}`;
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.add("hidden"), 3500);
}
async function api(path, options = {}) {
  const config = { ...options, headers: { ...(options.headers || {}) } };
  if (config.method && config.method !== "GET")
    config.headers["X-Dashboard-Token"] = state.csrf;
  if (config.body) config.headers["Content-Type"] = "application/json";
  const response = await fetch(path, config);
  let body = {};
  try {
    body = await response.json();
  } catch (_) {}
  if (!response.ok) throw new Error(body.error || `HTTP ${response.status}`);
  return body;
}

$$(".tab").forEach((button) =>
  button.addEventListener("click", () => {
    $$(".tab").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    $$(".tab-panel").forEach((item) => item.classList.remove("active"));
    $(`#${button.dataset.tab}Tab`).classList.add("active");
  }),
);
$$("[data-system-panel]").forEach((button) =>
  button.addEventListener("click", () => {
    state.systemPanel = button.dataset.systemPanel;
    $$("[data-system-panel]").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderSystemDetail();
  }),
);
$$("[data-trading-panel]").forEach((button) =>
  button.addEventListener("click", () => {
    state.tradingPanel = button.dataset.tradingPanel;
    $$("[data-trading-panel]").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    $$(".trading-panel").forEach((item) =>
      item.classList.toggle(
        "active",
        item.id === `${state.tradingPanel}TradingPanel`,
      ),
    );
    if (state.tradingPanel === "daily-plan") renderDailyTradingPlan();
  }),
);

function metricCard(label, value, note, severity = "normal") {
  return `<div class="metric-card ${severity}"><div class="metric-label">${label}</div><div class="metric-value">${value}</div><div class="metric-note">${note}</div></div>`;
}
function renderSystem() {
  const data = state.system;
  $("#systemEmpty").classList.add("hidden");
  $("#systemResults").classList.remove("hidden");
  $("#metricCards").innerHTML = [
    metricCard(
      "CPU",
      data.cpu.percent == null ? "N/A" : `${data.cpu.percent}%`,
      `${data.host.cpu_count} core · Load ${data.cpu.load_average.join(" / ") || "N/A"}`,
      data.cpu.severity,
    ),
    metricCard(
      "RAM",
      `${data.memory.percent}%`,
      `${bytes(data.memory.used)} / ${bytes(data.memory.total)}`,
      data.memory.severity,
    ),
    metricCard(
      "Ổ đĩa",
      `${data.disk.percent}%`,
      `Còn ${bytes(data.disk.available)}`,
      data.disk.severity,
    ),
    metricCard(
      "Uptime",
      duration(data.host.uptime_seconds),
      `${escapeHtml(data.host.hostname)} · ${escapeHtml(data.host.release)}`,
      "normal",
    ),
  ].join("");
  const alerts = [];
  if (data.disk.severity !== "normal")
    alerts.push([
      data.disk.severity,
      `Ổ đĩa đã dùng ${data.disk.percent}%, chỉ còn ${bytes(data.disk.available)}.`,
    ]);
  if (data.memory.severity !== "normal")
    alerts.push([
      data.memory.severity,
      `RAM đang sử dụng ${data.memory.percent}%.`,
    ]);
  if (data.systemd.available && data.systemd.counts.failed)
    alerts.push([
      "danger",
      `${data.systemd.counts.failed} dịch vụ systemd đang lỗi.`,
    ]);
  $("#alerts").innerHTML = alerts
    .map(
      ([kind, text]) => `<div class="alert ${kind}">${escapeHtml(text)}</div>`,
    )
    .join("");
  $("#connectionBadge").textContent =
    `Đã kiểm tra ${new Date(data.checked_at).toLocaleTimeString("vi-VN")}`;
  $("#connectionBadge").className = "badge normal";
  renderSystemDetail();
}
function processTable(rows, sort) {
  return `<table><thead><tr><th>PID</th><th>Tiến trình</th><th>User</th><th>CPU</th><th>RAM</th><th>Dung lượng RAM</th><th>Thời gian</th></tr></thead><tbody>${rows.map((row) => `<tr><td>${row.pid}</td><td><code>${escapeHtml(row.command)}</code></td><td>${escapeHtml(row.user)}</td><td>${row.cpu_percent}%</td><td>${row.memory_percent}%</td><td>${bytes(row.memory_bytes)}</td><td>${escapeHtml(row.elapsed)}</td></tr>`).join("")}</tbody></table>`;
}
function renderSystemDetail() {
  const root = $("#systemDetail"),
    data = state.system;
  if (!data) return;
  if (state.systemPanel === "cpu") root.innerHTML = processTable(data.top_cpu);
  if (state.systemPanel === "memory")
    root.innerHTML = processTable(data.top_memory);
  if (state.systemPanel === "systemd") {
    if (!data.systemd.available)
      root.innerHTML = `<div class="empty-state">${escapeHtml(data.systemd.reason)}</div>`;
    else
      root.innerHTML = `<p class="muted">Active ${data.systemd.counts.active} · Inactive ${data.systemd.counts.inactive} · Failed ${data.systemd.counts.failed}</p><table><thead><tr><th>Dịch vụ</th><th>Trạng thái</th><th>Khởi động cùng máy</th><th>Mô tả</th></tr></thead><tbody>${data.systemd.services.map((item) => `<tr><td><code>${escapeHtml(item.name)}</code></td><td><span class="status-dot ${escapeHtml(item.active)}"></span>${escapeHtml(item.active)} / ${escapeHtml(item.sub)}</td><td>${escapeHtml(item.enabled)}</td><td>${escapeHtml(item.description)}</td></tr>`).join("")}</tbody></table>`;
  }
  if (state.systemPanel === "docker") {
    if (!data.docker.available)
      root.innerHTML = `<div class="empty-state">${escapeHtml(data.docker.reason)}</div>`;
    else
      root.innerHTML = `<p class="muted">Docker ${escapeHtml(data.docker.version)} · ${data.docker.counts.running}/${data.docker.counts.total} container đang chạy</p><table><thead><tr><th>Loại</th><th>Tổng</th><th>Đang dùng</th><th>Dung lượng</th><th>Có thể thu hồi</th></tr></thead><tbody>${data.docker.usage.map((item) => `<tr><td>${escapeHtml(item.Type)}</td><td>${escapeHtml(item.TotalCount)}</td><td>${escapeHtml(item.Active)}</td><td>${escapeHtml(item.Size)}</td><td>${escapeHtml(item.Reclaimable)}</td></tr>`).join("")}</tbody></table>`;
  }
  if (state.systemPanel === "directories") {
    root.innerHTML = `<div class="directory-toolbar"><select id="scanPath">${state.scanRoots.map((path) => `<option>${escapeHtml(path)}</option>`).join("")}</select><button id="scanBtn" class="button secondary">Phân tích dung lượng</button></div><div id="directoryResult" class="empty-state">Chọn phạm vi rồi bắt đầu phân tích. Thao tác có thể mất vài phút.</div>`;
    $("#scanBtn").addEventListener("click", scanDirectories);
  }
}
async function scanDirectories() {
  const button = $("#scanBtn"),
    path = $("#scanPath").value;
  button.disabled = true;
  button.textContent = "Đang quét…";
  try {
    const result = await api("/api/system/directories", {
      method: "POST",
      body: JSON.stringify({ path }),
    });
    $("#directoryResult").className = "";
    $("#directoryResult").innerHTML =
      `<p class="muted">Tổng cộng ${bytes(result.total)} trong ${escapeHtml(result.path)}</p><table><thead><tr><th>Thư mục</th><th>Dung lượng</th><th>Tỷ lệ</th></tr></thead><tbody>${result.entries.map((item) => `<tr><td><code>${escapeHtml(item.path)}</code></td><td>${bytes(item.size)}</td><td>${result.total ? ((item.size / result.total) * 100).toFixed(1) : 0}%</td></tr>`).join("")}</tbody></table>${result.partial_errors.length ? `<p class="muted">Một số đường dẫn không đọc được do giới hạn quyền.</p>` : ""}`;
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "Phân tích dung lượng";
  }
}
$("#quickCheckBtn").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  button.textContent = "Đang đo CPU trong 30 giây…";
  try {
    state.system = await api("/api/system/quick", {
      method: "POST",
      body: "{}",
    });
    renderSystem();
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "Kiểm tra ngay";
  }
});

function readNumber(id) {
  return parseNumberValue($(id).value);
}
function parseNumberValue(value) {
  const text = String(value ?? "").trim();
  if (!text) return null;
  const normalized = text.includes(",") && !text.includes(".")
    ? text.replace(",", ".")
    : text;
  const number = Number(normalized);
  return Number.isFinite(number) ? number : text;
}
function newId() {
  return globalThis.crypto?.randomUUID
    ? globalThis.crypto.randomUUID()
    : `id-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}
function money(value) {
  return value == null
    ? "—"
    : `${new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value)} $`;
}
function numberInput(field, value, extra = "") {
  return `<input data-field="${field}" type="number" min="0" step="any" value="${value ?? ""}" ${extra}>`;
}

function emptyPhase() {
  return {
    entry_start: "",
    entry_end: "",
    target_expect_from: null,
    target_expect_to: null,
    max_drawdown: null,
    max_position: null,
    strategy: "",
    instruments: {
      XAU: { size: 0.01, stop_loss_usd: null, take_profit_usd: null },
      NAS100: { size: 0.1, stop_loss_usd: null, take_profit_usd: null },
      SP500: { size: 0.1, stop_loss_usd: null, take_profit_usd: null },
    },
  };
}
function phaseForm(name, value = emptyPhase()) {
  return `<section class="phase-editor" data-phase="${name}">
    <h3>${name.toUpperCase()}</h3>
    <div class="phase-time"><label>Từ<input data-field="entry_start" type="time" value="${escapeHtml(value.entry_start || "")}"></label><label>Đến<input data-field="entry_end" type="time" value="${escapeHtml(value.entry_end || "")}"></label></div>
    <div class="phase-targets"><label>Target Expect From ($)<input data-field="target_expect_from" type="number" min="0" step="any" value="${value.target_expect_from ?? value.target_total ?? ""}"></label><label>Target Expect To ($)<input data-field="target_expect_to" type="number" min="0" step="any" value="${value.target_expect_to ?? value.target_total ?? ""}"></label><label>Max Drawdown ($)<input data-field="max_drawdown" type="number" min="0" step="any" value="${value.max_drawdown ?? ""}"></label><label>Max Position<input data-field="max_position" type="number" min="0" step="1" value="${value.max_position ?? ""}"></label></div>
    <label>Chiến lược<textarea data-field="strategy" rows="2">${escapeHtml(value.strategy || "")}</textarea></label>
    <div class="instrument-head"><span>Cặp</span><span>Size</span><span>SL $</span><span>TP $</span></div>
    ${["XAU", "NAS100", "SP500"]
      .map((symbol) => {
        const item =
          value.instruments?.[symbol] || emptyPhase().instruments[symbol];
        return `<div class="instrument-row" data-symbol="${symbol}"><b>${symbol === "SP500" ? "S&P500" : symbol}</b>${numberInput("size", item.size, "required")}${numberInput("stop_loss_usd", item.stop_loss_usd)}${numberInput("take_profit_usd", item.take_profit_usd)}</div>`;
      })
      .join("")}
  </section>`;
}
function phaseTime(value = {}) {
  return value.entry_start || value.entry_end
    ? `${escapeHtml(value.entry_start || "—")} – ${escapeHtml(value.entry_end || "—")}`
    : "—";
}
function targetExpect(value = {}) {
  const from = value.target_expect_from ?? value.target_total,
    to = value.target_expect_to ?? value.target_total;
  return from == null && to == null ? "—" : `${money(from)} – ${money(to)}`;
}
function phaseInfo(value = {}, name = "P") {
  const instruments = value.instruments || emptyPhase().instruments;
  const rows = ["XAU", "NAS100", "SP500"]
    .map((symbol) => {
      const item = instruments[symbol] || {};
      return `<div class="phase-info-instrument"><b>${symbol === "SP500" ? "S&P500" : symbol}</b><span>Size ${item.size ?? "—"}</span><span>SL ${money(item.stop_loss_usd)}</span><span>TP ${money(item.take_profit_usd)}</span></div>`;
    })
    .join("");
  return `<span class="phase-info" tabindex="0" aria-label="Xem chi tiết ${name}">ⓘ<span class="phase-tooltip" role="tooltip"><strong>${name} · ${phaseTime(value)}</strong><span>Target Expect: ${targetExpect(value)}</span><span>Max Drawdown: ${money(value.max_drawdown)}</span><span>Max Position: ${value.max_position ?? "—"}</span><span>Chiến lược: ${escapeHtml(value.strategy || "—")}</span><span class="phase-tooltip-title">Cấu hình sản phẩm</span>${rows}</span></span>`;
}

function tradingSession(now = new Date()) {
  const start = new Date(now);
  start.setHours(8, 0, 0, 0);
  if (now < start) start.setDate(start.getDate() - 1);
  const end = new Date(start);
  end.setDate(end.getDate() + 1);
  return { start, end, key: localDateValue(start) };
}

function phaseWindow(sessionStart, phase) {
  if (!phase.entry_start || !phase.entry_end) return null;
  const atTime = (value) => {
    const [hours, minutes] = value.split(":").map(Number),
      date = new Date(sessionStart);
    date.setHours(hours, minutes, 0, 0);
    if (date < sessionStart) date.setDate(date.getDate() + 1);
    return date;
  };
  const start = atTime(phase.entry_start),
    end = atTime(phase.entry_end);
  if (end <= start) end.setDate(end.getDate() + 1);
  return { start, end };
}

function phaseTradePerformance(
  phase,
  window,
  now = new Date(),
  passTarget = null,
  options = {},
) {
  const { stopOnPass = true, stopAt = null } = options;
  if (!window)
    return {
      pnl: 0,
      peak: 0,
      trough: 0,
      trades: 0,
      entries: 0,
      passAt: null,
      riskFailedAt: null,
      effectiveEnd: null,
    };
  const endLimit = new Date(
    Math.min(window.end, now, stopAt ? new Date(stopAt) : window.end),
  );
  const trades = state.trades
    .filter((trade) => {
      if (trade.pnl == null || !trade.closed_at) return false;
      const closed = new Date(trade.closed_at);
      return closed > window.start && closed <= endLimit;
    })
    .sort((a, b) => a.closed_at.localeCompare(b.closed_at));
  let pnl = 0,
    peak = 0,
    trough = 0,
    processedTrades = 0,
    passAt = null,
    riskFailedAt = null;
  for (const trade of trades) {
    pnl += trade.pnl;
    peak = Math.max(peak, pnl);
    trough = Math.min(trough, pnl);
    processedTrades += 1;
    const closed = new Date(trade.closed_at);
    if (
      phase.max_drawdown != null &&
      trough <= -Number(phase.max_drawdown)
    ) {
      riskFailedAt = closed;
      break;
    }
    if (passAt == null && passTarget != null && peak >= Number(passTarget)) {
      passAt = closed;
      if (stopOnPass) break;
    }
  }
  const effectiveEnd = (stopOnPass && passAt) || riskFailedAt || endLimit;
  const entries = state.trades.filter((trade) => {
    if (!trade.opened_at) return false;
    const opened = new Date(trade.opened_at);
    return opened > window.start && opened <= effectiveEnd;
  }).length;
  return {
    pnl,
    peak,
    trough,
    trades: processedTrades,
    entries,
    passAt,
    riskFailedAt,
    effectiveEnd,
  };
}

function capitalAt(moment) {
  const initialCapital = Number(state.settings?.initial_cap || 0),
    closedPnl = state.trades
      .filter(
        (trade) =>
          trade.pnl != null &&
          trade.closed_at &&
          new Date(trade.closed_at) <= moment,
      )
      .reduce((sum, trade) => sum + trade.pnl, 0),
    cashFlow = state.cashFlows
      .filter((item) => new Date(item.occurred_at) <= moment)
      .reduce(
        (sum, item) =>
          sum + (item.direction === "deposit" ? item.amount : -item.amount),
        0,
      );
  return initialCapital + closedPnl + cashFlow;
}

function levelForCapital(orderedLevels, capital) {
  const eligible = orderedLevels.filter(
    (item) => Number(item.level.cap || 0) <= capital,
  );
  return eligible[eligible.length - 1] || orderedLevels[0];
}

function cumulativeRiskFailure(anchor, window, maxDrawdown, now = new Date()) {
  if (!anchor || !window || maxDrawdown == null)
    return { riskFailedAt: null, trough: 0 };
  const endLimit = new Date(Math.min(window.end, now)),
    trades = state.trades
      .filter((trade) => {
        if (trade.pnl == null || !trade.closed_at) return false;
        const closed = new Date(trade.closed_at);
        return closed > anchor && closed <= endLimit;
      })
      .sort((a, b) => a.closed_at.localeCompare(b.closed_at));
  let pnl = 0,
    trough = 0;
  for (const trade of trades) {
    pnl += trade.pnl;
    trough = Math.min(trough, pnl);
    if (trough <= -Number(maxDrawdown))
      return { riskFailedAt: new Date(trade.closed_at), trough };
  }
  return { riskFailedAt: null, trough };
}

function nextMinute(value) {
  const result = new Date(value);
  result.setSeconds(0, 0);
  result.setMinutes(result.getMinutes() + 1);
  return result;
}

function phaseClock(value, isEnd = false) {
  const hours = value.getHours(),
    minutes = value.getMinutes();
  if (isEnd && hours === 23 && minutes === 59) return "24:00";
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}`;
}

function updateDailyPlanCountdowns(now = new Date()) {
  $$('[data-countdown-to]').forEach((element) => {
    const remaining = Math.max(Number(element.dataset.countdownTo) - now, 0),
      totalSeconds = Math.floor(remaining / 1000),
      hours = String(Math.floor(totalSeconds / 3600)).padStart(2, "0"),
      minutes = String(Math.floor((totalSeconds % 3600) / 60)).padStart(2, "0"),
      seconds = String(totalSeconds % 60).padStart(2, "0");
    element.textContent = `${hours}:${minutes}:${seconds}`;
  });
}

function renderDailyTradingPlan() {
  const root = $("#dailyTradingPlanContent"),
    now = new Date(),
    session = tradingSession(now),
    nextSessionDate = new Date(session.end);
  $("#dailyTradingPlanDate").textContent =
    `Phiên 08:00 ${session.start.toLocaleDateString("vi-VN")} – 08:00 ${nextSessionDate.toLocaleDateString("vi-VN")}`;
  if (!state.levels.length) {
    $("#dailyTradingPlanLevel").textContent = "Chưa có Level";
    root.innerHTML = `<div class="empty-state">Hãy tạo Level trong Overview để hệ thống lập kế hoạch giao dịch ngày.</div>`;
    return;
  }
  const sessionStartCapital = capitalAt(session.start),
    currentCapital = Number(state.currentCapital || 0),
    ordered = state.levels
      .map((level, index) => ({ level, index }))
      .sort((a, b) => Number(a.level.cap || 0) - Number(b.level.cap || 0)),
    selected = levelForCapital(ordered, sessionStartCapital),
    level = selected.level,
    next = ordered.find(
      ({ level: item }) => Number(item.cap || 0) > sessionStartCapital,
    ),
    dailyOverride = state.dailyPlans[session.key],
    target = Number(
      dailyOverride?.expected_profit ?? level.target_expect ?? 0,
    ),
    maxDrawdown =
      dailyOverride?.max_drawdown ?? level.max_drawdown ?? null,
    sessionClosed = state.trades.filter(
      (trade) => {
        if (trade.pnl == null || !trade.closed_at) return false;
        const closed = new Date(trade.closed_at);
        return closed > session.start && closed <= session.end && closed <= now;
      },
    ),
    sessionPnl = sessionClosed.reduce((sum, trade) => sum + trade.pnl, 0),
    remainingTarget = Math.max(target - sessionPnl, 0),
    currentTime = now.toTimeString().slice(0, 5),
    sourceLabel = dailyOverride ? "Theo plan ngày" : "Theo mục tiêu Level";
  const metrics = [
    ["Vốn đầu phiên 08:00", money(sessionStartCapital), "Dùng để chốt Level gốc"],
    ["Vốn hiện tại", money(currentCapital), "Chỉ tính lại sau Max Drawdown ngày"],
    ["Target phiên", money(target), sourceLabel],
    ["P&L từ 08:00", signedMoney(sessionPnl), `${sessionClosed.length} lệnh đã đóng`],
    ["Target còn lại", money(remainingTarget), target ? `${Math.min(Math.max((sessionPnl / target) * 100, 0), 100).toFixed(1)}% hoàn thành` : "Chưa đặt Target"],
    ["Max Drawdown", money(maxDrawdown), sourceLabel],
  ];
  const basePhases = [level.p1, level.p2, level.p3].map(
    (phase) => phase || emptyPhase(),
  );
  const slotWindows = basePhases.map((phase) => phaseWindow(session.start, phase)),
    sequence = [],
    phaseStates = [];
  let phaseIndex = 0,
    activeSelection = selected,
    activeLevel = level,
    phases = basePhases,
    pauseUntil = null,
    sessionRiskAlreadyHit = false,
    dayRiskAnchor = session.start;
  slotWindows.forEach((plannedWindow, slotIndex) => {
    if (pauseUntil && plannedWindow && plannedWindow.start >= pauseUntil) {
      const recalculatedCapital = capitalAt(plannedWindow.start);
      activeSelection = levelForCapital(ordered, recalculatedCapital);
      activeLevel = activeSelection.level;
      phases = [activeLevel.p1, activeLevel.p2, activeLevel.p3].map(
        (phase) => phase || emptyPhase(),
      );
      pauseUntil = null;
      sessionRiskAlreadyHit = false;
      dayRiskAnchor = plannedWindow.start;
    }
    const previous = phaseStates[slotIndex - 1],
      previousWasRepeated =
        previous && previous.slotIndex > 0 && sequence[slotIndex - 2] === previous.phaseIndex,
      immediateStart =
        previousWasRepeated && previous?.performance.passAt
          ? nextMinute(previous.performance.passAt)
          : null,
      hasRemainingWindow =
        immediateStart && previous.window && immediateStart < previous.window.end,
      window = hasRemainingWindow
        ? { start: immediateStart, end: previous.window.end }
        : plannedWindow,
      isRepeated = slotIndex > 0 && sequence[slotIndex - 1] === phaseIndex,
      phase = phases[phaseIndex],
      passTarget =
        phase.target_expect_from ??
        phase.target_total ??
        phase.target_expect_to ??
        null,
      activeDailyMaxDrawdown =
        dailyOverride?.max_drawdown ?? activeLevel.max_drawdown ?? null,
      dailyRisk = cumulativeRiskFailure(
        dayRiskAnchor,
        window,
        activeDailyMaxDrawdown,
        now,
      ),
      performance = phaseTradePerformance(
        phase,
        window,
        now,
        passTarget,
        { stopOnPass: isRepeated, stopAt: dailyRisk.riskFailedAt },
      ),
      sessionRiskFailed =
        !sessionRiskAlreadyHit &&
        dailyRisk.riskFailedAt != null,
      riskFailed =
        performance.riskFailedAt != null,
      passed = performance.passAt != null;
    let status = "failed";
    if (sessionRiskFailed) status = "session-risk-failed";
    else if (riskFailed) status = "risk-failed";
    else if (passed) status = "passed";
    else if (!window) status = "unconfigured";
    else if (now < window.start) status = "waiting";
    else if (now <= window.end) status = "active";
    sequence.push(phaseIndex);
    phaseStates.push({
      phase,
      phaseIndex,
      slotIndex,
      window,
      performance,
      passTarget,
      passed,
      riskFailed,
      sessionRiskFailed,
      sessionRiskFailedAt: dailyRisk.riskFailedAt,
      activeLevel,
      activeLevelIndex: activeSelection.index,
      activeDailyMaxDrawdown,
      overPosition:
        phase.max_position != null &&
        performance.entries > Number(phase.max_position),
      status,
    });
    if (sessionRiskFailed) {
      const nextPlannedWindow = slotWindows[slotIndex + 1];
      pauseUntil = nextPlannedWindow?.start || session.end;
      sessionRiskAlreadyHit = true;
      phaseIndex = Math.min(phaseIndex + 1, phases.length - 1);
    } else if (passed) {
      phaseIndex = Math.min(phaseIndex + 1, phases.length - 1);
    }
  });
  const currentPhaseState =
    [...phaseStates]
      .reverse()
      .find((item) => item.window && now >= item.window.start) ||
    phaseStates[0],
    currentLevelLabel = currentPhaseState
      ? `L${currentPhaseState.activeLevel.level || currentPhaseState.activeLevelIndex + 1}`
      : `L${level.level || selected.index + 1}`;
  $("#dailyTradingPlanLevel").textContent = currentLevelLabel;
  const statusLabels = {
    passed: "Đã pass",
    active: "Đang thực hiện",
    waiting: "Chờ khung giờ",
    failed: "Chưa đạt Target",
    "session-risk-failed": "Dừng ngày",
    "risk-failed": "Fail Max Drawdown",
    unconfigured: "Chưa cấu hình",
  },
    sequenceLabel = sequence.map((index) => `P${index + 1}`).join(" → "),
    hasRepeatedPhase = sequence.some(
      (item, index) => index > 0 && item === sequence[index - 1],
    ),
    phaseAlerts = phaseStates.flatMap(
      ({
        phase,
        phaseIndex,
        slotIndex,
        riskFailed,
        sessionRiskFailed,
        activeDailyMaxDrawdown,
        overPosition,
      }) => {
        const label = `Lượt ${slotIndex + 1} · P${phaseIndex + 1}`,
          nextStart =
            phaseStates[slotIndex + 1]?.window?.start ||
            slotWindows[slotIndex + 1]?.start ||
            session.end,
          alerts = [];
        if (sessionRiskFailed)
          alerts.push(
            `<div class="daily-phase-alert danger"><strong>${label}: Đã chạm Max Drawdown ngày ${money(activeDailyMaxDrawdown)}.</strong><span>Dừng giao dịch, nghỉ ngơi và chờ P tiếp theo để tính lại vốn áp dụng Level.</span><span>P tiếp theo bắt đầu sau <b data-countdown-to="${nextStart.getTime()}"></b></span></div>`,
          );
        if (riskFailed)
          alerts.push(
            `<div class="daily-phase-alert danger"><strong>${label}: Đã chạm Max Drawdown ${money(phase.max_drawdown)}.</strong><span>Hãy nghỉ ngơi, xem lại chiến lược và lên plan cho phase tiếp theo.</span><span>Phase tiếp theo bắt đầu sau <b data-countdown-to="${nextStart.getTime()}"></b></span></div>`,
          );
        if (overPosition)
          alerts.push(
            `<div class="daily-phase-alert warning"><strong>${label}: Bạn đã vào quá số lệnh quy định.</strong><span>Hãy dừng mở thêm vị thế trong phase này.</span></div>`,
          );
        return alerts;
      },
    );
  root.innerHTML = `<div class="daily-trading-metrics">${metrics
    .map(
      ([label, value, note]) =>
        `<article><span>${label}</span><strong>${value}</strong><small>${note}</small></article>`,
    )
    .join("")}</div>
    <div class="daily-cap-progress"><div><span>Level gốc từ 08:00</span><strong>L${level.level || selected.index + 1} · ${money(level.cap)}</strong></div><div><span>Level hiện đang áp dụng</span><strong>${currentLevelLabel}</strong></div><div><span>Level có thể áp dụng từ 08:00 phiên sau</span><strong>${next ? `${money(next.level.cap)} · còn ${money(Math.max(Number(next.level.cap) - currentCapital, 0))}` : "Đang ở Level cao nhất"}</strong></div></div>
    <div class="daily-session-heading"><div><p class="eyebrow">Luồng tuần tự</p><h3>${sequenceLabel}</h3></div><span class="muted">${hasRepeatedPhase ? "P chưa pass được lặp lại; khi pass sẽ chuyển sang P tiếp theo" : "Các P đã pass và chuyển tuần tự"} · ${currentTime}</span></div>
    ${phaseAlerts.length ? `<div class="daily-flow-alerts">${phaseAlerts.join("")}</div>` : ""}
    <div class="daily-session-grid">${phaseStates
      .map(
        ({
          phase,
          phaseIndex,
          slotIndex,
          window,
          performance,
          passTarget,
          status,
          sessionRiskFailedAt,
          activeLevel,
          activeLevelIndex,
        }) => {
        const active = status === "active",
          repeated = slotIndex > 0 && sequence[slotIndex - 1] === phaseIndex,
          displayEnd =
            (repeated && performance.passAt) ||
            sessionRiskFailedAt ||
            performance.riskFailedAt ||
            window?.end,
          instruments = Object.entries(phase.instruments || {})
            .map(
              ([symbol, item]) =>
                `<span>${symbol === "SP500" ? "S&P500" : symbol}: ${item.size ?? "—"}</span>`,
            )
            .join("");
        return `<article class="daily-session-card phase-${status}${active ? " active-session" : ""}"><div class="daily-session-title"><strong>Lượt ${slotIndex + 1} · P${phaseIndex + 1}${repeated ? " (Lặp lại)" : ""}</strong><span>${statusLabels[status]}</span></div><h3>${window ? `${phaseClock(window.start)} – ${phaseClock(displayEnd, true)}` : "Chưa có khung giờ"}</h3><dl><div><dt>Level áp dụng</dt><dd>L${activeLevel.level || activeLevelIndex + 1}</dd></div><div><dt>Mốc pass</dt><dd>${money(passTarget)}</dd></div><div><dt>P&L phase</dt><dd class="${performance.pnl > 0 ? "positive" : performance.pnl < 0 ? "negative" : ""}">${signedMoney(performance.pnl)}</dd></div><div><dt>Đỉnh P&L</dt><dd>${signedMoney(performance.peak)}</dd></div><div><dt>Đáy P&L</dt><dd>${signedMoney(performance.trough)}</dd></div><div><dt>Số lệnh vào</dt><dd>${performance.entries} / ${phase.max_position ?? "—"}</dd></div><div><dt>Số lệnh đóng</dt><dd>${performance.trades}</dd></div><div><dt>Max Drawdown P</dt><dd>${money(phase.max_drawdown)}</dd></div></dl><div class="daily-session-sizes">${instruments || "Chưa cấu hình sản phẩm"}</div><p>${escapeHtml(phase.strategy || "Chưa có ghi chú chiến lược.")}</p></article>`;
      })
      .join("")}</div>`;
  updateDailyPlanCountdowns(now);
}
function renderLevels() {
  $("#levelTableBody").innerHTML = state.levels
    .map((level, index) => {
      const phases = [
        level.p1 || emptyPhase(),
        level.p2 || emptyPhase(),
        level.p3 || emptyPhase(),
      ];
      const actions = `<div class="row-actions level-actions"><button class="icon-button edit-level" data-index="${index}" type="button" aria-label="Sửa Level" title="Sửa">✎</button><button class="icon-button clone-level" data-index="${index}" type="button" aria-label="Clone Level" title="Clone">⧉</button><button class="icon-button move-level-up" data-index="${index}" type="button" aria-label="Đưa lên" title="Đưa lên">↑</button><button class="icon-button move-level-down" data-index="${index}" type="button" aria-label="Đưa xuống" title="Đưa xuống">↓</button><button class="icon-button delete-level" data-index="${index}" type="button" aria-label="Xóa Level" title="Xóa">×</button></div>`;
      return `<tr class="level-summary-row"><td rowspan="4" class="level-number">L${index + 1}</td><td rowspan="4" class="level-cap">${money(level.cap)}</td><td rowspan="4" class="level-goals"><div><span>Target Expect</span><strong>${money(level.target_expect)}</strong></div><div><span>Max Drawdown</span><strong>${money(level.max_drawdown)}</strong></div><div><span>Standard Size</span><strong>${level.standard_size ?? "—"}</strong></div></td>${phases.map((phase, phaseIndex) => `<td class="phase-time-summary"><div class="phase-time-content"><span>${phaseTime(phase)}</span>${phaseInfo(phase, `P${phaseIndex + 1}`)}</div></td>`).join("")}<td rowspan="4">${actions}</td></tr>
      <tr class="level-detail-row">${phases.map((phase) => `<td><span>Target Expect:</span> <strong>${targetExpect(phase)}</strong></td>`).join("")}</tr>
      <tr class="level-detail-row">${phases.map((phase) => `<td><span>Max Drawdown:</span> <strong>${money(phase.max_drawdown)}</strong></td>`).join("")}</tr>
      <tr class="level-detail-row">${phases.map((phase) => `<td><span>Max Position:</span> <strong>${phase.max_position ?? "—"}</strong></td>`).join("")}</tr>`;
    })
    .join("");
  $("#levelEmpty").classList.toggle("hidden", state.levels.length > 0);
  $(".level-table-wrap").classList.toggle("hidden", state.levels.length === 0);
  $$(".edit-level").forEach((button) =>
    button.addEventListener("click", () =>
      openLevel(Number(button.dataset.index)),
    ),
  );
  $$(".clone-level").forEach((button) =>
    button.addEventListener("click", () =>
      cloneLevel(Number(button.dataset.index)),
    ),
  );
  $$(".move-level-up").forEach((button) =>
    button.addEventListener("click", () =>
      moveLevel(Number(button.dataset.index), -1),
    ),
  );
  $$(".move-level-down").forEach((button) =>
    button.addEventListener("click", () =>
      moveLevel(Number(button.dataset.index), 1),
    ),
  );
  $$(".delete-level").forEach((button) =>
    button.addEventListener("click", () =>
      deleteLevel(Number(button.dataset.index)),
    ),
  );
}
function collectPhase(root) {
  const instruments = {};
  $$(".instrument-row", root).forEach(
    (row) =>
      (instruments[row.dataset.symbol] = {
        size: parseNumberValue($('[data-field="size"]', row).value),
        stop_loss_usd: parseNumberValue($('[data-field="stop_loss_usd"]', row).value),
        take_profit_usd: parseNumberValue($('[data-field="take_profit_usd"]', row).value),
      }),
  );
  return {
    entry_start: $('[data-field="entry_start"]', root).value,
    entry_end: $('[data-field="entry_end"]', root).value,
    target_expect_from: parseNumberValue($('[data-field="target_expect_from"]', root).value),
    target_expect_to: parseNumberValue($('[data-field="target_expect_to"]', root).value),
    max_drawdown: parseNumberValue($('[data-field="max_drawdown"]', root).value),
    max_position: parseNumberValue($('[data-field="max_position"]', root).value),
    strategy: $('[data-field="strategy"]', root).value,
    instruments,
  };
}
async function persistLevels(message = "Đã lưu Overview") {
  const result = await api("/api/trading/levels", {
    method: "PUT",
    body: JSON.stringify({ levels: state.levels }),
  });
  state.levels = result.levels;
  renderLevels();
  renderDailyTradingPlan();
  showToast(message);
}
function openLevel(index = -1) {
  const level = index >= 0 ? state.levels[index] : null;
  $("#levelForm").reset();
  $("#levelId").value = level?.id || "";
  $("#levelDialogTitle").textContent = level
    ? `Sửa Level L${index + 1}`
    : "Thêm Level";
  $("#levelCap").value = level?.cap ?? "";
  $("#levelTargetExpect").value = level?.target_expect ?? "";
  $("#levelMaxDrawdown").value = level?.max_drawdown ?? "";
  $("#levelStandardSize").value = level?.standard_size ?? "";
  $("#levelPhaseForms").innerHTML = ["p1", "p2", "p3"]
    .map((name) => phaseForm(name, level?.[name] || emptyPhase()))
    .join("");
  $("#levelDialog").showModal();
}
async function moveLevel(index, offset) {
  const destination = index + offset;
  if (destination < 0 || destination >= state.levels.length) return;
  [state.levels[index], state.levels[destination]] = [
    state.levels[destination],
    state.levels[index],
  ];
  try {
    await persistLevels("Đã sắp xếp Level");
  } catch (error) {
    showToast(error.message, true);
    await loadJournal();
  }
}
async function cloneLevel(index) {
  const previous = [...state.levels],
    cloned = JSON.parse(JSON.stringify(state.levels[index]));
  cloned.id = newId();
  state.levels.splice(index + 1, 0, cloned);
  try {
    await persistLevels(`Đã clone Level L${index + 1}`);
  } catch (error) {
    state.levels = previous;
    renderLevels();
    showToast(error.message, true);
  }
}
async function deleteLevel(index) {
  if (!confirm(`Xóa Level L${index + 1}?`)) return;
  const previous = state.levels;
  state.levels = state.levels.filter((_, itemIndex) => itemIndex !== index);
  try {
    await persistLevels("Đã xóa Level");
  } catch (error) {
    state.levels = previous;
    renderLevels();
    showToast(error.message, true);
  }
}

async function loadCashFlowsSafely() {
  try {
    return await api("/api/trading/cash-flows");
  } catch (_) {
    return { cash_flows: [] };
  }
}

async function loadJournal() {
  const [settings, levels, dailyPlanData, tradeData, cashFlowData] = await Promise.all([
    api("/api/trading/settings"),
    api("/api/trading/levels"),
    api("/api/trading/daily-plans"),
    api("/api/trading/trades"),
    loadCashFlowsSafely(),
  ]);
  state.settings = settings;
  state.levels = levels.levels;
  state.dailyPlans = dailyPlanData.daily_plans;
  state.trades = tradeData.trades;
  state.cashFlows = cashFlowData.cash_flows;
  state.currentCapital = tradeData.current_cap;
  $("#initialCap").value = settings.initial_cap;
  $("#contractXau").value = settings.contract_sizes.XAU;
  $("#contractNas").value = settings.contract_sizes.NAS100;
  $("#contractSp").value = settings.contract_sizes.SP500;
  renderLevels();
  renderDailyPlanCalendar();
  renderDailyTradingPlan();
  renderHistory();
  renderCashFlows();
  renderReport();
}
$("#saveSettingsBtn").addEventListener("click", async () => {
  try {
    state.settings = await api("/api/trading/settings", {
      method: "PUT",
      body: JSON.stringify({
        initial_cap: readNumber("#initialCap"),
        contract_sizes: {
          XAU: readNumber("#contractXau"),
          NAS100: readNumber("#contractNas"),
          SP500: readNumber("#contractSp"),
        },
      }),
    });
    await loadTrades();
    showToast("Đã lưu cấu hình");
  } catch (error) {
    showToast(error.message, true);
  }
});
$("#toggleSettingsBtn").addEventListener("click", (event) => {
  const content = $("#settingsContent"),
    expanded = event.currentTarget.getAttribute("aria-expanded") === "true";
  content.classList.toggle("hidden", expanded);
  event.currentTarget.setAttribute("aria-expanded", String(!expanded));
  event.currentTarget.setAttribute(
    "aria-label",
    expanded ? "Mở cấu hình" : "Thu gọn cấu hình",
  );
  event.currentTarget.textContent = expanded ? "+" : "−";
});
$("#addLevelBtn").addEventListener("click", () => openLevel());
$("#closeLevelDialogBtn").addEventListener("click", () =>
  $("#levelDialog").close(),
);
$("#cancelLevelBtn").addEventListener("click", () => $("#levelDialog").close());
$("#levelForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = $("#levelId").value,
    existingIndex = state.levels.findIndex((level) => level.id === id);
  const level = {
    id: id || newId(),
    cap: readNumber("#levelCap"),
    target_expect: readNumber("#levelTargetExpect"),
    max_drawdown: readNumber("#levelMaxDrawdown"),
    standard_size: readNumber("#levelStandardSize"),
    p1: collectPhase($('[data-phase="p1"]', $("#levelPhaseForms"))),
    p2: collectPhase($('[data-phase="p2"]', $("#levelPhaseForms"))),
    p3: collectPhase($('[data-phase="p3"]', $("#levelPhaseForms"))),
  };
  const previous = [...state.levels];
  if (existingIndex >= 0) state.levels[existingIndex] = level;
  else state.levels.push(level);
  try {
    await persistLevels(
      existingIndex >= 0 ? "Đã cập nhật Level" : "Đã thêm Level",
    );
    $("#levelDialog").close();
  } catch (error) {
    state.levels = previous;
    renderLevels();
    showToast(error.message, true);
  }
});

function bucketKey(openedAt, bucket) {
  const date = new Date(openedAt);
  const hours =
    bucket === "4h"
      ? Math.floor(date.getHours() / 4) * 4
      : bucket === "1d"
        ? 0
        : date.getHours();
  const day = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  return bucket === "1d" ? day : `${day} ${String(hours).padStart(2, "0")}:00`;
}
function filteredTrades(startSelector, endSelector) {
  const start = $(startSelector).value,
    end = $(endSelector).value;
  return state.trades.filter((trade) => {
    const day = trade.opened_at.slice(0, 10);
    return (!start || day >= start) && (!end || day <= end);
  });
}
function holdingLabel(minutes) {
  if (minutes == null) return "—";
  if (minutes < 60) return `${Math.round(minutes)} phút`;
  const hours = minutes / 60;
  return hours < 24
    ? `${hours.toFixed(1)} giờ`
    : `${(hours / 24).toFixed(1)} ngày`;
}
function median(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b),
    middle = Math.floor(sorted.length / 2);
  return sorted.length % 2
    ? sorted[middle]
    : (sorted[middle - 1] + sorted[middle]) / 2;
}
function analysisSeries(closed) {
  let cap = Number(state.settings?.initial_cap || 0);
  return [...closed]
    .sort(
      (a, b) =>
        a.closed_at.localeCompare(b.closed_at) ||
        a.created_at.localeCompare(b.created_at) ||
        a.id.localeCompare(b.id),
    )
    .map((trade) => ({ ...trade, analysis_cap: (cap += trade.pnl) }));
}
function drawdown(closed) {
  if (!closed.length) return { amount: 0, percent: 0 };
  let peak = Number(state.settings?.initial_cap || 0),
    best = { amount: 0, percent: 0 };
  closed.forEach((trade) => {
    peak = Math.max(peak, trade.analysis_cap);
    const amount = peak - trade.analysis_cap,
      percent = peak > 0 ? (amount / peak) * 100 : 0;
    if (percent > best.percent) best = { amount, percent };
  });
  return best;
}
function barChart(entries) {
  if (!entries.length) return `<div class="chart-empty">Chưa có dữ liệu</div>`;
  const width = 700,
    height = 210,
    pad = 28,
    max = Math.max(...entries.map((item) => item[1]), 1),
    slot = (width - pad * 2) / entries.length;
  return `<svg viewBox="0 0 ${width} ${height}" role="img">${entries
    .map(([label, value], index) => {
      const h = (value / max) * 145,
        x = pad + index * slot + slot * 0.15,
        y = 165 - h;
      return `<g><rect x="${x}" y="${y}" width="${slot * 0.7}" height="${h}" rx="4"/><text x="${x + slot * 0.35}" y="${y - 6}" text-anchor="middle">${value}</text><text x="${x + slot * 0.35}" y="190" text-anchor="middle">${escapeHtml(label.slice(5))}</text></g>`;
    })
    .join("")}</svg>`;
}
function lineChart(trades) {
  if (!trades.length) return `<div class="chart-empty">Chưa có dữ liệu</div>`;
  const values = [
    Number(state.settings?.initial_cap || 0),
    ...trades.map((item) => item.analysis_cap),
  ];
  const width = 900,
    height = 230,
    pad = 28,
    min = Math.min(...values),
    max = Math.max(...values),
    range = max - min || 1;
  const points = values
    .map(
      (value, index) =>
        `${pad + (index * (width - pad * 2)) / Math.max(values.length - 1, 1)},${height - pad - ((value - min) / range) * (height - pad * 2)}`,
    )
    .join(" ");
  return `<svg viewBox="0 0 ${width} ${height}" role="img"><polyline points="${points}" fill="none" stroke="var(--accent)" stroke-width="3"/><text x="${pad}" y="18">${escapeHtml(money(max))}</text><text x="${pad}" y="${height - 6}">${escapeHtml(money(min))}</text></svg>`;
}
function outcomeBars(wins, losses, flat) {
  const entries = [
      ["Thắng", wins, "outcome-win"],
      ["Thua", losses, "outcome-loss"],
      ["Hòa", flat, "outcome-flat"],
    ],
    maximum = Math.max(wins, losses, flat, 1);
  return `<svg viewBox="0 0 430 210" role="img">${entries.map(([label, value, className], index) => `<g><text x="10" y="${48 + index * 58}">${label}</text><rect class="${className}" x="70" y="${28 + index * 58}" width="${(value / maximum) * 300}" height="28" rx="6"/><text x="${80 + (value / maximum) * 300}" y="${48 + index * 58}">${value}</text></g>`).join("")}</svg>`;
}
function signedMoney(value) {
  const absolute = money(Math.abs(value));
  return `${value > 0 ? "+" : value < 0 ? "−" : ""}${absolute}`;
}
function localDateValue(date) {
  const offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 10);
}
function applyReportRange(days) {
  const end = new Date(),
    start = new Date();
  start.setDate(end.getDate() - days + 1);
  $("#reportStart").value = localDateValue(start);
  $("#reportEnd").value = localDateValue(end);
  $("#reportCustomRange").classList.add("hidden");
  $$("[data-report-days]").forEach((button) =>
    button.classList.toggle(
      "active",
      Number(button.dataset.reportDays) === days,
    ),
  );
  $("#customReportRange").classList.remove("active");
}
function renderPnlCalendar() {
  const year = state.reportMonth.getFullYear(),
    month = state.reportMonth.getMonth();
  $("#reportMonthLabel").textContent =
    `${year}-${String(month + 1).padStart(2, "0")}`;
  const daily = {};
  state.trades
    .filter((trade) => trade.pnl != null && trade.closed_at)
    .forEach((trade) => {
      const key = trade.closed_at.slice(0, 10),
        date = new Date(`${key}T00:00`);
      if (date.getFullYear() === year && date.getMonth() === month)
        daily[key] = (daily[key] || 0) + trade.pnl;
    });
  const firstOffset = (new Date(year, month, 1).getDay() + 6) % 7,
    daysInMonth = new Date(year, month + 1, 0).getDate(),
    cells = [];
  for (let index = 0; index < firstOffset; index += 1)
    cells.push(`<div class="calendar-day calendar-blank"></div>`);
  for (let day = 1; day <= daysInMonth; day += 1) {
    const key = `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`,
      pnl = daily[key] || 0;
    cells.push(
      `<div class="calendar-day ${pnl > 0 ? "profit-day" : pnl < 0 ? "loss-day" : "flat-day"}"><strong>${day}</strong><span>${pnl > 0 ? "+" : ""}${pnl.toFixed(2)}</span></div>`,
    );
  }
  $("#reportCalendar").innerHTML = cells.join("");

  const monthPrefix = `${year}-${String(month + 1).padStart(2, "0")}`,
    monthTrades = state.trades.filter((trade) =>
      trade.opened_at.startsWith(monthPrefix),
    ),
    monthClosed = state.trades.filter(
      (trade) => trade.pnl != null && trade.closed_at?.startsWith(monthPrefix),
    ),
    monthPnl = monthClosed.reduce((sum, trade) => sum + trade.pnl, 0),
    monthWins = monthClosed.filter((trade) => trade.pnl > 0).length;
  const initialCap = Number(state.settings?.initial_cap || 0),
    roi = initialCap ? (monthPnl / initialCap) * 100 : 0;
  const allClosed = state.trades
    .filter((trade) => trade.cap_after != null)
    .sort(
      (a, b) =>
        a.closed_at.localeCompare(b.closed_at) ||
        a.created_at.localeCompare(b.created_at) ||
        a.id.localeCompare(b.id),
    );
  const currentCapital =
      state.currentCapital ??
      (allClosed.length
        ? allClosed[allClosed.length - 1].cap_after
        : initialCap),
    allOpen = state.trades.filter((trade) => trade.pnl == null).length;
  $("#reportSummary").innerHTML = [
    ["P&L giao dịch tháng ($)", signedMoney(monthPnl), monthPnl],
    ["ROI", `${roi.toFixed(2)}%`, roi],
    [
      "Tỷ lệ thắng",
      `${monthClosed.length ? ((monthWins / monthClosed.length) * 100).toFixed(2) : "0.00"}%`,
      null,
    ],
    ["Tổng vị thế", monthTrades.length, null],
    ["Vốn còn lại", money(currentCapital), currentCapital - initialCap],
    ["Lệnh đang mở", allOpen, null],
  ]
    .map(
      ([label, value, tone]) =>
        `<div><span>${label}</span><strong class="${tone > 0 ? "positive" : tone < 0 ? "negative" : ""}">${value}</strong></div>`,
    )
    .join("");
}

function renderDailyPlanCalendar() {
  const year = state.planMonth.getFullYear(),
    month = state.planMonth.getMonth(),
    monthPrefix = `${year}-${String(month + 1).padStart(2, "0")}`;
  $("#planMonthLabel").textContent = monthPrefix;
  const firstOffset = (new Date(year, month, 1).getDay() + 6) % 7,
    daysInMonth = new Date(year, month + 1, 0).getDate(),
    cells = [];
  for (let index = 0; index < firstOffset; index += 1)
    cells.push(`<div class="calendar-day calendar-blank"></div>`);
  for (let day = 1; day <= daysInMonth; day += 1) {
    const key = `${monthPrefix}-${String(day).padStart(2, "0")}`,
      plan = state.dailyPlans[key],
      hasPlan = plan != null,
      isToday = key === localToday(),
      isSelected = key === state.selectedPlanDate;
    cells.push(
      `<button type="button" class="calendar-day daily-plan-day${hasPlan ? " has-plan" : ""}${isToday ? " today" : ""}${isSelected ? " selected" : ""}" data-date="${key}" aria-label="Xem plan ngày ${day}"><strong>${day}</strong><span>${hasPlan ? `+${Number(plan.expected_profit).toFixed(2)} $` : "Chưa đặt"}</span></button>`,
    );
  }
  $("#dailyPlanCalendar").innerHTML = cells.join("");
  $$(".daily-plan-day").forEach((button) =>
    button.addEventListener("click", () => selectDailyPlan(button.dataset.date)),
  );
  renderDailyPlanDetail();
}

function selectDailyPlan(date) {
  state.selectedPlanDate = date;
  state.editingDailyPlan = state.dailyPlans[date] == null;
  renderDailyPlanCalendar();
}

function dailyPlanDateLabel(date) {
  return new Date(`${date}T00:00`).toLocaleDateString("vi-VN", {
    weekday: "long",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

function renderDailyPlanDetail() {
  const root = $("#dailyPlanDetail"),
    date = state.selectedPlanDate;
  if (!date) {
    root.innerHTML = "";
    root.classList.add("is-empty");
    return;
  }
  root.classList.remove("is-empty");
  const plan = state.dailyPlans[date];
  if (plan && !state.editingDailyPlan) {
    root.innerHTML = `<div class="daily-plan-detail-heading"><div><p class="eyebrow">Chi tiết ngày</p><h3>${escapeHtml(dailyPlanDateLabel(date))}</h3></div><button id="editDailyPlanBtn" type="button" class="button secondary small">Sửa</button></div>
      <div class="daily-plan-detail-list">
        <div><span>Số tiền Target</span><strong>${money(plan.expected_profit)}</strong></div>
        <div><span>Khối lượng lệnh</span><strong>${plan.position_size ?? "—"}</strong></div>
        <div><span>Max Drawdown</span><strong>${money(plan.max_drawdown)}</strong></div>
      </div>
      <button id="deleteDailyPlanBtn" type="button" class="button danger small">Xóa plan ngày</button>`;
    $("#editDailyPlanBtn").addEventListener("click", () => {
      state.editingDailyPlan = true;
      renderDailyPlanDetail();
    });
    $("#deleteDailyPlanBtn").addEventListener("click", deleteSelectedDailyPlan);
    return;
  }
  root.innerHTML = `<div class="daily-plan-detail-heading"><div><p class="eyebrow">${plan ? "Sửa plan" : "Tạo plan mới"}</p><h3>${escapeHtml(dailyPlanDateLabel(date))}</h3></div></div>
    <form id="dailyPlanForm" class="daily-plan-inline-form">
      <label>Số tiền Target ($)<input id="dailyPlanExpectedProfit" type="number" min="0" step="any" value="${plan?.expected_profit ?? ""}" required></label>
      <label>Khối lượng lệnh<input id="dailyPlanPositionSize" type="number" min="0.000001" step="any" value="${plan?.position_size ?? ""}" required></label>
      <label>Max Drawdown ($)<input id="dailyPlanMaxDrawdown" type="number" min="0" step="any" value="${plan?.max_drawdown ?? ""}" required></label>
      <div class="daily-plan-form-actions"><button id="cancelDailyPlanBtn" type="button" class="button secondary">Hủy</button><button type="submit" class="button primary">${plan ? "Lưu thay đổi" : "Tạo plan"}</button></div>
    </form>`;
  $("#dailyPlanForm").addEventListener("submit", saveSelectedDailyPlan);
  $("#cancelDailyPlanBtn").addEventListener("click", () => {
    if (plan) state.editingDailyPlan = false;
    else state.selectedPlanDate = null;
    renderDailyPlanCalendar();
  });
}

async function saveSelectedDailyPlan(event) {
  event.preventDefault();
  const date = state.selectedPlanDate;
  try {
    const result = await api("/api/trading/daily-plans", {
      method: "PUT",
      body: JSON.stringify({
        date,
        expected_profit: readNumber("#dailyPlanExpectedProfit"),
        position_size: readNumber("#dailyPlanPositionSize"),
        max_drawdown: readNumber("#dailyPlanMaxDrawdown"),
      }),
    });
    state.dailyPlans[result.date] = {
      expected_profit: result.expected_profit,
      position_size: result.position_size,
      max_drawdown: result.max_drawdown,
    };
    state.editingDailyPlan = false;
    renderDailyPlanCalendar();
    renderDailyTradingPlan();
    showToast("Đã lưu plan theo ngày");
  } catch (error) {
    showToast(error.message, true);
  }
}

async function deleteSelectedDailyPlan() {
  const date = state.selectedPlanDate;
  try {
    await api(`/api/trading/daily-plans/${date}`, { method: "DELETE" });
    delete state.dailyPlans[date];
    state.selectedPlanDate = null;
    state.editingDailyPlan = false;
    renderDailyPlanCalendar();
    renderDailyTradingPlan();
    showToast("Đã xóa plan ngày");
  } catch (error) {
    showToast(error.message, true);
  }
}
function renderSymbolRanking(trades) {
  const totals = { XAU: 0, NAS100: 0, SP500: 0 };
  trades
    .filter((trade) => trade.pnl != null)
    .forEach((trade) => (totals[trade.symbol] += trade.pnl));
  const rows = Object.entries(totals).sort((a, b) => b[1] - a[1]),
    maximum = Math.max(...rows.map(([, value]) => Math.abs(value)), 1);
  $("#symbolRanking").innerHTML = rows
    .map(
      ([symbol, value]) =>
        `<div class="ranking-row"><strong>${symbol === "SP500" ? "S&P500" : symbol}</strong><progress class="${value >= 0 ? "ranking-positive" : "ranking-negative"}" max="${maximum}" value="${Math.abs(value)}"></progress><span class="${value > 0 ? "positive" : value < 0 ? "negative" : ""}">${signedMoney(value)}</span></div>`,
    )
    .join("");
}
function renderHistory() {
  const filtered = filteredTrades("#historyStart", "#historyEnd"),
    bucket = $("#historyBucket").value;
  const totalPages = Math.max(
    1,
    Math.ceil(filtered.length / state.historyPageSize),
  );
  state.historyPage = Math.min(Math.max(state.historyPage, 1), totalPages);
  const startIndex = (state.historyPage - 1) * state.historyPageSize,
    trades = filtered.slice(startIndex, startIndex + state.historyPageSize);
  const keys = [
      ...new Set(filtered.map((trade) => bucketKey(trade.opened_at, bucket))),
    ].sort(),
    colorByKey = Object.fromEntries(keys.map((key, index) => [key, index % 6]));
  $("#tradeTableBody").innerHTML = trades
    .map((trade) => {
      const opened = new Date(trade.opened_at),
        closedAt = trade.closed_at ? new Date(trade.closed_at) : null;
      return `<tr class="bucket-${colorByKey[bucketKey(trade.opened_at, bucket)]}"><td>${opened.toLocaleDateString("vi-VN")}</td><td>${opened.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}</td><td><code>${trade.symbol === "SP500" ? "S&P500" : trade.symbol}</code></td><td><span class="direction ${trade.direction}">${trade.direction.toUpperCase()}</span></td><td>${trade.size}</td><td>${trade.open_price}</td><td>${closedAt ? closedAt.toLocaleString("vi-VN", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—"}</td><td>${trade.close_price ?? "—"}</td><td>${money(trade.fee)}</td><td class="${trade.pnl > 0 ? "positive" : trade.pnl < 0 ? "negative" : ""}">${money(trade.pnl)}</td><td>${money(trade.cap_after)}</td><td class="note-cell">${escapeHtml(trade.note || "—")}</td><td><div class="row-actions"><button class="button secondary small edit-trade" data-id="${trade.id}">Sửa</button><button class="button danger small delete-trade" data-id="${trade.id}">Xóa</button></div></td></tr>`;
    })
    .join("");
  $("#tradeEmpty").classList.toggle("hidden", filtered.length > 0);
  $(".trade-table-wrap").classList.toggle("hidden", filtered.length === 0);
  $("#historyPageInfo").textContent = filtered.length
    ? `${startIndex + 1}–${Math.min(startIndex + state.historyPageSize, filtered.length)} / ${filtered.length} record · Trang ${state.historyPage}/${totalPages}`
    : "0 record";
  $("#previousHistoryPage").disabled = state.historyPage <= 1;
  $("#nextHistoryPage").disabled = state.historyPage >= totalPages;
  $("#historyPageSize").value = String(state.historyPageSize);
  $$(".edit-trade").forEach((button) =>
    button.addEventListener("click", () =>
      openTrade(state.trades.find((trade) => trade.id === button.dataset.id)),
    ),
  );
  $$(".delete-trade").forEach((button) =>
    button.addEventListener("click", () => deleteTrade(button.dataset.id)),
  );
}
function renderCashFlows() {
  $("#cashFlowTableBody").innerHTML = state.cashFlows
    .map((item) => {
      const [date, time] = localParts(item.occurred_at),
        isDeposit = item.direction === "deposit";
      return `<tr><td>${new Date(`${date}T00:00`).toLocaleDateString("vi-VN")}</td><td>${escapeHtml(time.slice(0, 5))}</td><td><span class="direction ${isDeposit ? "buy" : "sell"}">${isDeposit ? "NẠP" : "RÚT"}</span></td><td class="${isDeposit ? "positive" : "negative"}">${isDeposit ? "+" : "−"}${money(item.amount)}</td><td><div class="row-actions"><button class="button secondary small edit-cash-flow" data-id="${item.id}">Sửa</button><button class="button danger small delete-cash-flow" data-id="${item.id}">Xóa</button></div></td></tr>`;
    })
    .join("");
  $("#cashFlowEmpty").classList.toggle("hidden", state.cashFlows.length > 0);
  $(".cash-flow-table-wrap").classList.toggle(
    "hidden",
    state.cashFlows.length === 0,
  );
  $$(".edit-cash-flow").forEach((button) =>
    button.addEventListener("click", () =>
      openCashFlow(
        state.cashFlows.find((item) => item.id === button.dataset.id),
      ),
    ),
  );
  $$(".delete-cash-flow").forEach((button) =>
    button.addEventListener("click", () => deleteCashFlow(button.dataset.id)),
  );
}
function renderReport() {
  const trades = filteredTrades("#reportStart", "#reportEnd"),
    closed = trades.filter((trade) => trade.pnl != null),
    analysisClosed = analysisSeries(closed),
    bucket = $("#reportBucket").value;
  const wins = closed.filter((item) => item.pnl > 0).length,
    losses = closed.filter((item) => item.pnl < 0).length,
    flat = closed.length - wins - losses,
    openCount = trades.length - closed.length,
    holdings = closed.map((item) => item.holding_minutes),
    dd = drawdown(analysisClosed);
  const remainingCapital = analysisClosed.length
    ? analysisClosed[analysisClosed.length - 1].analysis_cap
    : Number(state.settings?.initial_cap || 0);
  $("#journalMetrics").innerHTML = [
    metricCard(
      "Vốn còn lại",
      money(remainingCapital),
      "Cap sau các lệnh đã đóng",
    ),
    metricCard(
      "Lệnh đang mở",
      openCount,
      `${trades.length} lệnh trong phạm vi`,
    ),
    metricCard("Lệnh đã đóng", closed.length, `${wins} thắng · ${losses} thua`),
    metricCard(
      "Thời gian giữ TB",
      holdingLabel(
        holdings.length
          ? holdings.reduce((a, b) => a + b, 0) / holdings.length
          : null,
      ),
      `Trung vị ${holdingLabel(median(holdings))}`,
    ),
    metricCard(
      "P&L",
      money(closed.reduce((sum, item) => sum + item.pnl, 0)),
      `${wins} thắng · ${losses} thua`,
    ),
    metricCard(
      "Max Drawdown",
      money(dd.amount),
      `${dd.percent.toFixed(2)}%`,
      dd.amount ? "danger" : "normal",
    ),
  ].join("");
  const frequency = Object.entries(
    trades.reduce((map, trade) => {
      const key = bucketKey(trade.opened_at, bucket);
      map[key] = (map[key] || 0) + 1;
      return map;
    }, {}),
  ).sort(([a], [b]) => a.localeCompare(b));
  $("#frequencyChart").innerHTML = barChart(frequency);
  $("#outcomeChart").innerHTML = closed.length
    ? outcomeBars(wins, losses, flat)
    : `<div class="chart-empty">Chưa có dữ liệu</div>`;
  $("#equityChart").innerHTML = lineChart(analysisClosed);
  renderPnlCalendar();
  renderSymbolRanking(trades);
}
async function loadTrades() {
  const result = await api("/api/trading/trades");
  state.trades = result.trades;
  state.currentCapital = result.current_cap;
  renderHistory();
  renderReport();
  renderDailyTradingPlan();
}
async function refreshFinancialData() {
  const [tradeData, cashFlowData] = await Promise.all([
    api("/api/trading/trades"),
    loadCashFlowsSafely(),
  ]);
  state.trades = tradeData.trades;
  state.currentCapital = tradeData.current_cap;
  state.cashFlows = cashFlowData.cash_flows;
  renderHistory();
  renderCashFlows();
  renderReport();
  renderDailyTradingPlan();
}
function localParts(value) {
  if (!value) return ["", ""];
  return value.split("T");
}
function localToday() {
  const date = new Date(),
    offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 10);
}
function openTrade(trade = null) {
  $("#tradeForm").reset();
  $("#tradeId").value = trade?.id || "";
  $("#tradeDialogTitle").textContent = trade ? "Sửa lệnh" : "Thêm lệnh";
  const opened = localParts(trade?.opened_at),
    closed = localParts(trade?.closed_at);
  $("#tradeDate").value = opened[0] || localToday();
  $("#tradeOpenTime").value = opened[1]?.slice(0, 5) || "";
  $("#tradeSymbol").value = trade?.symbol || "XAU";
  $("#tradeDirection").value = trade?.direction || "buy";
  $("#tradeSize").value = trade?.size ?? 0.01;
  $("#tradeOpenPrice").value = trade?.open_price ?? "";
  $("#tradeCloseDate").value = closed[0] || "";
  $("#tradeCloseTime").value = closed[1]?.slice(0, 5) || "";
  $("#tradeClosePrice").value = trade?.close_price ?? "";
  $("#tradeFee").value = trade?.fee ?? 0;
  $("#tradeNote").value = trade?.note || "";
  $("#tradeDialog").showModal();
}
function collectTrade() {
  const closedDate = $("#tradeCloseDate").value,
    closedTime = $("#tradeCloseTime").value;
  return {
    opened_at: `${$("#tradeDate").value}T${$("#tradeOpenTime").value}`,
    symbol: $("#tradeSymbol").value,
    direction: $("#tradeDirection").value,
    size: readNumber("#tradeSize"),
    open_price: readNumber("#tradeOpenPrice"),
    closed_at: closedDate && closedTime ? `${closedDate}T${closedTime}` : "",
    close_price: readNumber("#tradeClosePrice"),
    fee: readNumber("#tradeFee"),
    note: $("#tradeNote").value,
  };
}
function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob),
    link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
async function exportTradeCsv() {
  try {
    const response = await fetch("/api/trading/trades.csv");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    await downloadBlob(await response.blob(), "trading-history.csv");
    showToast("Đã output CSV lịch sử vào lệnh");
  } catch (error) {
    showToast(`Không thể output CSV: ${error.message}`, true);
  }
}
async function importTradeCsv(file) {
  if (!file) return;
  try {
    const csv = await file.text();
    const result = await api("/api/trading/trades/import-csv", {
      method: "POST",
      body: JSON.stringify({ csv }),
    });
    await loadTrades();
    showToast(
      `Đã import ${result.imported} lệnh, cập nhật ${result.updated} lệnh`,
    );
  } catch (error) {
    showToast(error.message, true);
  } finally {
    $("#tradeCsvInput").value = "";
  }
}
async function deleteAllTrades() {
  if (!state.trades.length) {
    showToast("Không có lịch sử giao dịch để xóa");
    return;
  }
  if (
    !confirm(
      `Xóa toàn bộ ${state.trades.length} lệnh? Hành động này không thể hoàn tác.`,
    )
  )
    return;
  const confirmation = prompt('Nhập "XOA" để xác nhận xóa toàn bộ lịch sử giao dịch:');
  if (confirmation !== "XOA") {
    showToast("Đã hủy xóa toàn bộ lịch sử giao dịch");
    return;
  }
  try {
    const result = await api("/api/trading/trades", { method: "DELETE" });
    await loadTrades();
    showToast(`Đã xóa ${result.deleted} lệnh`);
  } catch (error) {
    showToast(error.message, true);
  }
}
$("#newTradeBtn").addEventListener("click", () => openTrade());
$("#exportTradeCsvBtn").addEventListener("click", exportTradeCsv);
$("#importTradeCsvBtn").addEventListener("click", () =>
  $("#tradeCsvInput").click(),
);
$("#tradeCsvInput").addEventListener("change", (event) =>
  importTradeCsv(event.target.files?.[0]),
);
$("#deleteAllTradesBtn").addEventListener("click", deleteAllTrades);
$("#closeTradeDialogBtn").addEventListener("click", () =>
  $("#tradeDialog").close(),
);
$("#cancelTradeBtn").addEventListener("click", () => $("#tradeDialog").close());
$("#tradeSymbol").addEventListener("change", (event) => {
  if (!$("#tradeId").value)
    $("#tradeSize").value = event.target.value === "XAU" ? 0.01 : 0.1;
});
$("#tradeForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = $("#tradeId").value;
  try {
    await api(id ? `/api/trading/trades/${id}` : "/api/trading/trades", {
      method: id ? "PUT" : "POST",
      body: JSON.stringify(collectTrade()),
    });
    $("#tradeDialog").close();
    await loadTrades();
    showToast("Đã lưu lệnh");
  } catch (error) {
    showToast(error.message, true);
  }
});
async function deleteTrade(id) {
  if (!confirm("Xóa lệnh này? Cap và Drawdown sẽ được tính lại.")) return;
  try {
    await api(`/api/trading/trades/${id}`, { method: "DELETE" });
    await loadTrades();
    showToast("Đã xóa lệnh");
  } catch (error) {
    showToast(error.message, true);
  }
}
function openCashFlow(item = null) {
  $("#cashFlowForm").reset();
  $("#cashFlowId").value = item?.id || "";
  $("#cashFlowDialogTitle").textContent = item ? "Sửa nạp/rút" : "Thêm nạp/rút";
  const [date, time] = localParts(item?.occurred_at);
  $("#cashFlowDate").value = date || localToday();
  $("#cashFlowTime").value = time?.slice(0, 5) || "";
  $("#cashFlowDirection").value = item?.direction || "deposit";
  $("#cashFlowAmount").value = item?.amount ?? "";
  $("#cashFlowDialog").showModal();
}
$("#newCashFlowBtn").addEventListener("click", () => openCashFlow());
$("#closeCashFlowDialogBtn").addEventListener("click", () =>
  $("#cashFlowDialog").close(),
);
$("#cancelCashFlowBtn").addEventListener("click", () =>
  $("#cashFlowDialog").close(),
);
$("#cashFlowForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = $("#cashFlowId").value;
  const payload = {
    occurred_at: `${$("#cashFlowDate").value}T${$("#cashFlowTime").value}`,
    direction: $("#cashFlowDirection").value,
    amount: readNumber("#cashFlowAmount"),
  };
  try {
    await api(
      id ? `/api/trading/cash-flows/${id}` : "/api/trading/cash-flows",
      { method: id ? "PUT" : "POST", body: JSON.stringify(payload) },
    );
    $("#cashFlowDialog").close();
    await refreshFinancialData();
    showToast("Đã lưu thông tin nạp/rút");
  } catch (error) {
    showToast(error.message, true);
  }
});
async function deleteCashFlow(id) {
  if (!confirm("Xóa thông tin nạp/rút này? Vốn hiện tại sẽ được tính lại."))
    return;
  try {
    await api(`/api/trading/cash-flows/${id}`, { method: "DELETE" });
    await refreshFinancialData();
    showToast("Đã xóa thông tin nạp/rút");
  } catch (error) {
    showToast(error.message, true);
  }
}
$$("#historyStart, #historyEnd, #historyBucket").forEach((input) =>
  input.addEventListener("change", () => {
    state.historyPage = 1;
    renderHistory();
  }),
);
$("#historyPageSize").addEventListener("change", (event) => {
  state.historyPageSize = Number(event.target.value);
  state.historyPage = 1;
  renderHistory();
});
$("#previousHistoryPage").addEventListener("click", () => {
  state.historyPage -= 1;
  renderHistory();
});
$("#nextHistoryPage").addEventListener("click", () => {
  state.historyPage += 1;
  renderHistory();
});
$$("#reportStart, #reportEnd, #reportBucket").forEach((input) =>
  input.addEventListener("change", renderReport),
);
$$("[data-report-days]").forEach((button) =>
  button.addEventListener("click", () => {
    applyReportRange(Number(button.dataset.reportDays));
    renderReport();
  }),
);
$("#customReportRange").addEventListener("click", (event) => {
  $("#reportCustomRange").classList.remove("hidden");
  $$("[data-report-days]").forEach((button) =>
    button.classList.remove("active"),
  );
  event.currentTarget.classList.add("active");
});
$("#previousReportMonth").addEventListener("click", () => {
  state.reportMonth = new Date(
    state.reportMonth.getFullYear(),
    state.reportMonth.getMonth() - 1,
    1,
  );
  renderPnlCalendar();
});
$("#nextReportMonth").addEventListener("click", () => {
  state.reportMonth = new Date(
    state.reportMonth.getFullYear(),
    state.reportMonth.getMonth() + 1,
    1,
  );
  renderPnlCalendar();
});
$("#previousPlanMonth").addEventListener("click", () => {
  state.planMonth = new Date(
    state.planMonth.getFullYear(),
    state.planMonth.getMonth() - 1,
    1,
  );
  state.selectedPlanDate = null;
  state.editingDailyPlan = false;
  renderDailyPlanCalendar();
});
$("#nextPlanMonth").addEventListener("click", () => {
  state.planMonth = new Date(
    state.planMonth.getFullYear(),
    state.planMonth.getMonth() + 1,
    1,
  );
  state.selectedPlanDate = null;
  state.editingDailyPlan = false;
  renderDailyPlanCalendar();
});

const fallbackMarketNews = [
  {
    id: "fed-rate",
    source: "Federal Reserve",
    logo: "FED",
    official: true,
    age: "18 phút trước",
    timestamp: 8,
    market: "forex",
    title:
      "Fed giữ quan điểm thận trọng, thị trường giảm kỳ vọng cắt giảm lãi suất sớm",
    summary:
      "Biên bản mới nhất cho thấy các nhà hoạch định chính sách cần thêm bằng chứng lạm phát hạ nhiệt trước khi điều chỉnh lãi suất.",
    assets: ["USD", "XAUUSD", "EURUSD"],
    sentiment: "negative",
    impact: 9,
    watchlist: true,
    reason:
      "Thông điệp lãi suất của Fed có thể tác động trực tiếp đến lợi suất trái phiếu, đồng USD và giá vàng.",
    up: "Nếu dữ liệu lạm phát yếu hơn dự báo, vàng có thể phục hồi khi kỳ vọng nới lỏng quay lại.",
    down: "USD có thể tiếp tục mạnh lên và gây áp lực lên vàng nếu Fed duy trì lập trường cứng rắn.",
  },
  {
    id: "btc-etf",
    source: "Alpha Vantage",
    logo: "AV",
    official: false,
    age: "37 phút trước",
    timestamp: 7,
    market: "crypto",
    title: "Dòng vốn ETF Bitcoin giao ngay tăng trở lại sau ba phiên rút ròng",
    summary:
      "Nhu cầu từ các quỹ tổ chức cải thiện, trong khi Bitcoin giữ được vùng hỗ trợ quan trọng sau nhịp biến động mạnh.",
    assets: ["BTC", "ETH"],
    sentiment: "positive",
    impact: 7,
    watchlist: true,
    reason:
      "Dòng vốn ETF phản ánh nhu cầu tổ chức và thường có tương quan với động lượng ngắn hạn của Bitcoin.",
    up: "Dòng vốn tiếp tục dương có thể củng cố đà phục hồi và kéo theo nhóm tài sản crypto lớn.",
    down: "Đà tăng có thể thất bại nếu dòng vốn đảo chiều hoặc Bitcoin mất vùng hỗ trợ gần nhất.",
  },
  {
    id: "pce-preview",
    source: "Bureau of Economic Analysis",
    logo: "BEA",
    official: true,
    age: "1 giờ trước",
    timestamp: 6,
    market: "forex",
    title:
      "Thị trường chờ dữ liệu Core PCE của Mỹ trước khi định vị cho tuần mới",
    summary:
      "Chỉ số lạm phát ưa thích của Fed được dự báo hạ nhẹ, nhưng một bất ngờ tăng có thể làm thay đổi kỳ vọng chính sách.",
    assets: ["USD", "XAUUSD", "EURUSD"],
    sentiment: "neutral",
    impact: 10,
    watchlist: true,
    reason:
      "Core PCE là thước đo lạm phát được Fed theo dõi sát và có thể tạo biến động lớn trên nhiều thị trường.",
    up: "Số liệu thấp hơn dự báo có thể hỗ trợ vàng, cổ phiếu và các tài sản rủi ro.",
    down: "Số liệu cao hơn dự báo có thể đẩy lợi suất và USD tăng, gây áp lực lên vàng.",
  },
  {
    id: "gold-demand",
    source: "Alpha Vantage",
    logo: "AV",
    official: false,
    age: "2 giờ trước",
    timestamp: 5,
    market: "commodity",
    title: "Nhu cầu trú ẩn giúp giá vàng ổn định trước loạt dữ liệu kinh tế Mỹ",
    summary:
      "Giá vàng giữ nền khi nhà đầu tư cân bằng rủi ro địa chính trị với triển vọng lãi suất duy trì ở mức cao.",
    assets: ["XAUUSD", "USD"],
    sentiment: "positive",
    impact: 6,
    watchlist: true,
    reason:
      "Vàng đang phản ứng đồng thời với nhu cầu trú ẩn và thay đổi kỳ vọng lãi suất Mỹ.",
    up: "Rủi ro địa chính trị tăng hoặc USD suy yếu có thể đưa vàng kiểm tra vùng kháng cự gần.",
    down: "Lợi suất thực tăng sẽ làm chi phí cơ hội nắm giữ vàng cao hơn.",
  },
  {
    id: "ecb-guidance",
    source: "European Central Bank",
    logo: "ECB",
    official: true,
    age: "3 giờ trước",
    timestamp: 4,
    market: "forex",
    title: "ECB nhấn mạnh lộ trình lãi suất sẽ tiếp tục phụ thuộc vào dữ liệu",
    summary:
      "Ngân hàng Trung ương châu Âu chưa cam kết chu kỳ giảm lãi suất cố định và sẽ đánh giá từng cuộc họp.",
    assets: ["EURUSD", "USD"],
    sentiment: "neutral",
    impact: 7,
    watchlist: false,
    reason:
      "Kỳ vọng chênh lệch lãi suất Mỹ–Eurozone là động lực lớn của EURUSD.",
    up: "Lập trường ít ôn hòa hơn dự kiến có thể hỗ trợ đồng EUR.",
    down: "Dữ liệu tăng trưởng yếu sẽ làm tăng áp lực nới lỏng và kéo EUR giảm.",
  },
  {
    id: "nvda-ai",
    source: "Alpha Vantage",
    logo: "AV",
    official: false,
    age: "4 giờ trước",
    timestamp: 3,
    market: "stock",
    title:
      "Cổ phiếu bán dẫn dẫn dắt Nasdaq khi nhu cầu hạ tầng AI duy trì mạnh",
    summary:
      "Nhóm chip phục hồi nhờ kỳ vọng chi tiêu trung tâm dữ liệu tiếp tục tăng trong nửa cuối năm.",
    assets: ["NVDA", "NASDAQ"],
    sentiment: "positive",
    impact: 5,
    watchlist: false,
    reason:
      "Nhóm bán dẫn có tỷ trọng lớn và ảnh hưởng mạnh đến động lượng của Nasdaq.",
    up: "Triển vọng doanh thu AI tích cực có thể tiếp tục nâng định giá nhóm chip.",
    down: "Định giá cao khiến nhóm này nhạy cảm với lợi suất tăng hoặc hướng dẫn doanh thu yếu.",
  },
  {
    id: "oil-supply",
    source: "Energy Information Administration",
    logo: "EIA",
    official: true,
    age: "5 giờ trước",
    timestamp: 2,
    market: "commodity",
    title:
      "Tồn kho dầu thô Mỹ tăng ngoài dự kiến, giá dầu chịu áp lực ngắn hạn",
    summary:
      "Dữ liệu tồn kho cho thấy nguồn cung thương mại tăng trong lúc nhu cầu nhiên liệu chưa tạo được bất ngờ tích cực.",
    assets: ["OIL", "USD"],
    sentiment: "negative",
    impact: 6,
    watchlist: false,
    reason:
      "Biến động tồn kho là tín hiệu ngắn hạn quan trọng đối với cân bằng cung cầu dầu.",
    up: "Nhu cầu mùa hè phục hồi hoặc rủi ro nguồn cung có thể hạn chế đà giảm.",
    down: "Tồn kho tiếp tục tăng sẽ củng cố lo ngại dư cung và gây áp lực lên giá.",
  },
  {
    id: "sec-filing",
    source: "Securities and Exchange Commission",
    logo: "SEC",
    official: true,
    age: "6 giờ trước",
    timestamp: 1,
    market: "stock",
    title:
      "SEC cập nhật yêu cầu công bố rủi ro an ninh mạng đối với doanh nghiệp niêm yết",
    summary:
      "Hướng dẫn mới làm rõ thời điểm và phạm vi thông tin doanh nghiệp cần công bố sau một sự cố trọng yếu.",
    assets: ["SP500", "NASDAQ"],
    sentiment: "neutral",
    impact: 4,
    watchlist: false,
    reason:
      "Thay đổi quy định có thể ảnh hưởng đến chi phí tuân thủ và đánh giá rủi ro doanh nghiệp.",
    up: "Minh bạch tốt hơn có thể hỗ trợ niềm tin dài hạn của nhà đầu tư.",
    down: "Chi phí tuân thủ và rủi ro pháp lý có thể tăng với doanh nghiệp bị ảnh hưởng.",
  },
];

function sentimentLabel(value) {
  return (
    { positive: "Tích cực", negative: "Tiêu cực", neutral: "Trung lập" }[
      value
    ] || value
  );
}
function impactClass(score) {
  return score >= 8
    ? "impact-high"
    : score <= 4
      ? "impact-low"
      : "impact-medium";
}
function localizedNews(item) {
  const translated = item.translations?.[state.newsLanguage];
  return translated || { title: item.title, summary: item.summary };
}
function loadSavedNews() {
  state.savedNews = [];
}
function newsCard(item) {
  const saved = state.savedNews.includes(item.id);
  const content = localizedNews(item);
  return `<article class="news-card ${impactClass(item.impact)}" data-news-id="${item.id}"><div class="news-impact-bar"></div><div class="news-card-body"><div class="news-meta"><div class="news-source-line"><span class="source-logo">${item.logo}</span><span class="${item.official ? "official-source" : ""}">${escapeHtml(item.source)}</span><i>·</i><span>${item.age}</span></div><span class="impact-score"><i></i>${item.impact}/10</span></div><h3>${escapeHtml(content.title)}</h3><p class="news-card-summary">${escapeHtml(content.summary)}</p><div class="news-tags"><span class="sentiment-pill ${item.sentiment}">${sentimentLabel(item.sentiment)}</span>${item.assets.map((asset) => `<span class="news-tag">${escapeHtml(asset)}</span>`).join("")}</div><div class="news-card-footer"><span class="muted">${item.official ? "Nguồn chính thức" : "Tin tổng hợp"}</span><div class="news-card-actions"><button class="save-news-button ${saved ? "saved" : ""}" data-id="${item.id}" type="button" title="${saved ? "Bỏ lưu" : "Lưu tin"}">${saved ? "♥" : "♡"}</button><button class="journal-news-button" data-id="${item.id}" type="button" title="Thêm vào nhật ký">＋</button><button class="read-news-button" data-id="${item.id}" type="button">Xem phân tích →</button></div></div></div></article>`;
}
function currentNewsFilters() {
  return {
    search: $("#newsSearch").value.trim().toLowerCase(),
    impact: Number($("#impactFilter").value),
  };
}
function filteredMarketNews() {
  const filters = currentNewsFilters();
  const filtered = state.marketNews.filter(
    (item) => {
      const content = localizedNews(item);
      return (
      (state.newsMarket === "all" || item.market === state.newsMarket) &&
      (state.newsSource === "all" || item.source_key === state.newsSource) &&
      (state.newsSentiment === "all" ||
        item.sentiment === state.newsSentiment) &&
      item.impact >= filters.impact &&
      (!filters.search ||
        `${content.title} ${content.summary} ${item.source}`
          .toLowerCase()
          .includes(filters.search)) &&
      (state.newsSort !== "watchlist" || item.watchlist)
      );
    },
  );
  return [...filtered].sort((a, b) =>
    state.newsSort === "impact"
      ? b.impact - a.impact || b.timestamp - a.timestamp
      : b.timestamp - a.timestamp,
  );
}
function bindNewsCardActions(root = document) {
  $$(".save-news-button", root).forEach((button) =>
    button.addEventListener("click", () => toggleSavedNews(button.dataset.id)),
  );
  $$(".read-news-button", root).forEach((button) =>
    button.addEventListener("click", () => openNewsDetail(button.dataset.id)),
  );
  $$(".journal-news-button", root).forEach((button) =>
    button.addEventListener("click", () =>
      showToast("Giao diện đã sẵn sàng liên kết tin với nhật ký giao dịch"),
    ),
  );
}
function renderMarketNews() {
  const items = filteredMarketNews();
  $("#marketNewsList").innerHTML = items.map(newsCard).join("");
  $("#marketNewsList").classList.toggle("hidden", !items.length);
  $("#marketNewsEmpty").classList.toggle("hidden", !!items.length);
  $("#newsResultCount").textContent = `${items.length} bản tin`;
  $("#newsCountBadge").textContent = state.marketNews.length;
  bindNewsCardActions($("#marketNewsList"));
}
function renderSavedNews() {
  const items = state.savedNews
    .map((id) => state.marketNews.find((item) => item.id === id))
    .filter(Boolean);
  $("#savedNewsList").innerHTML = items.map(newsCard).join("");
  $("#savedNewsList").classList.toggle("hidden", !items.length);
  $("#savedNewsEmpty").classList.toggle("hidden", !!items.length);
  $("#savedCountBadge").textContent = items.length;
  bindNewsCardActions($("#savedNewsList"));
}
async function toggleSavedNews(id) {
  const saved = !state.savedNews.includes(id);
  try {
    const article = await api(`/api/market/news/${id}/saved`, {
      method: "PUT",
      body: JSON.stringify({ saved }),
    });
    const index = state.marketNews.findIndex((item) => item.id === id);
    if (index >= 0) state.marketNews[index] = article;
    state.savedNews = saved
      ? [...new Set([...state.savedNews, id])]
      : state.savedNews.filter((item) => item !== id);
    renderMarketNews();
    renderSavedNews();
    showToast(saved ? "Đã lưu bản tin vào SQLite" : "Đã bỏ lưu bản tin");
  } catch (error) {
    showToast(error.message, true);
  }
}
function openNewsDetail(id) {
  const item = state.marketNews.find((news) => news.id === id);
  if (!item) return;
  const content = localizedNews(item);
  $("#newsDetailSource").textContent = `${item.source} · ${item.age}`;
  $("#newsDetailContent").innerHTML =
    `<div class="news-tags"><span class="sentiment-pill ${item.sentiment}">${sentimentLabel(item.sentiment)}</span><span class="news-tag">Impact ${item.impact}/10</span>${item.assets.map((asset) => `<span class="news-tag">${escapeHtml(asset)}</span>`).join("")}</div><h2>${escapeHtml(content.title)}</h2><p class="detail-lead">${escapeHtml(content.summary)}</p><div class="detail-insight"><span>Nguồn dữ liệu</span><p>${item.official ? "Thông báo RSS chính thức" : "Alpha Vantage News & Sentiment"}. ${state.newsLanguage === "vi" ? "Bản dịch được lưu trong SQLite để tái sử dụng." : "Đang hiển thị nội dung gốc tiếng Anh."}</p></div><p class="detail-disclaimer">Impact Score của RSS được tính theo nguồn và loại sự kiện; sentiment RSS mặc định là trung lập. Alpha Vantage sử dụng sentiment do nhà cung cấp trả về. Đây không phải khuyến nghị đầu tư.</p><div class="detail-actions"><button class="button secondary save-detail-news" type="button">${state.savedNews.includes(id) ? "♥ Đã lưu" : "♡ Lưu tin"}</button><a class="button primary original-news-link" href="${escapeHtml(item.url || "#")}" target="_blank" rel="noopener noreferrer">Mở bài gốc ↗</a></div>`;
  $(".save-detail-news").addEventListener("click", () => {
    toggleSavedNews(id);
    $("#newsDetailDialog").close();
  });
  $("#newsDetailDialog").showModal();
}
function renderYoutubeSummary() {
  const result = state.youtubeSummary;
  $("#youtubeSummaryResult").classList.toggle("hidden", !result);
  $("#youtubeSummaryEmpty").classList.toggle("hidden", !!result);
  if (!result) return;
  const metadata = result.metadata || {};
  const summary = typeof result.summary === "string" ? result.summary : result.summary || {};
  const summaryText = typeof summary === "string" ? summary : summary.summary || "";
  const assets = Array.isArray(summary.assets) ? summary.assets : [];
  const points = Array.isArray(summary.key_points) ? summary.key_points : [];
  const risks = Array.isArray(summary.risk_notes) ? summary.risk_notes : [];
  const keywords = Array.isArray(result.keywords) ? result.keywords : assets;
  const segments = Array.isArray(result.transcript_segments) ? result.transcript_segments : [];
  const sourceLabel = {
    subtitle: "Subtitle",
    youtube_asr: "YouTube ASR",
    audio_asr: "FunASR audio",
    audio_upload: "Local audio",
  }[result.source] || "Transcript";
  const timestamp = (value) => {
    if (value == null || Number.isNaN(Number(value))) return "--:--";
    const total = Math.max(0, Math.floor(Number(value)));
    const minutes = Math.floor(total / 60);
    const seconds = total % 60;
    return `${minutes}:${String(seconds).padStart(2, "0")}`;
  };
  $("#youtubeSummaryResult").innerHTML = `
    <div class="youtube-summary-header">
      <div>
        <span class="source-logo">YT</span>
        <p class="eyebrow">${escapeHtml(metadata.channel_title || "YouTube")}</p>
        <h3>${escapeHtml(metadata.title || "Video YouTube")}</h3>
        <small>${escapeHtml(sourceLabel)} · ${escapeHtml(result.language || result.caption?.language || "auto")} · ${escapeHtml(result.summary_provider || result.provider || "")}</small>
      </div>
      ${result.url ? `<a class="button secondary small" href="${escapeHtml(result.url)}" target="_blank" rel="noopener noreferrer">Mở video ↗</a>` : ""}
    </div>
    <div class="youtube-summary-grid">
      <section class="youtube-summary-main">
        <span class="summary-label">Tóm tắt</span>
        <p>${escapeHtml(summaryText || "Chưa có nội dung tóm tắt.")}</p>
      </section>
      <section>
        <span class="summary-label">Keywords</span>
        <div class="news-tags youtube-summary-tags">
          ${keywords.length ? keywords.map((item) => `<span class="news-tag">${escapeHtml(item)}</span>`).join("") : "<span class=\"news-tag\">Chưa có keywords</span>"}
        </div>
      </section>
    </div>
    ${points.length || risks.length ? `<div class="youtube-summary-lists">
      <section>
        <span class="summary-label">Điểm chính</span>
        <ul>${points.length ? points.map((item) => `<li>${escapeHtml(item)}</li>`).join("") : "<li>Chưa có điểm chính.</li>"}</ul>
      </section>
      <section>
        <span class="summary-label">Rủi ro cần lưu ý</span>
        <ul>${risks.length ? risks.map((item) => `<li>${escapeHtml(item)}</li>`).join("") : "<li>Không có cảnh báo riêng trong transcript.</li>"}</ul>
      </section>
    </div>` : ""}
    ${summary.sentiment ? `<div class="news-tags youtube-summary-tags"><span class="sentiment-pill ${escapeHtml(summary.sentiment || "neutral")}">${sentimentLabel(summary.sentiment || "neutral")}</span>${assets.map((asset) => `<span class="news-tag">${escapeHtml(asset)}</span>`).join("")}</div>` : ""}
    <details class="youtube-transcript-box">
      <summary>Transcript theo timestamp</summary>
      <div class="youtube-segments">
        ${segments.length ? segments.slice(0, 200).map((segment) => `<div><time>${timestamp(segment.start)}${segment.end != null ? `-${timestamp(segment.end)}` : ""}</time><p>${escapeHtml(segment.text || "")}</p></div>`).join("") : `<p>${escapeHtml(result.transcript || result.transcript_excerpt || "")}</p>`}
      </div>
    </details>
    <details class="youtube-transcript-box">
      <summary>Full transcript</summary>
      <p>${escapeHtml(result.transcript || result.transcript_excerpt || "")}</p>
    </details>`;
}
async function summarizeYoutubeNews(event) {
  event.preventDefault();
  const button = $("#youtubeSummaryBtn");
  const status = $("#youtubeSummaryStatus");
  const url = $("#youtubeSummaryUrl").value.trim();
  const language = $("#youtubeSummaryLanguage").value;
  if (!url) return;
  button.disabled = true;
  button.textContent = "Đang xử lý";
  status.textContent = "Đang kiểm tra subtitle, sau đó fallback audio nếu cần…";
  try {
    const data = await api("/api/market/news/youtube/content", {
      method: "POST",
      body: JSON.stringify({ url, language }),
    });
    state.youtubeSummary = data;
    status.textContent = `Đã lấy nội dung bằng ${data.source || "transcript"}`;
    renderYoutubeSummary();
    showToast("Đã lấy nội dung video YouTube");
  } catch (error) {
    status.textContent = "Không lấy được nội dung video";
    showToast(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "Lấy nội dung video";
  }
}
async function uploadAudioTranscript(event) {
  event.preventDefault();
  const button = $("#audioTranscriptBtn");
  const status = $("#audioTranscriptStatus");
  const fileInput = $("#audioTranscriptFile");
  const file = fileInput.files?.[0];
  if (!file) return;
  const formData = new FormData();
  formData.append("audio", file);
  formData.append("language", $("#audioTranscriptLanguage").value);
  button.disabled = true;
  button.textContent = "Đang nhận dạng";
  status.textContent = "Đang upload audio và chạy FunASR…";
  try {
    const response = await fetch("/api/market/news/audio/transcript", {
      method: "POST",
      headers: { "X-Dashboard-Token": state.csrf },
      body: formData,
    });
    let data = {};
    try {
      data = await response.json();
    } catch (_) {}
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    state.youtubeSummary = data;
    status.textContent = "Đã nhận dạng audio local";
    renderYoutubeSummary();
    showToast("Đã xuất transcript từ audio");
  } catch (error) {
    status.textContent = "Không nhận dạng được audio";
    showToast(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "Import audio";
  }
}
function renderEconomicEvents() {
  const now = new Date();
  const dateKey = (date) =>
    `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  const eventDateKey = (item) => String(item.event_at || "").slice(0, 10).replaceAll("/", "-");
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const tomorrow = new Date(today);
  tomorrow.setDate(tomorrow.getDate() + 1);
  const monday = new Date(today);
  monday.setDate(monday.getDate() - ((monday.getDay() + 6) % 7));
  const sunday = new Date(monday);
  sunday.setDate(sunday.getDate() + 6);
  const country = state.calendarCountry;
  const highOnly = $("#calendarHighImpactFilter").checked;
  const items = state.economicEvents.filter((item) => {
    const key = eventDateKey(item);
    const inPeriod =
      state.calendarPeriod === "today"
        ? key === dateKey(today)
        : state.calendarPeriod === "tomorrow"
          ? key === dateKey(tomorrow)
          : key >= dateKey(monday) && key <= dateKey(sunday);
    return (
      inPeriod &&
      (country === "all" || item.country === country) &&
      (!highOnly || Number(item.importance) >= 3)
    );
  });
  $("#economicEventList").innerHTML = items
    .map(
      (item) =>
        `<article class="economic-event ${Number(item.importance) >= 3 ? "high" : Number(item.importance) === 2 ? "medium" : "low"}"><div class="event-time"><strong>${escapeHtml(item.time)}</strong><span>GMT+7</span></div><div class="event-region"><strong>${escapeHtml(item.currency)}</strong><span>${escapeHtml(item.country)}</span></div><div class="event-name"><strong>${escapeHtml(item.name)}</strong><span>Tạp Chí Phố Wall</span><div class="event-importance">${[1, 2, 3].map((level) => `<i class="${level <= Number(item.importance) ? "on" : ""}"></i>`).join("")}</div></div><div class="event-value"><span>Kỳ trước</span><strong>${escapeHtml(item.previous)}</strong></div><div class="event-value"><span>Dự báo</span><strong>${escapeHtml(item.forecast)}</strong></div><div class="event-value actual"><span>Thực tế</span><strong>${escapeHtml(item.actual)}</strong></div><a class="event-alert-button" href="${escapeHtml(item.source_url)}" target="_blank" rel="noopener noreferrer">Mở nguồn ↗</a></article>`,
    )
    .join("");
  $("#economicEventList").classList.toggle("hidden", !items.length);
  $("#economicCalendarEmpty").classList.toggle("hidden", !!items.length);
  const rangeDate =
    state.calendarPeriod === "today"
      ? today
      : state.calendarPeriod === "tomorrow"
        ? tomorrow
        : monday;
  $("#calendarRangeTitle").textContent =
    { today: "Hôm nay", tomorrow: "Ngày mai", week: "Tuần này" }[state.calendarPeriod];
  $("#calendarRangeDate").textContent = rangeDate.toLocaleDateString("vi-VN", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

let nextEventCountdownTimer = null;

function renderNextEconomicEvent() {
  if (nextEventCountdownTimer) clearInterval(nextEventCountdownTimer);
  const now = Date.now() / 1000;
  const item = [...state.economicEvents]
    .filter(
      (event) =>
        event.country === "United States" &&
        Number(event.importance) >= 3 &&
        Number(event.timestamp) > now,
    )
    .sort((a, b) => Number(a.timestamp) - Number(b.timestamp))[0];
  state.nextEconomicEvent = item || null;
  const reminder = $("#nextEventReminder");
  reminder.classList.remove("positive");
  reminder.textContent = "♢ Nhắc tôi trước 15 phút";
  reminder.disabled = !item;
  reminder.dataset.eventId = item?.id || "";
  if (!item) {
    $("#nextEventName").textContent = "Chưa có sự kiện";
    $("#nextEventDate").textContent = "Không có sự kiện Mỹ ảnh hưởng cao sắp tới";
    $("#nextEventPrevious").textContent = "—";
    $("#nextEventForecast").textContent = "—";
    $("#nextEventActual").textContent = "—";
    $("#nextEventHours").textContent = "—";
    $("#nextEventMinutes").textContent = "—";
    $("#nextEventSeconds").textContent = "—";
    $("#nextEventSummaryName").textContent = "—";
    $("#nextEventSummaryTime").textContent = "Chưa có lịch kinh tế Mỹ quan trọng";
    return;
  }
  $("#nextEventName").textContent = item.name;
  $("#nextEventDate").textContent = `${item.country} · ${item.event_at.slice(0, 10)}`;
  $("#nextEventPrevious").textContent = item.previous;
  $("#nextEventForecast").textContent = item.forecast;
  $("#nextEventActual").textContent = item.actual;
  $("#nextEventSummaryName").textContent = `US ${item.name}`;
  const updateCountdown = () => {
    const remaining = Math.max(0, Number(item.timestamp) - Date.now() / 1000);
    if (remaining <= 0) {
      clearInterval(nextEventCountdownTimer);
      nextEventCountdownTimer = null;
      renderNextEconomicEvent();
      return;
    }
    const hours = Math.floor(remaining / 3600);
    const minutes = Math.floor((remaining % 3600) / 60);
    const seconds = Math.floor(remaining % 60);
    $("#nextEventHours").textContent = String(hours).padStart(2, "0");
    $("#nextEventMinutes").textContent = String(minutes).padStart(2, "0");
    $("#nextEventSeconds").textContent = String(seconds).padStart(2, "0");
    $("#nextEventSummaryTime").textContent =
      `${item.time} · Còn ${hours}g ${minutes}p`;
  };
  updateCountdown();
  nextEventCountdownTimer = setInterval(updateCountdown, 1000);
}

function refreshCalendarCountries() {
  const select = $("#calendarCountryFilter");
  const countries = [...new Set(state.economicEvents.map((item) => item.country).filter(Boolean))].sort();
  select.innerHTML =
    `<option value="all">Tất cả quốc gia</option>` +
    countries.map((item) => `<option value="${escapeHtml(item)}">${escapeHtml(item)}</option>`).join("");
  state.calendarCountry = countries.includes(state.calendarCountry)
    ? state.calendarCountry
    : "all";
  select.value = state.calendarCountry;
}

async function loadEconomicCalendar(forceRefresh = false) {
  $("#calendarDataStatus").textContent = forceRefresh
    ? "Đang kết nối Tạp Chí Phố Wall…"
    : "Đang đọc lịch từ SQLite…";
  try {
    const data = forceRefresh
      ? await api("/api/market/calendar/refresh", { method: "POST", body: JSON.stringify({}) })
      : await api("/api/market/calendar");
    state.economicEvents = Array.isArray(data.events) ? data.events : [];
    state.economicCalendarStatus = data.status || {};
    refreshCalendarCountries();
    renderEconomicEvents();
    renderNextEconomicEvent();
    const lastSuccess = Number(data.status?.last_success_at || 0);
    if (data.status?.ok) {
      $("#calendarDataStatus").textContent = `${state.economicEvents.length} sự kiện trong SQLite`;
      $("#calendarDataNote").innerHTML =
        `Cập nhật thành công ${lastSuccess ? new Date(lastSuccess * 1000).toLocaleString("vi-VN") : ""}. <a href="${escapeHtml(data.source_url)}" target="_blank" rel="noopener noreferrer">Mở nguồn ↗</a>`;
    } else if (data.status?.error) {
      $("#calendarDataStatus").textContent = state.economicEvents.length
        ? "Đang hiển thị dữ liệu cache"
        : "Không cập nhật được Tạp Chí Phố Wall";
      $("#calendarDataNote").innerHTML =
        `${escapeHtml(data.status.error)}. <a href="${escapeHtml(data.source_url)}" target="_blank" rel="noopener noreferrer">Mở nguồn ↗</a>`;
      if (forceRefresh) showToast(data.status.error, true);
    } else {
      $("#calendarDataStatus").textContent = "Chưa cập nhật lịch kinh tế";
    }
  } catch (error) {
    $("#calendarDataStatus").textContent = "Không đọc được lịch kinh tế";
    showToast(error.message, true);
  }
}
function renderMarketWatchlist() {
  const rows = [
    {
      symbol: "XAUUSD",
      name: "Vàng / USD",
      news: 12,
      sentiment: "+68%",
      mark: "AU",
    },
    {
      symbol: "BTCUSD",
      name: "Bitcoin / USD",
      news: 9,
      sentiment: "+54%",
      mark: "₿",
    },
    {
      symbol: "EURUSD",
      name: "Euro / USD",
      news: 7,
      sentiment: "−22%",
      mark: "€",
    },
    {
      symbol: "NASDAQ",
      name: "US Tech 100",
      news: 6,
      sentiment: "+47%",
      mark: "NQ",
    },
  ];
  $("#marketWatchlist").innerHTML = rows
    .map(
      (item) =>
        `<div class="watchlist-row"><div class="watchlist-asset"><span class="asset-mark">${item.mark}</span><div><strong>${item.symbol}</strong><small>${item.name}</small></div></div><div class="watchlist-stats"><strong class="${item.sentiment.startsWith("+") ? "positive" : "negative"}">${item.sentiment}</strong><small>${item.news} tin</small></div></div>`,
    )
    .join("");
}

function renderProviderStatus() {
  const names = {
    alpha_vantage: "Alpha Vantage",
    fed: "Federal Reserve RSS",
    sec: "SEC RSS",
    bls: "BLS RSS",
    ecb: "ECB RSS",
  };
  $("#providerStatus").innerHTML = Object.entries(names)
    .map(([key, name]) => {
      const status = state.marketSources[key] || {};
      const tone = status.ok ? "ready" : "pending";
      const detail = !Object.keys(status).length
        ? "Chưa yêu cầu lấy tin"
        : status.ok
        ? `${status.count || 0} bản tin`
        : status.configured === false
          ? "Chưa cấu hình API key"
          : status.error || "Không kết nối được";
      return `<div title="${escapeHtml(detail)}"><span class="provider-dot ${tone}"></span><p><strong>${name}</strong><small>${escapeHtml(detail)}</small></p></div>`;
    })
    .join("");
}

function renderMarketSummary() {
  const recent = state.marketNews.filter(
    (item) => Date.now() / 1000 - Number(item.timestamp || 0) <= 86400,
  );
  const sentimentItems = recent.filter((item) => item.source_key === "alpha_vantage");
  const positives = sentimentItems.filter((item) => item.sentiment === "positive").length;
  const positivePercent = sentimentItems.length
    ? Math.round((positives / sentimentItems.length) * 100)
    : 0;
  $("#marketSentimentSummary").textContent = sentimentItems.length
    ? positivePercent >= 60
      ? "Tích cực"
      : positivePercent <= 35
        ? "Tiêu cực"
        : "Trung lập"
    : "Chưa có dữ liệu";
  $("#marketSentimentNote").textContent = sentimentItems.length
    ? `${positivePercent}% tin Alpha Vantage tích cực trong 24h`
    : "RSS không cung cấp sentiment";
  $("#marketSentimentMeter").style.width = `${positivePercent}%`;
  const highImpact = recent.filter((item) => item.impact >= 8).length;
  $("#highImpactCount").textContent = String(highImpact);
  $("#highImpactNote").textContent = `${recent.length} tin trong 24 giờ qua`;
  const assetCounts = {};
  state.marketNews.forEach((item) =>
    item.assets.forEach((asset) => {
      assetCounts[asset] = (assetCounts[asset] || 0) + 1;
    }),
  );
  const topAsset = Object.entries(assetCounts).sort((a, b) => b[1] - a[1])[0];
  $("#topNewsAsset").textContent = topAsset?.[0] || "—";
  $("#topNewsAssetNote").textContent = topAsset
    ? `${topAsset[1]} lượt đề cập trong luồng tin`
    : "Chưa nhận diện được tài sản";
}

async function loadMarketNews(forceRefresh = false) {
  $("#marketDataBadge").textContent = forceRefresh
    ? "Đang lấy tin từ các nguồn"
    : "Đang đọc kho tin SQLite";
  try {
    const data = forceRefresh
      ? await api("/api/market/news/refresh", {
          method: "POST",
          body: JSON.stringify({}),
        })
      : await api("/api/market/news");
    state.marketNews = Array.isArray(data.articles) ? data.articles : [];
    state.marketSources = data.sources || {};
    state.savedNews = state.marketNews
      .filter((article) => article.saved)
      .map((article) => article.id);
    renderProviderStatus();
    renderMarketSummary();
    renderMarketNews();
    renderSavedNews();
    const successfulSources = Object.values(state.marketSources).filter(
      (source) => source.ok,
    ).length;
    const totalStored = data.storage?.total ?? state.marketNews.length;
    $("#marketDataBadge").textContent = data.last_fetched_at
      ? `${totalStored} tin trong SQLite · ${successfulSources}/5 nguồn`
      : "Chưa lấy tin · Bấm “Lấy tin mới”";
    $("#marketDataBadge").classList.toggle("live", totalStored > 0);
    $("#marketDataBadge").classList.toggle(
      "error",
      forceRefresh && successfulSources === 0,
    );
    if (forceRefresh && !state.marketNews.length)
      showToast("Chưa lấy được bản tin từ các nguồn đã cấu hình", true);
  } catch (error) {
    state.marketNews = [];
    $("#marketDataBadge").textContent = "Không kết nối được nguồn tin";
    $("#marketDataBadge").classList.add("error");
    renderMarketNews();
    showToast(error.message, true);
  }
}
async function setNewsLanguage(language) {
  if (
    language === state.newsLanguage &&
    (language === "en" || state.marketNews.every((item) => item.translations?.vi))
  )
    return;
  const buttons = $$("#newsLanguageFilters button");
  buttons.forEach((button) => (button.disabled = true));
  let completedCount = 0;
  let translatedCount = 0;
  let totalPending = 0;
  try {
    if (language === "vi") {
      const missingIds = state.marketNews
        .filter((item) => !item.translations?.vi)
        .map((item) => item.id);
      totalPending = missingIds.length;
      state.newsLanguage = "vi";
      buttons.forEach((button) =>
        button.classList.toggle("active", button.dataset.value === "vi"),
      );
      $("#translationStatus").textContent = totalPending
        ? `Cần dịch ${totalPending} tin · Chuẩn bị batch đầu tiên…`
        : "Đang dùng bản dịch đã lưu trong SQLite";
      for (let offset = 0; offset < missingIds.length; offset += 10) {
        const batchIds = missingIds.slice(offset, offset + 10);
        $("#translationStatus").textContent =
          `Đang dịch ${offset + 1}–${offset + batchIds.length}/${totalPending}…`;
        const data = await api("/api/market/news/translate", {
          method: "POST",
          body: JSON.stringify({
            language: "vi",
            article_ids: batchIds,
          }),
        });
        translatedCount += Number(data.translated || 0);
        const translations = Object.entries(data.translations || {});
        if (translations.length !== batchIds.length)
          throw new Error(
            `Batch ${offset / 10 + 1} trả về ${translations.length}/${batchIds.length} bản dịch`,
          );
        completedCount += translations.length;
        translations.forEach(([id, translation]) => {
          const article = state.marketNews.find((item) => item.id === id);
          if (!article) return;
          article.translations = { ...(article.translations || {}), vi: translation };
        });
        $("#translationStatus").textContent =
          `Đã xử lý ${completedCount}/${totalPending} tin · Dịch mới ${translatedCount}`;
        renderMarketNews();
        renderSavedNews();
      }
    }
    state.newsLanguage = language;
    buttons.forEach((button) =>
      button.classList.toggle("active", button.dataset.value === language),
    );
    $("#translationStatus").textContent =
      language === "vi"
        ? totalPending
          ? `Hoàn tất ${completedCount}/${totalPending} tin · Dịch mới ${translatedCount}`
          : "Đang dùng bản dịch đã lưu trong SQLite"
        : "Bản dịch tiếng Việt được lưu trong SQLite";
    renderMarketNews();
    renderSavedNews();
  } catch (error) {
    $("#translationStatus").textContent =
      `Đã xử lý ${completedCount}/${totalPending} tin · Đã dừng do lỗi`;
    renderMarketNews();
    renderSavedNews();
    showToast(error.message, true);
  } finally {
    buttons.forEach((button) => (button.disabled = false));
  }
}
function setMarketView(view) {
  state.marketView = view;
  $$(".market-mode").forEach((button) =>
    button.classList.toggle("active", button.dataset.marketView === view),
  );
  $$(".market-view").forEach((panel) =>
    panel.classList.toggle("active", panel.id === `${view}MarketView`),
  );
  if (view === "saved") renderSavedNews();
  if (view === "summary") renderYoutubeSummary();
}
$$(".market-mode").forEach((button) =>
  button.addEventListener("click", () =>
    setMarketView(button.dataset.marketView),
  ),
);
$$("#marketTypeFilters button").forEach((button) =>
  button.addEventListener("click", () => {
    state.newsMarket = button.dataset.value;
    $$("#marketTypeFilters button").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderMarketNews();
  }),
);
$$("#newsSourceFilters button").forEach((button) =>
  button.addEventListener("click", () => {
    state.newsSource = button.dataset.value;
    $$("#newsSourceFilters button").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderMarketNews();
  }),
);
$$("#newsLanguageFilters button").forEach((button) =>
  button.addEventListener("click", () => setNewsLanguage(button.dataset.value)),
);
$$("#sentimentFilters button").forEach((button) =>
  button.addEventListener("click", () => {
    state.newsSentiment = button.dataset.value;
    $$("#sentimentFilters button").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderMarketNews();
  }),
);
$$("#newsSortFilters button").forEach((button) =>
  button.addEventListener("click", () => {
    state.newsSort = button.dataset.value;
    $$("#newsSortFilters button").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderMarketNews();
  }),
);
$("#newsSearch").addEventListener("input", renderMarketNews);
$("#youtubeSummaryForm").addEventListener("submit", summarizeYoutubeNews);
$("#audioTranscriptForm").addEventListener("submit", uploadAudioTranscript);
$("#impactFilter").addEventListener("input", (event) => {
  $("#impactFilterValue").textContent = `${event.target.value}+`;
  renderMarketNews();
});
$("#resetNewsFilters").addEventListener("click", () => {
  state.newsMarket = "all";
  state.newsSource = "all";
  state.newsSentiment = "all";
  state.newsSort = "latest";
  $("#newsSearch").value = "";
  $("#impactFilter").value = "1";
  $("#impactFilterValue").textContent = "1+";
  $$(
    "#marketTypeFilters button, #newsSourceFilters button, #sentimentFilters button, #newsSortFilters button",
  ).forEach((button) =>
    button.classList.toggle(
      "active",
      button.dataset.value === "all" || button.dataset.value === "latest",
    ),
  );
  renderMarketNews();
});
$("#marketRefreshBtn").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  button.textContent = "↻ Đang làm mới";
  try {
    await loadMarketNews(true);
    showToast("Đã cập nhật các nguồn tin");
  } finally {
    button.disabled = false;
    button.textContent = "↓ Lấy tin mới";
  }
});
$("#closeNewsDetailBtn").addEventListener("click", () =>
  $("#newsDetailDialog").close(),
);
$$("#calendarPeriods button").forEach((button) =>
  button.addEventListener("click", () => {
    state.calendarPeriod = button.dataset.period;
    $$("#calendarPeriods button").forEach((item) =>
      item.classList.toggle("active", item === button),
    );
    renderEconomicEvents();
  }),
);
$("#calendarCountryFilter").addEventListener("change", (event) => {
  state.calendarCountry = event.target.value;
  renderEconomicEvents();
});
$("#calendarHighImpactFilter").addEventListener("change", renderEconomicEvents);
$("#calendarRefreshBtn").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  button.textContent = "↻ Đang cập nhật";
  try {
    await loadEconomicCalendar(true);
  } finally {
    button.disabled = false;
    button.textContent = "↓ Cập nhật lịch";
  }
});
$(".event-reminder").addEventListener("click", (event) => {
  const button = event.currentTarget;
  const active = button.classList.toggle("positive");
  button.textContent = active
    ? "✓ Đã đặt nhắc trước 15 phút"
    : "♢ Nhắc tôi trước 15 phút";
});

loadSavedNews();
renderMarketNews();
renderSavedNews();
renderEconomicEvents();
renderNextEconomicEvent();
renderMarketWatchlist();
applyReportRange(180);

setInterval(updateDailyPlanCountdowns, 1000);
setInterval(() => {
  if (state.tradingPanel === "daily-plan") renderDailyTradingPlan();
}, 30000);

(async function init() {
  try {
    const config = await api("/api/config");
    state.csrf = config.csrf_token;
    state.scanRoots = config.scan_roots;
    $("#connectionBadge").textContent = config.authentication_enabled
      ? "Đã bảo vệ"
      : "Chỉ truy cập nội bộ";
    $("#connectionBadge").className = "badge normal";
    await Promise.all([loadJournal(), loadMarketNews(), loadEconomicCalendar()]);
  } catch (error) {
    $("#connectionBadge").textContent = "Mất kết nối";
    $("#connectionBadge").className = "badge danger";
    showToast(error.message, true);
  }
})();
