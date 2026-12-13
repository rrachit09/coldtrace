// ColdTrace frontend: polls GET /api/data and renders. All server text is escaped before insertion.
const API = { data: '/api/data', testCall: '/api/test-call' };
const REFRESH_MS = 1500;

const tempChart = new Chart(document.getElementById('tempChart'), {
  type: 'line',
  data: { labels: [], datasets: [
    { label: 'Temp (C)', data: [], borderColor: '#D85A30', tension: 0.3 },
    { label: 'Humidity (%)', data: [], borderColor: '#378ADD', tension: 0.3 },
  ]},
  options: { responsive: true, animation: false, scales: { y: { beginAtZero: false } } },
});

const accelChart = new Chart(document.getElementById('accelChart'), {
  type: 'line',
  data: { labels: [], datasets: [
    { label: 'X', data: [], borderColor: '#D85A30', tension: 0.3 },
    { label: 'Y', data: [], borderColor: '#639922', tension: 0.3 },
    { label: 'Z', data: [], borderColor: '#378ADD', tension: 0.3 },
  ]},
  options: { responsive: true, animation: false },
});

function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function statusClass(val) {
  if (!val) return '';
  if (val.startsWith('SENT') || val.startsWith('RINGING') || val.startsWith('DIALING (USB)')) return 'ok';
  if (val.startsWith('SENDING') || val.startsWith('DIALING')) return 'pending';
  return 'denied';
}

function renderForecast(f) {
  const fmt = v => (v === null || v === undefined) ? '--' : `${v.toFixed(2)} °C`;
  document.getElementById('fcCurrent').textContent = fmt(f.current);
  document.getElementById('fcPred').textContent = fmt(f.predicted);
  document.getElementById('fcWindow').textContent = f.window
    ? `${f.window.min.toFixed(1)} / ${f.window.mean.toFixed(1)} / ${f.window.max.toFixed(1)} °C (min/avg/max), ${f.window.n} readings over ${f.window.span_min} min`
    : '--';
  const el = document.getElementById('fcStatus');
  el.textContent = f.status;
  el.className = 'fc-status ' + (
    f.status === 'WITHIN CONFIGURED RANGE' ? 'fc-ok'
    : (f.status.startsWith('PREDICTED') || f.status.startsWith('CURRENT')) ? 'fc-bad' : 'fc-warn');
  document.getElementById('fcReason').textContent = f.reason || '';
}

function renderTables(data) {
  document.querySelector('#alertTable tbody').innerHTML = data.alerts.length
    ? data.alerts.map(a =>
        `<tr><td>${esc(a.time)}</td><td class="alert-tag">${esc(a.type)}</td>` +
        `<td class="${statusClass(a.mqtt_status)}">${esc(a.mqtt_status)}</td>` +
        `<td class="${statusClass(a.call_status)}">${esc(a.call_status)}</td><td>${esc(a.message)}</td></tr>`).join('')
    : '<tr><td colspan="5" class="empty">No alerts triggered yet.</td></tr>';

  document.querySelector('#accessTable tbody').innerHTML = data.access.map(a =>
    `<tr><td>${esc(a.time)}</td><td class="${a.status === 'GRANTED' ? 'granted' : 'denied'}">${esc(a.status)}</td><td>${esc(a.uid)}</td></tr>`
  ).join('');
}

async function refresh() {
  try {
    const res = await fetch(API.data);
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();

    document.getElementById('topicBadge').textContent = `MQTT: ${data.mqtt_topic}`;
    document.getElementById('phoneBadge').textContent = `Call (${data.call_method}): ${data.phone_number || 'not set'}`;

    tempChart.data.labels = data.sensor.map(d => d.time);
    tempChart.data.datasets[0].data = data.sensor.map(d => d.temp);
    tempChart.data.datasets[1].data = data.sensor.map(d => d.humidity);
    tempChart.update();

    accelChart.data.labels = data.accel.map(d => d.time);
    accelChart.data.datasets[0].data = data.accel.map(d => d.x);
    accelChart.data.datasets[1].data = data.accel.map(d => d.y);
    accelChart.data.datasets[2].data = data.accel.map(d => d.z);
    accelChart.update();

    renderForecast(data.forecast);
    renderTables(data);
  } catch (e) {
    document.getElementById('topicBadge').textContent = 'Backend unreachable - retrying...';
  }
}

document.getElementById('testCallBtn').addEventListener('click', async () => {
  const r = await fetch(API.testCall, { method: 'POST' });
  if (!r.ok) alert((await r.json()).message || 'Test call failed');
  refresh();
});

setInterval(refresh, REFRESH_MS);
refresh();
