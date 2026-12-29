let currentPlanData = null;
let selectedForSwap = null;
let activeSeatDetail = null;

async function initSeatingPlan() {
  try {
    const [slots, halls] = await Promise.all([apiFetch('/api/slots'), apiFetch('/api/halls')]);
    const slotSelect = document.getElementById('plan-slot');
    const hallSelect = document.getElementById('plan-hall');

    slotSelect.innerHTML = slots.map((s) =>
      `<option value="${escapeHtml(s.exam_date)}|${escapeHtml(s.session)}">${escapeHtml(s.exam_date)} — ${escapeHtml(s.session)} (${s.total_allocated} seated)</option>`
    ).join('');

    hallSelect.innerHTML = '<option value="">All Allocated Halls</option>' +
      halls.map((h) => `<option value="${h.id}">${escapeHtml(h.hall_code)} — ${escapeHtml(h.hall_name)}</option>`).join('');

    const params = new URLSearchParams(window.location.search);
    const reqSlot = params.get('slot');
    if (reqSlot && slots.some((s) => `${s.exam_date}|${s.session}` === reqSlot)) {
      slotSelect.value = reqSlot;
    }
    if (slots.length) loadSeatingPlan();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function loadSeatingPlan() {
  const slotVal = document.getElementById('plan-slot').value;
  if (!slotVal) return;
  const [exam_date, session] = slotVal.split('|');
  const hall_id = document.getElementById('plan-hall').value;
  const qs = new URLSearchParams({ exam_date, session });
  if (hall_id) qs.set('hall_id', hall_id);

  try {
    currentPlanData = await apiFetch(`/api/seating-plan?${qs.toString()}`);
    renderPlans();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function renderPlans() {
  const container = document.getElementById('plans-container');
  if (!currentPlanData || !currentPlanData.halls.length) {
    container.innerHTML = `<div class="card empty-state">No seat allocations found for this slot. <a href="/allocate">Run Auto-Allocation &rarr;</a></div>`;
    return;
  }

  container.innerHTML = currentPlanData.halls.map((item) => {
    const h = item.hall;
    const rows = Number(h.num_rows);
    const cols = Number(h.num_cols);

    const allocMap = {};
    const examSet = new Set();
    item.allocations.forEach((a) => {
      allocMap[`${a.row_num}-${a.col_num}`] = a;
      examSet.add(a.exam_code);
    });
    const examsSorted = Array.from(examSet).sort();
    const colorMap = {};
    examsSorted.forEach((code, idx) => { colorMap[code] = EXAM_COLORS[idx % EXAM_COLORS.length]; });

    const overrideMap = {};
    item.overrides.forEach((ov) => { overrideMap[`${ov.row_num}-${ov.col_num}`] = ov.seat_status; });

    let gridHtml = `<div class="seat-grid" style="grid-template-columns: 30px repeat(${cols}, minmax(118px, 1fr));">`;
    gridHtml += '<div></div>';
    for (let c = 1; c <= cols; c++) gridHtml += `<div class="seat-col-hdr">Col ${c}</div>`;

    for (let r = 1; r <= rows; r++) {
      const rl = rowLetter(r);
      gridHtml += `<div class="seat-row-hdr">${rl}</div>`;
      for (let c = 1; c <= cols; c++) {
        const key = `${r}-${c}`;
        const seatCode = `${rl}-${String(c).padStart(2, '0')}`;
        const alloc = allocMap[key];
        const ov = overrideMap[key];

        if (alloc) {
          const isSel = selectedForSwap && Number(selectedForSwap.allocation_id) === Number(alloc.allocation_id);
          const flag = alloc.special_need && alloc.special_need !== 'none' ? `<span class="seat-flag" title="${escapeHtml(formatSpecialNeed(alloc.special_need))}">&#9733;</span>` : '';
          gridHtml += `
            <div class="seat-cell occupied ${colorMap[alloc.exam_code]} ${isSel ? 'selected' : ''}"
                 onclick="onSeatClick(${h.id}, ${r}, ${c})">
              <span class="seat-code">${seatCode}</span>${flag}
              <div class="seat-roll">${escapeHtml(alloc.roll_no)}</div>
              <div class="seat-meta">${escapeHtml(alloc.exam_code)} &middot; ${escapeHtml(alloc.department)}</div>
              <div class="seat-name">${escapeHtml(alloc.student_name)}</div>
            </div>`;
        } else if (ov === 'blocked') {
          gridHtml += `
            <div class="seat-cell blocked" title="Blocked / Unavailable">
              <span class="seat-code">${seatCode}</span>
              BLOCKED
            </div>`;
        } else {
          gridHtml += `
            <div class="seat-cell empty" onclick="onSeatClick(${h.id}, ${r}, ${c})">
              <span class="seat-code">${seatCode}</span>
              <span>Empty</span>
            </div>`;
        }
      }
    }
    gridHtml += '</div>';

    const legendHtml = examsSorted.map((code) => {
      const count = item.allocations.filter((a) => a.exam_code === code).length;
      return `<span class="legend-item"><span class="legend-swatch ${colorMap[code]}"></span><strong>${escapeHtml(code)}</strong> (${count})</span>`;
    }).join('');

    return `
      <div class="card hall-plan-card">
        <div class="card-header">
          <div>
            <h2>Hall ${escapeHtml(h.hall_code)} — ${escapeHtml(h.hall_name)} ${h.is_accessible ? '<span class="badge badge-info">Accessible</span>' : ''}</h2>
            <div class="card-subtitle">${escapeHtml(h.building)} (Floor ${h.floor}) &middot; ${escapeHtml(currentPlanData.exam_date)} (${escapeHtml(currentPlanData.session)})</div>
          </div>
          <div style="text-align:right;">
            <strong>${item.occupied_count} / ${h.effective_capacity}</strong> seated (${item.utilization_pct}%)
            <div class="card-subtitle">${h.blocked_count} blocked</div>
          </div>
        </div>
        <div class="blackboard">Front / Invigilator Desk / Blackboard</div>
        <div class="seat-grid-wrap">${gridHtml}</div>
        <div class="legend">
          ${legendHtml}
          <span class="legend-item"><span class="legend-swatch" style="background:#fee2e2;border-color:#f87171;"></span>Blocked</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#f8fafc;border-style:dashed;"></span>Empty</span>
          <span class="legend-item">&#9733; Special requirement</span>
        </div>
      </div>
    `;
  }).join('');
}

function findAllocationAt(hallId, row, col) {
  const hallItem = currentPlanData.halls.find((i) => Number(i.hall.id) === Number(hallId));
  if (!hallItem) return null;
  return hallItem.allocations.find((a) => Number(a.row_num) === Number(row) && Number(a.col_num) === Number(col)) || null;
}

async function onSeatClick(hallId, row, col) {
  if (selectedForSwap) {
    if (Number(selectedForSwap.hall_id) !== Number(hallId)) {
      showToast('Move/swap works within the same hall.', 'error');
      return;
    }
    try {
      const res = await apiFetch('/api/allocations/move', {
        method: 'POST',
        body: { allocation_id: selectedForSwap.allocation_id, target_row: row, target_col: col },
      });
      showToast(`Seat ${res.action} successfully!`, 'success');
      cancelSwap();
      loadSeatingPlan();
    } catch (err) {
      showToast(err.message, 'error');
    }
    return;
  }

  const alloc = findAllocationAt(hallId, row, col);
  if (!alloc) return;
  activeSeatDetail = alloc;
  document.getElementById('sd-title').textContent = `Seat ${alloc.seat_label} — ${alloc.roll_no}`;
  document.getElementById('sd-body').innerHTML = `
    <div class="form-grid">
      <div><span class="text-muted">Student</span><br /><strong>${escapeHtml(alloc.student_name)}</strong></div>
      <div><span class="text-muted">Roll Number</span><br /><strong class="mono">${escapeHtml(alloc.roll_no)}</strong></div>
      <div><span class="text-muted">Department</span><br /><strong>${escapeHtml(alloc.department)} (Sem ${alloc.semester}-${escapeHtml(alloc.section)})</strong></div>
      <div><span class="text-muted">Exam</span><br /><strong>${escapeHtml(alloc.exam_code)}</strong> — ${escapeHtml(alloc.subject_name)}</div>
      <div><span class="text-muted">Hall</span><br /><strong>${escapeHtml(alloc.hall_code)}</strong> (${escapeHtml(alloc.hall_name)})</div>
      <div><span class="text-muted">Special Need</span><br /><span class="badge ${seatBadgeClass(alloc.special_need)}">${escapeHtml(formatSpecialNeed(alloc.special_need))}</span></div>
    </div>`;
  openModal('seat-detail-modal');
}

function cancelSwap() {
  selectedForSwap = null;
  document.getElementById('swap-banner').style.display = 'none';
  renderPlans();
}

document.addEventListener('DOMContentLoaded', () => {
  initSeatingPlan();

  document.getElementById('load-plan-btn').addEventListener('click', loadSeatingPlan);
  document.getElementById('plan-slot').addEventListener('change', loadSeatingPlan);
  document.getElementById('plan-hall').addEventListener('change', loadSeatingPlan);

  document.getElementById('start-swap-btn').addEventListener('click', () => {
    if (!activeSeatDetail) return;
    selectedForSwap = activeSeatDetail;
    closeModal('seat-detail-modal');
    document.getElementById('swap-banner').style.display = 'flex';
    document.getElementById('swap-banner-text').textContent =
      `Moving ${selectedForSwap.roll_no} (${selectedForSwap.seat_label}) in Hall ${selectedForSwap.hall_code}: click any empty or occupied seat in the same hall.`;
    renderPlans();
  });

  document.getElementById('cancel-swap-btn').addEventListener('click', cancelSwap);

  document.getElementById('download-plan-pdf').addEventListener('click', () => {
    const slotVal = document.getElementById('plan-slot').value;
    if (!slotVal) return;
    const [exam_date, session] = slotVal.split('|');
    const hall_id = document.getElementById('plan-hall').value;
    const qs = new URLSearchParams({ type: 'seating_plan', format: 'pdf', exam_date, session });
    if (hall_id) qs.set('hall_id', hall_id);
    window.location.href = `/api/reports/export?${qs.toString()}`;
  });
});
