async function loadDashboard() {
  try {
    const data = await apiFetch('/api/dashboard');
    const k = data.kpis;
    document.getElementById('kpi-students').textContent = k.total_students;
    document.getElementById('kpi-special').textContent = `${k.special_need_students} with special requirements`;
    document.getElementById('kpi-halls').textContent = `${k.active_halls}/${k.total_halls}`;
    document.getElementById('kpi-halls-note').textContent = `${k.total_halls - k.active_halls} under maintenance`;
    document.getElementById('kpi-seats').textContent = k.effective_capacity;
    document.getElementById('kpi-blocked').textContent = `${k.blocked_seats} seat(s) blocked`;
    document.getElementById('kpi-exams').textContent = k.total_exams;
    document.getElementById('kpi-exams-note').textContent = `${k.allocated_exams} allocated`;
    document.getElementById('kpi-alloc').textContent = k.total_allocations;

    // Slots table
    const slotsBody = document.getElementById('slots-tbody');
    if (!data.upcoming_slots.length) {
      slotsBody.innerHTML = '<tr><td colspan="6" class="empty-state">No exams scheduled yet.</td></tr>';
    } else {
      slotsBody.innerHTML = data.upcoming_slots.map((s) => {
        const done = Number(s.allocated_exam_count) === Number(s.exam_count) && Number(s.exam_count) > 0;
        const badge = done
          ? '<span class="badge badge-success">Allocated</span>'
          : (Number(s.allocated_exam_count) > 0 ? '<span class="badge badge-warning">Partial</span>' : '<span class="badge badge-neutral">Pending</span>');
        const linkParam = encodeURIComponent(`${s.exam_date}|${s.session}`);
        const actionBtn = done
          ? `<a class="btn btn-secondary btn-sm" href="/seating-plan?slot=${linkParam}">View Plan</a>`
          : `<a class="btn btn-primary btn-sm" href="/allocate?slot=${linkParam}">Allocate</a>`;
        return `
          <tr>
            <td><strong>${escapeHtml(s.exam_date)}</strong> <span class="badge badge-primary">${escapeHtml(s.session)}</span></td>
            <td class="text-muted">${escapeHtml(s.start_time)}–${escapeHtml(s.end_time)}</td>
            <td>${s.exam_count}</td>
            <td>${s.allocated_students}</td>
            <td>${badge}</td>
            <td>${actionBtn}</td>
          </tr>
        `;
      }).join('');
    }

    // Hall utilization bars
    const hallBars = document.getElementById('hall-bars');
    if (!data.hall_utilization.length) {
      hallBars.innerHTML = '<div class="empty-state">No halls configured.</div>';
    } else {
      hallBars.innerHTML = data.hall_utilization.map((h) => {
        const eff = Math.max(0, Number(h.capacity) - Number(h.blocked_count));
        const pct = eff > 0 ? Math.min(100, Math.round((Number(h.sample_occupied) / eff) * 100)) : 0;
        const statusTag = h.status === 'maintenance' ? ' <span class="badge badge-danger">Maint.</span>' : '';
        const accTag = h.is_accessible ? ' <span class="badge badge-info">Accessible</span>' : '';
        return `
          <div class="bar-row">
            <div class="bar-meta">
              <span><strong>${escapeHtml(h.hall_code)}</strong> ${escapeHtml(h.hall_name)}${statusTag}${accTag}</span>
              <span class="text-muted">${h.sample_occupied}/${eff} (${pct}%)</span>
            </div>
            <div class="bar-track"><div class="bar-fill" style="width:${pct}%;${h.status === 'maintenance' ? 'background:#94a3b8;' : ''}"></div></div>
          </div>
        `;
      }).join('');
    }

    // Recent runs
    const runsBody = document.getElementById('runs-tbody');
    if (!data.recent_runs.length) {
      runsBody.innerHTML = '<tr><td colspan="5" class="empty-state">No allocation runs yet.</td></tr>';
    } else {
      runsBody.innerHTML = data.recent_runs.map((r) => `
        <tr>
          <td><strong>${escapeHtml(r.exam_date)}</strong> ${escapeHtml(r.session)}</td>
          <td>${escapeHtml(formatMode(r.mode_used))}</td>
          <td>${r.allocated_count}/${r.total_students}</td>
          <td>${r.halls_used}</td>
          <td>${r.conflicts_count > 0 ? `<span class="badge badge-warning">${r.conflicts_count}</span>` : '<span class="badge badge-success">0</span>'}</td>
        </tr>
      `).join('');
    }

    // Department bars
    const deptBars = document.getElementById('dept-bars');
    const maxDept = Math.max(1, ...data.dept_breakdown.map((d) => Number(d.count)));
    if (!data.dept_breakdown.length) {
      deptBars.innerHTML = '<div class="empty-state">No students added yet.</div>';
    } else {
      deptBars.innerHTML = data.dept_breakdown.map((d) => {
        const pct = Math.round((Number(d.count) / maxDept) * 100);
        return `
          <div class="bar-row">
            <div class="bar-meta">
              <span><strong>${escapeHtml(d.department)}</strong></span>
              <span class="text-muted">${d.count} students</span>
            </div>
            <div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:linear-gradient(90deg,#059669,#10b981);"></div></div>
          </div>
        `;
      }).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', loadDashboard);
