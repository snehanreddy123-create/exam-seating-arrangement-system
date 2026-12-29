async function performLookup(rollNo) {
  const container = document.getElementById('lookup-results');
  if (!rollNo) return;
  container.innerHTML = '<div class="card empty-state">Searching seating records...</div>';

  try {
    const data = await apiFetch(`/api/lookup?roll_no=${encodeURIComponent(rollNo)}`);
    const st = data.student;
    let html = `
      <div class="card">
        <div class="card-header">
          <div>
            <h2>${escapeHtml(st.full_name)}</h2>
            <div class="card-subtitle">
              <strong class="mono">${escapeHtml(st.roll_no)}</strong> &middot; ${escapeHtml(st.department)} Semester ${st.semester} (Section ${escapeHtml(st.section)})
            </div>
          </div>
          <span class="badge ${seatBadgeClass(st.special_need)}">${escapeHtml(formatSpecialNeed(st.special_need))}</span>
        </div>
      </div>
    `;

    if (!data.allocations.length) {
      html += `<div class="card empty-state">No exam seats have been allocated yet for <strong>${escapeHtml(st.roll_no)}</strong>. Please check back later.</div>`;
    } else {
      html += data.allocations.map((a) => {
        const rows = Number(a.num_rows);
        const cols = Number(a.num_cols);
        let miniGrid = `<div class="seat-grid" style="grid-template-columns: 24px repeat(${cols}, minmax(44px, 1fr));gap:4px;">`;
        miniGrid += '<div></div>';
        for (let c = 1; c <= cols; c++) miniGrid += `<div class="seat-col-hdr">${c}</div>`;
        for (let r = 1; r <= rows; r++) {
          const rl = rowLetter(r);
          miniGrid += `<div class="seat-row-hdr" style="font-size:10px;width:22px;">${rl}</div>`;
          for (let c = 1; c <= cols; c++) {
            const isMine = Number(a.row_num) === r && Number(a.col_num) === c;
            miniGrid += `<div class="seat-cell ${isMine ? 'highlight-me' : 'empty'}" style="min-width:44px;min-height:30px;padding:2px;font-size:10px;cursor:default;">${isMine ? 'YOU' : ''}</div>`;
          }
        }
        miniGrid += '</div>';

        return `
          <div class="card">
            <div class="two-col" style="align-items:center;">
              <div>
                <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px;">
                  <span class="badge badge-primary">${escapeHtml(a.exam_code)}</span>
                  <span class="badge badge-info">${escapeHtml(a.exam_date)} &middot; ${escapeHtml(a.session)}</span>
                </div>
                <h3 style="font-size:18px;margin-bottom:6px;">${escapeHtml(a.subject_name)}</h3>
                <div class="text-muted" style="font-size:13px;margin-bottom:14px;">Time: ${escapeHtml(a.start_time)} – ${escapeHtml(a.end_time)}</div>
                <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;">
                  <div style="background:var(--surface-alt);border:1px solid var(--border);border-radius:8px;padding:10px;">
                    <div class="kpi-label" style="font-size:10px;">Hall</div>
                    <div style="font-size:18px;font-weight:800;">${escapeHtml(a.hall_code)}</div>
                    <div class="text-muted" style="font-size:11px;">${escapeHtml(a.hall_name)}</div>
                  </div>
                  <div style="background:var(--primary-soft);border:1px solid #c7d2fe;border-radius:8px;padding:10px;">
                    <div class="kpi-label" style="font-size:10px;color:#4338ca;">Seat</div>
                    <div style="font-size:20px;font-weight:800;color:#3730a3;">${escapeHtml(a.seat_label)}</div>
                    <div style="font-size:11px;color:#4338ca;">Row ${a.row_num}, Col ${a.col_num}</div>
                  </div>
                  <div style="background:var(--surface-alt);border:1px solid var(--border);border-radius:8px;padding:10px;">
                    <div class="kpi-label" style="font-size:10px;">Location</div>
                    <div style="font-size:14px;font-weight:700;">Floor ${a.floor}</div>
                    <div class="text-muted" style="font-size:11px;">${escapeHtml(a.building)}</div>
                  </div>
                </div>
              </div>
              <div>
                <div class="blackboard" style="margin-bottom:10px;font-size:10px;padding:5px;">Front / Blackboard</div>
                <div class="seat-grid-wrap">${miniGrid}</div>
              </div>
            </div>
          </div>`;
      }).join('');
    }
    container.innerHTML = html;
  } catch (err) {
    container.innerHTML = `<div class="card"><div class="alert alert-danger mb-0">${escapeHtml(err.message)}</div></div>`;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const input = document.getElementById('roll-input');
  document.getElementById('lookup-form').addEventListener('submit', (e) => {
    e.preventDefault();
    performLookup(input.value.trim().toUpperCase());
  });
  document.querySelectorAll('.sample-roll').forEach((link) => {
    link.addEventListener('click', (e) => {
      e.preventDefault();
      input.value = link.textContent.trim();
      performLookup(input.value);
    });
  });
});
