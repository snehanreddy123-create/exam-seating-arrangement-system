function buildFilterParams() {
  const qs = new URLSearchParams();
  const slot = document.getElementById('rep-slot').value;
  if (slot) {
    const [date, sess] = slot.split('|');
    qs.set('exam_date', date);
    qs.set('session', sess);
  }
  const hall = document.getElementById('rep-hall').value;
  const dept = document.getElementById('rep-dept').value;
  const q = document.getElementById('rep-q').value.trim();
  if (hall) qs.set('hall_id', hall);
  if (dept) qs.set('department', dept);
  if (q) qs.set('q', q);
  return qs;
}

async function initReports() {
  try {
    const [slots, halls, students] = await Promise.all([
      apiFetch('/api/slots'),
      apiFetch('/api/halls'),
      apiFetch('/api/students'),
    ]);

    const slotSel = document.getElementById('rep-slot');
    slotSel.innerHTML = '<option value="">All Slots</option>' +
      slots.map((s) => `<option value="${escapeHtml(s.exam_date)}|${escapeHtml(s.session)}">${escapeHtml(s.exam_date)} — ${escapeHtml(s.session)}</option>`).join('');

    const hallSel = document.getElementById('rep-hall');
    hallSel.innerHTML = '<option value="">All Halls</option>' +
      halls.map((h) => `<option value="${h.id}">${escapeHtml(h.hall_code)} — ${escapeHtml(h.hall_name)}</option>`).join('');

    const deptSel = document.getElementById('rep-dept');
    deptSel.innerHTML = '<option value="">All Departments</option>' +
      students.departments.map((d) => `<option value="${escapeHtml(d)}">${escapeHtml(d)}</option>`).join('');

    const reqSlot = new URLSearchParams(window.location.search).get('slot');
    if (reqSlot) slotSel.value = reqSlot;

    loadPreview();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function loadPreview() {
  try {
    const rows = await apiFetch(`/api/allocations?${buildFilterParams().toString()}`);
    document.getElementById('rep-count').textContent = `${rows.length} record(s)`;
    const tbody = document.getElementById('rep-tbody');
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="9" class="empty-state">No allocations found for selected filters.</td></tr>';
      return;
    }
    tbody.innerHTML = rows.map((r) => `
      <tr>
        <td>${escapeHtml(r.exam_date)}</td>
        <td><span class="badge badge-primary">${escapeHtml(r.session)}</span></td>
        <td><strong class="mono">${escapeHtml(r.hall_code)}</strong></td>
        <td><strong class="mono">${escapeHtml(r.seat_label)}</strong></td>
        <td class="mono">${escapeHtml(r.roll_no)}</td>
        <td>${escapeHtml(r.student_name)}</td>
        <td>${escapeHtml(r.department)} Sem ${r.semester}</td>
        <td>${escapeHtml(r.exam_code)}</td>
        <td><span class="badge ${seatBadgeClass(r.special_need)}">${escapeHtml(formatSpecialNeed(r.special_need))}</span></td>
      </tr>
    `).join('');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  initReports();

  document.getElementById('apply-rep-btn').addEventListener('click', loadPreview);
  ['rep-slot', 'rep-hall', 'rep-dept'].forEach((id) => {
    document.getElementById(id).addEventListener('change', loadPreview);
  });
  document.getElementById('rep-q').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') loadPreview();
  });

  document.querySelectorAll('[data-export]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const qs = buildFilterParams();
      qs.set('type', btn.dataset.export);
      qs.set('format', btn.dataset.format);
      window.location.href = `/api/reports/export?${qs.toString()}`;
    });
  });
});
