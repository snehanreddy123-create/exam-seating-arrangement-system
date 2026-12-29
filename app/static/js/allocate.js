let slotsCache = [];

async function loadAllocateData() {
  try {
    const [slots, halls, runs] = await Promise.all([
      apiFetch('/api/slots'),
      apiFetch('/api/halls'),
      apiFetch('/api/allocations/runs'),
    ]);
    slotsCache = slots;

    const slotSelect = document.getElementById('slot-select');
    if (!slots.length) {
      slotSelect.innerHTML = '<option value="">No scheduled exams found</option>';
    } else {
      slotSelect.innerHTML = slots.map((s) =>
        `<option value="${escapeHtml(s.exam_date)}|${escapeHtml(s.session)}">${escapeHtml(s.exam_date)} — ${escapeHtml(s.session)} (${s.exam_count} exam(s), ${s.total_eligible} students)</option>`
      ).join('');
      const params = new URLSearchParams(window.location.search);
      const requested = params.get('slot');
      if (requested && slots.some((s) => `${s.exam_date}|${s.session}` === requested)) {
        slotSelect.value = requested;
      }
      renderSlotExams();
    }

    const hallBox = document.getElementById('hall-checkboxes');
    hallBox.innerHTML = halls.map((h) => `
      <label class="checkbox-row" style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:${h.status === 'active' ? '#fff' : '#f8fafc'};">
        <input type="checkbox" name="hall_id" value="${h.id}" ${h.status === 'active' ? 'checked' : 'disabled'} />
        <span style="font-size:12.5px;">
          <strong>${escapeHtml(h.hall_code)}</strong> (${h.effective_capacity} seats)
          ${h.is_accessible ? '<span class="badge badge-info">Acc.</span>' : ''}
          ${h.status !== 'active' ? '<span class="badge badge-warning">Maint.</span>' : ''}
        </span>
      </label>
    `).join('');

    const runsEl = document.getElementById('runs-list');
    if (!runs.length) {
      runsEl.innerHTML = '<div class="empty-state">No allocation runs recorded yet.</div>';
    } else {
      runsEl.innerHTML = runs.map((r) => `
        <div style="padding:12px;border:1px solid var(--border);border-radius:9px;margin-bottom:10px;background:var(--surface-alt);">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            <strong>${escapeHtml(r.exam_date)} &middot; ${escapeHtml(r.session)}</strong>
            <span class="badge badge-primary">${escapeHtml(formatMode(r.mode_used))}</span>
          </div>
          <div style="font-size:12.5px;margin-top:4px;">
            Allocated <strong>${r.allocated_count}/${r.total_students}</strong> across <strong>${r.halls_used}</strong> hall(s)
            ${r.unallocated_count > 0 ? `<span class="badge badge-danger">${r.unallocated_count} unallocated</span>` : ''}
            ${r.conflicts_count > 0 ? `<span class="badge badge-warning">${r.conflicts_count} relaxed</span>` : '<span class="badge badge-success">0 conflicts</span>'}
          </div>
          <div class="text-muted" style="font-size:11.5px;margin-top:4px;">${escapeHtml(r.summary_note || '')}</div>
        </div>
      `).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function renderSlotExams() {
  const val = document.getElementById('slot-select').value;
  const box = document.getElementById('slot-exams-box');
  if (!val) {
    box.innerHTML = '';
    return;
  }
  const [date, sess] = val.split('|');
  const slot = slotsCache.find((s) => s.exam_date === date && s.session === sess);
  if (!slot) return;

  box.innerHTML = `
    <div style="font-size:12px;font-weight:600;color:#334155;margin-bottom:6px;">Exams Included in ${escapeHtml(date)} (${escapeHtml(sess)})</div>
    <div style="display:flex;flex-direction:column;gap:6px;">
      ${slot.exams.map((ex) => `
        <label class="checkbox-row" style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface-alt);">
          <input type="checkbox" name="exam_id" value="${ex.id}" checked />
          <span style="flex:1;font-size:12.5px;">
            <strong class="mono">${escapeHtml(ex.exam_code)}</strong> — ${escapeHtml(ex.subject_name)}
            <span class="text-muted">(${escapeHtml(ex.department)} Sem ${ex.semester}, ${ex.eligible_students} students)</span>
          </span>
          ${ex.status === 'allocated' ? `<span class="badge badge-success">${ex.allocated_students} seated</span>` : '<span class="badge badge-neutral">Pending</span>'}
        </label>
      `).join('')}
    </div>`;

  if (slot.exams.length > 0) {
    document.getElementById('alloc-mode').value = slot.exams[0].seating_mode;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  loadAllocateData();
  document.getElementById('slot-select').addEventListener('change', renderSlotExams);

  document.getElementById('allocate-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const slotVal = document.getElementById('slot-select').value;
    if (!slotVal) return;
    const [exam_date, session] = slotVal.split('|');
    const exam_ids = Array.from(document.querySelectorAll('input[name="exam_id"]:checked')).map((el) => Number(el.value));
    const hall_ids = Array.from(document.querySelectorAll('input[name="hall_id"]:checked')).map((el) => Number(el.value));
    if (!exam_ids.length) {
      showToast('Select at least one exam.', 'error');
      return;
    }

    const btn = document.getElementById('run-alloc-btn');
    btn.disabled = true;
    btn.textContent = 'Allocating...';
    try {
      const res = await apiFetch('/api/allocations/run', {
        method: 'POST',
        body: {
          exam_date,
          session,
          exam_ids,
          hall_ids,
          mode: document.getElementById('alloc-mode').value,
          prioritize_accessible: document.getElementById('opt-accessible').checked,
          replace_existing: document.getElementById('opt-replace').checked,
        },
      });
      const alertType = res.unallocated_count > 0 ? 'alert-warning' : 'alert-success';
      const unallocList = res.unallocated.length
        ? `<div class="mt-12" style="font-size:12px;"><strong>Unallocated:</strong> ${res.unallocated.map((u) => `${escapeHtml(u.roll_no)} (${escapeHtml(u.exam_code)})`).join(', ')}</div>`
        : '';
      document.getElementById('alloc-result').innerHTML = `
        <div class="alert ${alertType}">
          <strong>Allocation Completed!</strong><br />
          Seated <strong>${res.allocated_count} / ${res.total_students}</strong> students across <strong>${res.halls_used}</strong> hall(s)
          (${res.utilization_pct}% of ${res.available_seats} usable seats). Adjacency conflicts: <strong>${res.conflicts_count}</strong>.<br />
          <span>${escapeHtml(res.summary_note)}</span>
          ${unallocList}
          <div class="mt-12">
            <a class="btn btn-primary btn-sm" href="/seating-plan?slot=${encodeURIComponent(`${exam_date}|${session}`)}">View Seating Plan &rarr;</a>
            <a class="btn btn-secondary btn-sm" href="/reports?slot=${encodeURIComponent(`${exam_date}|${session}`)}">Download Reports</a>
          </div>
        </div>`;
      showToast(`Allocated ${res.allocated_count} student(s)!`, 'success');
      loadAllocateData();
    } catch (err) {
      document.getElementById('alloc-result').innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
      showToast(err.message, 'error');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Run Automated Allocation';
    }
  });

  document.getElementById('clear-alloc-btn').addEventListener('click', async () => {
    const slotVal = document.getElementById('slot-select').value;
    if (!slotVal) return;
    const [exam_date, session] = slotVal.split('|');
    if (!confirm(`Clear ALL seat allocations for ${exam_date} (${session})?`)) return;
    try {
      const res = await apiFetch(`/api/allocations/clear?exam_date=${encodeURIComponent(exam_date)}&session=${encodeURIComponent(session)}`, { method: 'DELETE' });
      showToast(`Cleared ${res.deleted} seat allocation(s)`, 'success');
      document.getElementById('alloc-result').innerHTML = '';
      loadAllocateData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
});
