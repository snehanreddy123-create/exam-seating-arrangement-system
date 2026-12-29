let hallsCache = [];
let editingSeatHall = null;
let seatOverridesMap = {};

async function loadHalls() {
  try {
    hallsCache = await apiFetch('/api/halls');
    const activeCount = hallsCache.filter((h) => h.status === 'active').length;
    const totalEff = hallsCache
      .filter((h) => h.status === 'active')
      .reduce((acc, h) => acc + Number(h.effective_capacity), 0);
    document.getElementById('halls-summary').textContent = `${activeCount} active hall(s) · ${totalEff} usable seats`;

    const tbody = document.getElementById('halls-tbody');
    if (!hallsCache.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="empty-state">No halls yet. Click "+ Add Exam Hall".</td></tr>';
      return;
    }

    tbody.innerHTML = hallsCache.map((h) => `
      <tr>
        <td><strong class="mono">${escapeHtml(h.hall_code)}</strong></td>
        <td>${escapeHtml(h.hall_name)}</td>
        <td class="text-muted">${escapeHtml(h.building)} &middot; Floor ${h.floor}</td>
        <td>${h.num_rows} &times; ${h.num_cols} (${h.capacity} max)</td>
        <td><strong>${h.effective_capacity}</strong>${h.blocked_count > 0 ? ` <span class="badge badge-danger">${h.blocked_count} blocked</span>` : ''}</td>
        <td>
          ${h.is_accessible ? '<span class="badge badge-info">Accessible</span> ' : ''}
          ${h.reserved_count > 0 ? `<span class="badge badge-primary">${h.reserved_count} reserved</span>` : ''}
          ${!h.is_accessible && !h.reserved_count ? '<span class="text-muted">—</span>' : ''}
        </td>
        <td>${h.status === 'active' ? '<span class="badge badge-success">Active</span>' : '<span class="badge badge-warning">Maintenance</span>'}</td>
        <td>
          <div class="btn-group">
            <button class="btn btn-secondary btn-sm" onclick="openSeatEditor(${h.id})">Seat Map</button>
            <button class="btn btn-secondary btn-sm" onclick="editHall(${h.id})">Edit</button>
            <button class="btn btn-danger btn-sm" onclick="deleteHall(${h.id}, '${escapeHtml(h.hall_code)}')">Delete</button>
          </div>
        </td>
      </tr>
    `).join('');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function resetHallForm() {
  document.getElementById('hall-id').value = '';
  document.getElementById('hall-code').value = '';
  document.getElementById('hall-name').value = '';
  document.getElementById('hall-building').value = '';
  document.getElementById('hall-floor').value = 0;
  document.getElementById('hall-rows').value = 5;
  document.getElementById('hall-cols').value = 6;
  document.getElementById('hall-capacity').value = 30;
  document.getElementById('hall-status').value = 'active';
  document.getElementById('hall-accessible').checked = false;
  document.getElementById('hall-modal-title').textContent = 'Add Exam Hall';
}

function editHall(id) {
  const h = hallsCache.find((x) => Number(x.id) === Number(id));
  if (!h) return;
  document.getElementById('hall-id').value = h.id;
  document.getElementById('hall-code').value = h.hall_code;
  document.getElementById('hall-name').value = h.hall_name;
  document.getElementById('hall-building').value = h.building;
  document.getElementById('hall-floor').value = h.floor;
  document.getElementById('hall-rows').value = h.num_rows;
  document.getElementById('hall-cols').value = h.num_cols;
  document.getElementById('hall-capacity').value = h.capacity;
  document.getElementById('hall-status').value = h.status;
  document.getElementById('hall-accessible').checked = Boolean(h.is_accessible);
  document.getElementById('hall-modal-title').textContent = `Edit Hall ${h.hall_code}`;
  openModal('hall-modal');
}

async function deleteHall(id, code) {
  if (!confirm(`Delete exam hall ${code}? Existing allocations in this hall will also be removed.`)) return;
  try {
    await apiFetch(`/api/halls/${id}`, { method: 'DELETE' });
    showToast(`Deleted hall ${code}`, 'success');
    loadHalls();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function openSeatEditor(hallId) {
  try {
    const data = await apiFetch(`/api/halls/${hallId}/seats`);
    editingSeatHall = data.hall;
    seatOverridesMap = {};
    data.overrides.forEach((ov) => {
      seatOverridesMap[`${ov.row_num}-${ov.col_num}`] = ov.seat_status;
    });
    document.getElementById('seat-modal-title').textContent =
      `Seat Availability — ${editingSeatHall.hall_code} (${editingSeatHall.hall_name})`;
    renderSeatEditor();
    openModal('seat-modal');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function renderSeatEditor() {
  const h = editingSeatHall;
  const cols = Number(h.num_cols);
  const rows = Number(h.num_rows);
  let html = `<div class="seat-grid" style="grid-template-columns: 30px repeat(${cols}, minmax(78px, 1fr));">`;
  html += '<div></div>';
  for (let c = 1; c <= cols; c++) html += `<div class="seat-col-hdr">C${c}</div>`;
  for (let r = 1; r <= rows; r++) {
    const rl = rowLetter(r);
    html += `<div class="seat-row-hdr">${rl}</div>`;
    for (let c = 1; c <= cols; c++) {
      const status = seatOverridesMap[`${r}-${c}`] || 'available';
      const cls = status === 'blocked' ? 'blocked' : (status === 'reserved_accessible' ? 'reserved' : 'empty');
      const label = status === 'blocked' ? 'BLOCKED' : (status === 'reserved_accessible' ? 'ACCESSIBLE' : 'Open');
      html += `
        <button type="button" class="seat-cell ${cls}" style="min-width:78px;min-height:54px;"
          onclick="toggleSeatStatus(${r}, ${c})">
          <span class="seat-code">${rl}-${String(c).padStart(2, '0')}</span>
          <span>${label}</span>
        </button>`;
    }
  }
  html += '</div>';
  document.getElementById('seat-editor-grid').innerHTML = html;
}

async function toggleSeatStatus(r, c) {
  const key = `${r}-${c}`;
  const current = seatOverridesMap[key] || 'available';
  const next = current === 'available' ? 'blocked' : (current === 'blocked' ? 'reserved_accessible' : 'available');
  try {
    await apiFetch(`/api/halls/${editingSeatHall.id}/seats`, {
      method: 'PUT',
      body: { row_num: r, col_num: c, seat_status: next },
    });
    if (next === 'available') delete seatOverridesMap[key];
    else seatOverridesMap[key] = next;
    renderSeatEditor();
    loadHalls();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  loadHalls();

  document.getElementById('add-hall-btn').addEventListener('click', () => {
    resetHallForm();
    openModal('hall-modal');
  });

  const syncCap = () => {
    const r = Number(document.getElementById('hall-rows').value || 1);
    const c = Number(document.getElementById('hall-cols').value || 1);
    document.getElementById('hall-capacity').value = r * c;
  };
  document.getElementById('hall-rows').addEventListener('change', syncCap);
  document.getElementById('hall-cols').addEventListener('change', syncCap);

  document.getElementById('hall-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = document.getElementById('hall-id').value;
    const payload = {
      hall_code: document.getElementById('hall-code').value.trim(),
      hall_name: document.getElementById('hall-name').value.trim(),
      building: document.getElementById('hall-building').value.trim(),
      floor: Number(document.getElementById('hall-floor').value),
      num_rows: Number(document.getElementById('hall-rows').value),
      num_cols: Number(document.getElementById('hall-cols').value),
      capacity: Number(document.getElementById('hall-capacity').value),
      status: document.getElementById('hall-status').value,
      is_accessible: document.getElementById('hall-accessible').checked,
    };
    try {
      if (id) {
        await apiFetch(`/api/halls/${id}`, { method: 'PUT', body: payload });
        showToast('Hall updated successfully', 'success');
      } else {
        await apiFetch('/api/halls', { method: 'POST', body: payload });
        showToast('Exam hall created', 'success');
      }
      closeModal('hall-modal');
      loadHalls();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
});
