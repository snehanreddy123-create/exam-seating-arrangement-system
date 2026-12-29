/* Shared frontend helpers: API wrapper, toast notifications, modal control, escaping */

const EXAM_COLORS = ['exam-c0', 'exam-c1', 'exam-c2', 'exam-c3', 'exam-c4', 'exam-c5'];

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

async function apiFetch(url, options = {}) {
  const opts = { ...options };
  opts.headers = { ...(opts.headers || {}) };
  if (opts.body && !(opts.body instanceof FormData) && typeof opts.body !== 'string') {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(opts.body);
  }
  const resp = await fetch(url, opts);
  const contentType = resp.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await resp.json() : await resp.text();
  if (!resp.ok) {
    const message = (data && data.error) || `Request failed (${resp.status})`;
    throw new Error(message);
  }
  return data;
}

function showToast(message, type = 'info') {
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    document.body.appendChild(container);
  }
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity 0.25s';
    setTimeout(() => el.remove(), 260);
  }, 3200);
}

function openModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add('open');
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove('open');
}

function formatMode(mode) {
  const map = {
    interleave_exams: 'Interleave Exams',
    alternate_seats: 'Alternate Seats',
    dept_shuffle: 'Dept Shuffle',
    standard: 'Standard Sequential',
  };
  return map[mode] || mode;
}

function formatSpecialNeed(need) {
  const map = {
    none: 'None',
    accessible_seat: 'Accessible Seat',
    extra_time: 'Extra Time',
    scribe: 'Scribe',
  };
  return map[need] || need;
}

function rowLetter(rowNum) {
  let n = Number(rowNum);
  let label = '';
  while (n > 0) {
    const rem = (n - 1) % 26;
    label = String.fromCharCode(65 + rem) + label;
    n = Math.floor((n - 1) / 26);
  }
  return label;
}

function seatBadgeClass(need) {
  if (need === 'accessible_seat') return 'badge-info';
  if (need === 'scribe') return 'badge-warning';
  if (need === 'extra_time') return 'badge-primary';
  return 'badge-neutral';
}

document.addEventListener('click', (e) => {
  if (e.target.classList && e.target.classList.contains('modal-backdrop')) {
    e.target.classList.remove('open');
  }
});
