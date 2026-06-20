const state = { csrf: "", scanRoots: [], system: null, systemPanel: "cpu", plans: [] };
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const labels = {
  status: { draft: "Bản nháp", waiting: "Đang chờ", active: "Đã kích hoạt", completed: "Hoàn thành", cancelled: "Đã hủy" },
  direction: { buy: "Buy", sell: "Sell", both: "Hai chiều", wait: "Chờ" },
  trend: { bullish: "Tăng", bearish: "Giảm", sideways: "Sideway", unclear: "Chưa rõ" }
};

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[char]);
}
function bytes(value) {
  if (!value) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return `${(value / 1024 ** index).toFixed(index > 1 ? 1 : 0)} ${units[index]}`;
}
function duration(seconds) {
  if (seconds == null) return "Không rõ";
  const days = Math.floor(seconds / 86400), hours = Math.floor((seconds % 86400) / 3600);
  return days ? `${days} ngày ${hours} giờ` : `${hours} giờ`;
}
function showToast(message, error = false) {
  const toast = $("#toast"); toast.textContent = message; toast.className = `toast${error ? " error" : ""}`;
  clearTimeout(showToast.timer); showToast.timer = setTimeout(() => toast.classList.add("hidden"), 3500);
}
async function api(path, options = {}) {
  const config = { ...options, headers: { ...(options.headers || {}) } };
  if (config.method && config.method !== "GET") config.headers["X-Dashboard-Token"] = state.csrf;
  if (config.body) config.headers["Content-Type"] = "application/json";
  const response = await fetch(path, config);
  let body = {}; try { body = await response.json(); } catch (_) {}
  if (!response.ok) throw new Error(body.error || `HTTP ${response.status}`);
  return body;
}

$$('.tab').forEach(button => button.addEventListener('click', () => {
  $$('.tab').forEach(item => item.classList.toggle('active', item === button));
  $$('.tab-panel').forEach(item => item.classList.remove('active'));
  $(`#${button.dataset.tab}Tab`).classList.add('active');
}));
$$('.subtab').forEach(button => button.addEventListener('click', () => {
  state.systemPanel = button.dataset.systemPanel;
  $$('.subtab').forEach(item => item.classList.toggle('active', item === button));
  renderSystemDetail();
}));

function metricCard(label, value, note, severity = "normal") {
  return `<div class="metric-card ${severity}"><div class="metric-label">${label}</div><div class="metric-value">${value}</div><div class="metric-note">${note}</div></div>`;
}
function renderSystem() {
  const data = state.system;
  $("#systemEmpty").classList.add("hidden"); $("#systemResults").classList.remove("hidden");
  $("#metricCards").innerHTML = [
    metricCard("CPU", data.cpu.percent == null ? "N/A" : `${data.cpu.percent}%`, `${data.host.cpu_count} core · Load ${data.cpu.load_average.join(" / ") || "N/A"}`, data.cpu.severity),
    metricCard("RAM", `${data.memory.percent}%`, `${bytes(data.memory.used)} / ${bytes(data.memory.total)}`, data.memory.severity),
    metricCard("Ổ đĩa", `${data.disk.percent}%`, `Còn ${bytes(data.disk.available)}`, data.disk.severity),
    metricCard("Uptime", duration(data.host.uptime_seconds), `${escapeHtml(data.host.hostname)} · ${escapeHtml(data.host.release)}`, "normal")
  ].join("");
  const alerts = [];
  if (data.disk.severity !== "normal") alerts.push([data.disk.severity, `Ổ đĩa đã dùng ${data.disk.percent}%, chỉ còn ${bytes(data.disk.available)}.`]);
  if (data.memory.severity !== "normal") alerts.push([data.memory.severity, `RAM đang sử dụng ${data.memory.percent}%.`]);
  if (data.systemd.available && data.systemd.counts.failed) alerts.push(["danger", `${data.systemd.counts.failed} dịch vụ systemd đang lỗi.`]);
  $("#alerts").innerHTML = alerts.map(([kind, text]) => `<div class="alert ${kind}">${escapeHtml(text)}</div>`).join("");
  $("#connectionBadge").textContent = `Đã kiểm tra ${new Date(data.checked_at).toLocaleTimeString("vi-VN")}`;
  $("#connectionBadge").className = "badge normal";
  renderSystemDetail();
}
function processTable(rows, sort) {
  return `<table><thead><tr><th>PID</th><th>Tiến trình</th><th>User</th><th>CPU</th><th>RAM</th><th>Dung lượng RAM</th><th>Thời gian</th></tr></thead><tbody>${rows.map(row => `<tr><td>${row.pid}</td><td><code>${escapeHtml(row.command)}</code></td><td>${escapeHtml(row.user)}</td><td>${row.cpu_percent}%</td><td>${row.memory_percent}%</td><td>${bytes(row.memory_bytes)}</td><td>${escapeHtml(row.elapsed)}</td></tr>`).join("")}</tbody></table>`;
}
function renderSystemDetail() {
  const root = $("#systemDetail"), data = state.system; if (!data) return;
  if (state.systemPanel === "cpu") root.innerHTML = processTable(data.top_cpu);
  if (state.systemPanel === "memory") root.innerHTML = processTable(data.top_memory);
  if (state.systemPanel === "systemd") {
    if (!data.systemd.available) root.innerHTML = `<div class="empty-state">${escapeHtml(data.systemd.reason)}</div>`;
    else root.innerHTML = `<p class="muted">Active ${data.systemd.counts.active} · Inactive ${data.systemd.counts.inactive} · Failed ${data.systemd.counts.failed}</p><table><thead><tr><th>Dịch vụ</th><th>Trạng thái</th><th>Khởi động cùng máy</th><th>Mô tả</th></tr></thead><tbody>${data.systemd.services.map(item => `<tr><td><code>${escapeHtml(item.name)}</code></td><td><span class="status-dot ${escapeHtml(item.active)}"></span>${escapeHtml(item.active)} / ${escapeHtml(item.sub)}</td><td>${escapeHtml(item.enabled)}</td><td>${escapeHtml(item.description)}</td></tr>`).join("")}</tbody></table>`;
  }
  if (state.systemPanel === "docker") {
    if (!data.docker.available) root.innerHTML = `<div class="empty-state">${escapeHtml(data.docker.reason)}</div>`;
    else root.innerHTML = `<p class="muted">Docker ${escapeHtml(data.docker.version)} · ${data.docker.counts.running}/${data.docker.counts.total} container đang chạy</p><table><thead><tr><th>Loại</th><th>Tổng</th><th>Đang dùng</th><th>Dung lượng</th><th>Có thể thu hồi</th></tr></thead><tbody>${data.docker.usage.map(item => `<tr><td>${escapeHtml(item.Type)}</td><td>${escapeHtml(item.TotalCount)}</td><td>${escapeHtml(item.Active)}</td><td>${escapeHtml(item.Size)}</td><td>${escapeHtml(item.Reclaimable)}</td></tr>`).join("")}</tbody></table>`;
  }
  if (state.systemPanel === "directories") {
    root.innerHTML = `<div class="directory-toolbar"><select id="scanPath">${state.scanRoots.map(path => `<option>${escapeHtml(path)}</option>`).join("")}</select><button id="scanBtn" class="button secondary">Phân tích dung lượng</button></div><div id="directoryResult" class="empty-state">Chọn phạm vi rồi bắt đầu phân tích. Thao tác có thể mất vài phút.</div>`;
    $("#scanBtn").addEventListener("click", scanDirectories);
  }
}
async function scanDirectories() {
  const button = $("#scanBtn"), path = $("#scanPath").value; button.disabled = true; button.textContent = "Đang quét…";
  try {
    const result = await api("/api/system/directories", { method: "POST", body: JSON.stringify({ path }) });
    $("#directoryResult").className = "";
    $("#directoryResult").innerHTML = `<p class="muted">Tổng cộng ${bytes(result.total)} trong ${escapeHtml(result.path)}</p><table><thead><tr><th>Thư mục</th><th>Dung lượng</th><th>Tỷ lệ</th></tr></thead><tbody>${result.entries.map(item => `<tr><td><code>${escapeHtml(item.path)}</code></td><td>${bytes(item.size)}</td><td>${result.total ? (item.size / result.total * 100).toFixed(1) : 0}%</td></tr>`).join("")}</tbody></table>${result.partial_errors.length ? `<p class="muted">Một số đường dẫn không đọc được do giới hạn quyền.</p>` : ""}`;
  } catch (error) { showToast(error.message, true); }
  finally { button.disabled = false; button.textContent = "Phân tích dung lượng"; }
}
$("#quickCheckBtn").addEventListener("click", async event => {
  const button = event.currentTarget; button.disabled = true; button.textContent = "Đang kiểm tra…";
  try { state.system = await api("/api/system/quick", { method: "POST", body: "{}" }); renderSystem(); }
  catch (error) { showToast(error.message, true); }
  finally { button.disabled = false; button.textContent = "Kiểm tra ngay"; }
});

function renderPlans() {
  const query = $("#planSearch").value.trim().toLowerCase(), status = $("#statusFilter").value;
  const plans = state.plans.filter(plan => (!query || plan.title.toLowerCase().includes(query)) && (!status || plan.status === status));
  $("#planList").innerHTML = plans.length ? plans.map(plan => {
    const checked = plan.checklist.filter(item => item.checked).length;
    return `<article class="plan-card"><div class="plan-card-header"><div><h3>${escapeHtml(plan.title)}</h3><span class="direction ${plan.direction}">${labels.direction[plan.direction]}</span></div><span class="badge neutral">${labels.status[plan.status]}</span></div><div class="plan-meta"><div><span>Khung thời gian</span>${escapeHtml(plan.analysis_timeframe || "—")} / ${escapeHtml(plan.entry_timeframe || "—")}</div><div><span>Xu hướng</span>${labels.trend[plan.trend]}</div><div><span>Kịch bản</span>${plan.scenarios.length}</div><div><span>Checklist</span>${checked}/${plan.checklist.length}</div></div><div class="plan-actions"><button class="button secondary small edit-plan" data-id="${plan.id}">Mở</button><button class="button secondary small duplicate-plan" data-id="${plan.id}">Sao chép</button><button class="button danger small delete-plan" data-id="${plan.id}">Xóa</button></div></article>`;
  }).join("") : `<div class="empty-state">Chưa có kế hoạch phù hợp.</div>`;
  $$(".edit-plan").forEach(button => button.addEventListener("click", () => openPlan(state.plans.find(plan => plan.id === button.dataset.id))));
  $$(".duplicate-plan").forEach(button => button.addEventListener("click", () => duplicatePlan(button.dataset.id)));
  $$(".delete-plan").forEach(button => button.addEventListener("click", () => deletePlan(button.dataset.id)));
}
function scenarioRow(value = {}) {
  const element = document.createElement("div"); element.className = "scenario"; element.dataset.id = value.id || crypto.randomUUID();
  element.innerHTML = `<button type="button" class="remove-row">Xóa</button><div class="scenario-grid"><label>Tên kịch bản<input data-field="name" value="${escapeHtml(value.name || "")}" placeholder="Kịch bản A"></label><label>Entry<input data-field="entry" type="number" step="any" value="${value.entry ?? ""}"></label><label>Stop Loss<input data-field="stop_loss" type="number" step="any" value="${value.stop_loss ?? ""}"></label><label class="wide">Điều kiện kích hoạt<textarea data-field="trigger" rows="2">${escapeHtml(value.trigger || "")}</textarea></label><label class="wide">Take Profit, cách nhau bằng dấu phẩy<input data-field="take_profits" value="${escapeHtml((value.take_profits || []).join(", "))}"></label><label class="wide">Điều kiện vô hiệu hóa<textarea data-field="invalidation" rows="2">${escapeHtml(value.invalidation || "")}</textarea></label><label class="wide">Quản lý lệnh<textarea data-field="management_notes" rows="2">${escapeHtml(value.management_notes || "")}</textarea></label></div>`;
  $(".remove-row", element).addEventListener("click", () => { element.remove(); updateRiskPreview(); });
  $$('input', element).forEach(input => input.addEventListener('input', updateRiskPreview));
  return element;
}
function checklistRow(value = {}) {
  const element = document.createElement("div"); element.className = "check-row"; element.dataset.id = value.id || crypto.randomUUID();
  element.innerHTML = `<input data-field="checked" type="checkbox" ${value.checked ? "checked" : ""}><input data-field="label" value="${escapeHtml(value.label || "")}" placeholder="Điều kiện cần kiểm tra"><button type="button" class="remove-row">×</button>`;
  $(".remove-row", element).addEventListener("click", () => element.remove()); return element;
}
function openPlan(plan = null) {
  $("#planForm").reset(); $("#scenarioList").innerHTML = ""; $("#checklistList").innerHTML = "";
  $("#dialogTitle").textContent = plan ? "Chỉnh sửa kế hoạch" : "Tạo kế hoạch"; $("#planId").value = plan?.id || "";
  const values = plan || { direction: "wait", status: "draft", trend: "unclear", risk: { contract_size: 100 }, scenarios: [{}], checklist: [
    { label: "Xu hướng đã rõ ràng?" }, { label: "Giá đã chạm vùng quan tâm?" }, { label: "R:R đạt mức tối thiểu?" }, { label: "Đã kiểm tra tin mạnh?" }
  ], result: {} };
  const assignments = { title: values.title, direction: values.direction, status: values.status, analysisTimeframe: values.analysis_timeframe, entryTimeframe: values.entry_timeframe, trend: values.trend, marketContext: values.market_context, keyLevels: values.key_levels, newsNotes: values.news_notes, chartImageUrl: values.chart_image_url, accountBalance: values.risk?.account_balance, riskPercent: values.risk?.risk_percent, maxDailyLoss: values.risk?.max_daily_loss, maxTrades: values.risk?.max_trades, contractSize: values.risk?.contract_size ?? 100, outcome: values.result?.outcome, rMultiple: values.result?.r_multiple, lessons: values.result?.lessons };
  Object.entries(assignments).forEach(([id, value]) => { $(`#${id}`).value = value ?? ""; });
  $("#followedPlan").checked = Boolean(values.result?.followed_plan);
  (values.scenarios || []).forEach(item => $("#scenarioList").append(scenarioRow(item)));
  (values.checklist || []).forEach(item => $("#checklistList").append(checklistRow(item)));
  updateRiskPreview(); $("#planDialog").showModal();
}
function readNumber(id) { const value = $(id).value; return value === "" ? null : Number(value); }
function collectPlan() {
  return {
    title: $("#title").value, direction: $("#direction").value, status: $("#status").value, trend: $("#trend").value,
    analysis_timeframe: $("#analysisTimeframe").value, entry_timeframe: $("#entryTimeframe").value,
    market_context: $("#marketContext").value, key_levels: $("#keyLevels").value, news_notes: $("#newsNotes").value, chart_image_url: $("#chartImageUrl").value,
    scenarios: $$(".scenario", $("#scenarioList")).map(row => ({ id: row.dataset.id, name: $('[data-field="name"]', row).value, trigger: $('[data-field="trigger"]', row).value, entry: $('[data-field="entry"]', row).value, stop_loss: $('[data-field="stop_loss"]', row).value, take_profits: $('[data-field="take_profits"]', row).value.split(',').map(v => v.trim()).filter(Boolean), invalidation: $('[data-field="invalidation"]', row).value, management_notes: $('[data-field="management_notes"]', row).value })),
    risk: { account_balance: readNumber("#accountBalance"), risk_percent: readNumber("#riskPercent"), max_daily_loss: readNumber("#maxDailyLoss"), max_trades: readNumber("#maxTrades"), contract_size: readNumber("#contractSize") },
    checklist: $$(".check-row", $("#checklistList")).map(row => ({ id: row.dataset.id, label: $('[data-field="label"]', row).value, checked: $('[data-field="checked"]', row).checked })),
    result: { outcome: $("#outcome").value, r_multiple: readNumber("#rMultiple"), followed_plan: $("#followedPlan").checked, lessons: $("#lessons").value }
  };
}
function updateRiskPreview() {
  const balance = readNumber("#accountBalance"), percent = readNumber("#riskPercent");
  const riskAmount = balance != null && percent != null ? balance * percent / 100 : null;
  const first = $(".scenario", $("#scenarioList")); let rr = null;
  if (first) { const entry = Number($('[data-field="entry"]', first).value), sl = Number($('[data-field="stop_loss"]', first).value), tp = Number($('[data-field="take_profits"]', first).value.split(',')[0]); if (entry && sl && tp && entry !== sl) rr = Math.abs(tp - entry) / Math.abs(entry - sl); }
  $("#riskPreview").textContent = `Số tiền rủi ro: ${riskAmount == null ? "—" : riskAmount.toLocaleString("vi-VN")} · R:R kịch bản đầu: ${rr == null ? "—" : `1:${rr.toFixed(2)}`}`;
}
$("#newPlanBtn").addEventListener("click", () => openPlan());
$("#closeDialogBtn").addEventListener("click", () => $("#planDialog").close());
$("#cancelPlanBtn").addEventListener("click", () => $("#planDialog").close());
$("#addScenarioBtn").addEventListener("click", () => $("#scenarioList").append(scenarioRow()));
$("#addChecklistBtn").addEventListener("click", () => $("#checklistList").append(checklistRow()));
$$('#accountBalance, #riskPercent').forEach(input => input.addEventListener('input', updateRiskPreview));
$("#planSearch").addEventListener("input", renderPlans); $("#statusFilter").addEventListener("change", renderPlans);
$("#planForm").addEventListener("submit", async event => {
  event.preventDefault(); const id = $("#planId").value;
  try { await api(id ? `/api/plans/${id}` : "/api/plans", { method: id ? "PUT" : "POST", body: JSON.stringify(collectPlan()) }); $("#planDialog").close(); await loadPlans(); showToast("Đã lưu kế hoạch"); }
  catch (error) { showToast(error.message, true); }
});
async function duplicatePlan(id) { try { await api(`/api/plans/${id}/duplicate`, { method: "POST", body: "{}" }); await loadPlans(); showToast("Đã tạo bản sao"); } catch (error) { showToast(error.message, true); } }
async function deletePlan(id) { if (!confirm("Xóa kế hoạch này? Thao tác không thể hoàn tác.")) return; try { await api(`/api/plans/${id}`, { method: "DELETE" }); await loadPlans(); showToast("Đã xóa kế hoạch"); } catch (error) { showToast(error.message, true); } }
async function loadPlans() { const result = await api("/api/plans"); state.plans = result.plans; renderPlans(); }

(async function init() {
  try {
    const config = await api("/api/config"); state.csrf = config.csrf_token; state.scanRoots = config.scan_roots;
    $("#connectionBadge").textContent = config.authentication_enabled ? "Đã bảo vệ" : "Chỉ truy cập nội bộ"; $("#connectionBadge").className = "badge normal";
    await loadPlans();
  } catch (error) { $("#connectionBadge").textContent = "Mất kết nối"; $("#connectionBadge").className = "badge danger"; showToast(error.message, true); }
})();
