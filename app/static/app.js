const byId = (id) => document.getElementById(id);
const number = (value, digits = 1) => Number(value).toFixed(digits);

function points(values, startX, endX) {
  if (!values.length) return "";
  return values.map((value, index) => {
    const x = startX + (endX - startX) * index / Math.max(1, values.length - 1);
    const y = 260 - Math.min(5000, Math.max(0, value)) / 5000 * 240;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
}

async function getJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status}`);
  return response.json();
}

function plannedSources(decision) {
  if (!decision || decision.irrigation_l <= 0) return "";
  return ` Depósito: ${number(decision.rainwater_l)} L. Red: ${number(decision.mains_water_l)} L.`;
}

function executionText(decision) {
  const states = {recommended: "No enviada · supervisado", not_required: "No necesaria", busy: "No enviada · bomba ocupada", pending: "Enviando", accepted: "Aceptada · pendiente de confirmación física", failed: "Rechazada", unknown: "Sin confirmación", executing: "En ejecución", completed: "Ejecutada"};
  const text = states[decision.execution_status] ?? "Sin confirmación";
  if (!["executing", "completed"].includes(decision.execution_status)) return text;
  const sources = decision.mains_water_executed_l > 0
    ? ` · depósito ${number(decision.rainwater_executed_l)} L + red ${number(decision.mains_water_executed_l)} L`
    : "";
  return `${text} · ${number(decision.executed_l)} L${sources}`;
}

async function refresh() {
  try {
    const [status, history, prediction, metrics] = await Promise.all([
      getJson("/api/status"),
      getJson("/api/history?limit=80"),
      getJson("/api/prediction"),
      getJson("/api/metrics")
    ]);
    const percent = Math.min(100, status.level_l / status.capacity_l * 100);
    byId("water").style.height = `${percent}%`;
    byId("tank-percent").textContent = `${number(percent, 0)} %`;
    byId("level").textContent = `${number(status.level_l, 0)} L`;
    byId("header-level").textContent = `${number(percent, 0)} %`;
    byId("header-mode").textContent = status.automatic ? "Automático" : "Supervisado";
    byId("scene-level").textContent = `${number(status.level_l, 0)} L`;
    byId("level-track-fill").style.width = `${percent}%`;
    byId("updated").textContent = new Date(status.timestamp).toLocaleString("es-ES", {timeZone: "UTC"}) + " UTC";
    byId("inflow").textContent = number(status.inflow_l_min, 2);
    byId("rainwater-outflow").textContent = number(status.rainwater_outflow_l_min, 2);
    byId("mains-flow").textContent = number(status.mains_water_l_min, 2);
    byId("rainwater-current").textContent = `${number(status.rainwater_outflow_l_min, 2)} L/min`;
    byId("mains-current").textContent = `${number(status.mains_water_l_min, 2)} L/min`;
    byId("rainfall").textContent = number(status.rainfall_mm, 2);
    byId("pump").textContent = status.pump_active ? "ACTIVA" : "PARADA";
    byId("scene-pump").textContent = status.pump_active ? "Activa" : "Parada";
    byId("quality").textContent = status.quality === 0 && status.coherence === 0 ? "Correcta" : "Revisar";
    byId("samples").textContent = metrics.samples;
    for (const radio of modeInputs) radio.checked = (radio.value === "automatic") === status.automatic;
    byId("manual-control").hidden = status.automatic;
    byId("demand").textContent = `${number(status.irrigation_demand_l)} L`;
    byId("scenario-active").textContent = scenarioNames[status.scenario] ?? "Sin identificar";
    for (const button of scenarioButtons) button.setAttribute("aria-pressed", String(button.dataset.scenario === status.scenario));

    const latest = status.last_relevant_decision;
    byId("last-demand").textContent = latest ? `Última demanda evaluada (${latest.automatic ? "automático" : "supervisado"}): ${latest.action} · ${number(latest.irrigation_l)} L recomendados.${plannedSources(latest)} ${latest.reason}. Orden: ${executionText(latest)}.` : "Todavía no se ha evaluado ninguna demanda.";
    byId("last-order").textContent = status.last_execution ? `Última orden automática #${status.last_execution.id}: ${executionText(status.last_execution)}.` : "Sin órdenes automáticas en esta simulación.";
    const currentDecision = status.decision;
    const recentRelevant = latest && currentDecision && currentDecision.id - latest.id <= 12;
    const displayedDecision = status.irrigation_demand_l > 0
      ? currentDecision
      : status.pump_active && status.last_execution
        ? status.last_execution
        : recentRelevant
          ? latest
          : currentDecision;
    byId("execution").textContent = displayedDecision ? executionText(displayedDecision) : "—";
    if (displayedDecision) {
      const isCurrent = displayedDecision.id === currentDecision?.id;
      const isExecuting = displayedDecision.id === status.last_execution?.id && status.pump_active;
      byId("decision-label").textContent = isExecuting
        ? "DECISIÓN EN EJECUCIÓN"
        : isCurrent
          ? "DECISIÓN ACTUAL DEL GEMELO"
          : "ÚLTIMA DEMANDA EVALUADA";
      byId("action").textContent = isCurrent && status.irrigation_demand_l <= 0 ? "No regar ahora" : displayedDecision.action;
      byId("reason").textContent = displayedDecision.reason;
      byId("irrigation").textContent = `${number(displayedDecision.irrigation_l)} L`;
      byId("rainwater-planned").textContent = `${number(displayedDecision.rainwater_l)} L`;
      byId("mains-planned").textContent = `${number(displayedDecision.mains_water_l)} L`;
      byId("overflow").textContent = `${number(displayedDecision.overflow_risk_l)} L`;
    }

    const historyValues = history.map((sample) => sample.level_l);
    byId("history-line").setAttribute("points", points(historyValues, 55, 625));
    const start = historyValues.length ? historyValues[historyValues.length - 1] : status.level_l;
    byId("prediction-line").setAttribute("points", points([start, ...prediction.predicted_levels_l], 625, 880));
    byId("connection").innerHTML = `<i></i>${status.stale ? "Datos sin actualizar" : "Datos en directo"}`;
    byId("connection").classList.toggle("online", !status.stale);
  } catch (error) {
    console.error("No se pudo actualizar el panel", error);
    byId("connection").innerHTML = "<i></i>Esperando datos";
    byId("connection").classList.remove("online");
  }
}

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((item) => item.classList.toggle("active", item === tab));
    document.querySelectorAll(".pane").forEach((pane) => pane.classList.toggle("active", pane.id === tab.dataset.pane));
  });
});

const modeInputs = document.querySelectorAll('input[name="mode"]');
const scenarioButtons = document.querySelectorAll('[data-scenario]');
const scenarioNames = {normal: "Simulación normal", rain: "Lluvia", storm: "Tormenta", dry: "Periodo seco", demand: "Demanda"};

async function changeControl(url, body, controls, feedback) {
  controls.forEach(control => { control.disabled = true; });
  feedback.textContent = "Enviando…";
  try {
    const response = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    if (!response.ok) throw new Error(String(response.status));
    feedback.textContent = "";
  } catch {
    feedback.textContent = "No se pudo confirmar el cambio.";
  } finally {
    await refresh();
    controls.forEach(control => { control.disabled = false; });
  }
}
modeInputs.forEach(input => input.addEventListener("change", () => changeControl(
  "/api/settings/automatic", {enabled: input.value === "automatic"}, modeInputs, byId("command-result")
)));
byId("manual-irrigation").addEventListener("click", async () => {
  const button = byId("manual-irrigation");
  const result = byId("command-result");
  button.disabled = true;
  result.textContent = "Enviando orden manual…";
  try {
    const response = await fetch("/api/manual-irrigation", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({irrigation_l: Number(byId("manual-volume").value)})
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail || "Orden rechazada");
    result.textContent = `Riego manual aceptado: ${number(body.irrigation_l, 0)} L`;
  } catch (error) {
    result.textContent = error.message;
  } finally {
    button.disabled = false;
    await refresh();
  }
});
scenarioButtons.forEach(button => button.addEventListener("click", () => changeControl(
  "/api/scenario", {mode: button.dataset.scenario}, scenarioButtons, byId("scenario-result")
)));

const speedSelect = byId("speed");
let clockSample, clockRequest = 0, changingSpeed = false;
function drawClock() {
  if (!clockSample) return;
  const elapsed = (performance.now() - clockSample.at) * clockSample.speed;
  const now = new Date(clockSample.time + elapsed);
  const hour = now.getUTCHours();
  const day = hour >= 6 && hour < 18;
  const timeLabel = now.toISOString().slice(11, 16);
  if (byId('sim-hour').textContent !== timeLabel) {
    byId('sim-hour').textContent = timeLabel;
    window.dispatchEvent(new CustomEvent('simulation-minute', {detail: hour * 60 + now.getUTCMinutes()}));
  }
  byId('solar-phase').textContent = day ? '☀ Día' : '☾ Noche';
  byId('solar-phase').classList.toggle('day', day);
  const remaining = Math.max(0, clockSample.remaining_seconds - elapsed / 1000);
  const seconds = Math.ceil(remaining);
  byId("countdown").textContent = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map(part => String(part).padStart(2, '0')).join(':');
}
async function syncClock(speed) {
  if (changingSpeed && !speed) return;
  const request = ++clockRequest;
  if (speed) { changingSpeed = true; speedSelect.disabled = true; }
  try {
    const response = await fetch('/api/clock', speed ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({speed})} : {});
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (request !== clockRequest) return;
    const time = Date.parse(data.simulated_time);
    if (!Number.isFinite(time)) throw new Error();
    clockSample = {...data, time, at: performance.now()};
    speedSelect.value = String(data.speed);
    byId('next-event').textContent = data.event;
    byId('speed-error').textContent = '';
    drawClock();
  } catch {
    if (request !== clockRequest) return;
    clockSample = null;
    byId('sim-hour').textContent = '--:--';
    byId('solar-phase').textContent = '—';
    byId('next-event').textContent = 'Reloj no disponible';
    byId('countdown').textContent = '--:--:--';
    if (speed) byId('speed-error').textContent = 'No se pudo confirmar el cambio.';
  } finally {
    if (speed) changingSpeed = false;
    if (request === clockRequest) speedSelect.disabled = !clockSample;
  }
}
speedSelect.addEventListener('change', () => syncClock(Number(speedSelect.value)));
syncClock();
setInterval(syncClock, 2000);
setInterval(drawClock, 100);
refresh();
setInterval(refresh, 2000);
