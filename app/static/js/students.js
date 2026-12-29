let studentsCache = [];

async function loadStudents() {
  const params = new URLSearchParams();
  const q = document.getElementById('filter-q').value.trim();
  const dept = document.getElementById('filter-dept').value;
  const sem = document.getElementById('filter-sem').value;
  const need = document.getElementById('filter-need').value;
  if (q) params.set('q', q);
  if (dept) params.set('department', dept);
  if (sem) params.set('semester', sem);
  if (need) params.set('special_need', need);

  try {
    const data = await apiFetch(`/api/students?${params.toString()}`);
    studentsCache = data.students;

    const deptSelect = document.getElementById('filter-dept');
    const prev = deptSelect.value;
    deptSelect.innerHTML = '<option value="">All Departments</option>' +
      data.departments.map((d) => `<option value="${escapeHtml(d)}">${escapeHtml(d)}</option>`).join('');
    deptSelect.value = prev;

    const tbody = document.getElementById('students-tbody');
    document.getElementById('students-count').textContent = `Showing ${studentsCache.length} student(s)`;
    if (!studentsCache.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-state">No students matched your filters.</td></tr>';
      return;
    }

    tbody.innerHTML = studentsCache.map((s) => `
      <tr>
        <td><strong class="mono">${escapeHtml(s.roll_no)}</strong></td>
        <td>${escapeHtml(s.full_name)}</td>
        <td><span class="badge badge-primary">${escapeHtml(s.department)}</span></td>
        <td>Sem ${s.semester} &middot; ${escapeHtml(s.section)}</td>
        <td class="text-muted">${escapeHtml(s.email || '—')}</td>
        <td><span class="badge ${seatBadgeClass(s.special_need)}">${escapeHtml(formatSpecialNeed(s.special_need))}</span></td>
        <td>
          <div class="btn-group">
            <button class="btn btn-secondary btn-sm" onclick="editStudent(${s.id})">Edit</button>
            <button class="btn btn-danger btn-sm" onclick="deleteStudent(${s.id}, '${escapeHtml(s.roll_no)}')">Delete</button>
          </div>
        </td>
      </tr>
    `).join('');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function resetStudentForm() {
  document.getElementById('student-id').value = '';
  document.getElementById('st-roll').value = '';
  document.getElementById('st-name').value = '';
  document.getElementById('st-dept').value = '';
  document.getElementById('st-sem').value = 5;
  document.getElementById('st-sec').value = 'A';
  document.getElementById('st-email').value = '';
  document.getElementById('st-need').value = 'none';
  document.getElementById('student-modal-title').textContent = 'Add Student';
}

function editStudent(id) {
  const s = studentsCache.find((x) => Number(x.id) === Number(id));
  if (!s) return;
  document.getElementById('student-id').value = s.id;
  document.getElementById('st-roll').value = s.roll_no;
  document.getElementById('st-name').value = s.full_name;
  document.getElementById('st-dept').value = s.department;
  document.getElementById('st-sem').value = s.semester;
  document.getElementById('st-sec').value = s.section;
  document.getElementById('st-email').value = s.email || '';
  document.getElementById('st-need').value = s.special_need;
  document.getElementById('student-modal-title').textContent = `Edit ${s.roll_no}`;
  openModal('student-modal');
}

async function deleteStudent(id, roll) {
  if (!confirm(`Delete student ${roll}?`)) return;
  try {
    await apiFetch(`/api/students/${id}`, { method: 'DELETE' });
    showToast(`Deleted ${roll}`, 'success');
    loadStudents();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  loadStudents();

  document.getElementById('apply-filters-btn').addEventListener('click', loadStudents);
  document.getElementById('filter-q').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') loadStudents();
  });
  ['filter-dept', 'filter-sem', 'filter-need'].forEach((id) => {
    document.getElementById(id).addEventListener('change', loadStudents);
  });

  document.getElementById('add-student-btn').addEventListener('click', () => {
    resetStudentForm();
    openModal('student-modal');
  });

  document.getElementById('student-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = document.getElementById('student-id').value;
    const payload = {
      roll_no: document.getElementById('st-roll').value.trim(),
      full_name: document.getElementById('st-name').value.trim(),
      department: document.getElementById('st-dept').value.trim(),
      semester: Number(document.getElementById('st-sem').value),
      section: document.getElementById('st-sec').value.trim() || 'A',
      email: document.getElementById('st-email').value.trim(),
      special_need: document.getElementById('st-need').value,
    };
    try {
      if (id) {
        await apiFetch(`/api/students/${id}`, { method: 'PUT', body: payload });
        showToast('Student updated', 'success');
      } else {
        await apiFetch('/api/students', { method: 'POST', body: payload });
        showToast('Student added', 'success');
      }
      closeModal('student-modal');
      loadStudents();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });

  document.getElementById('import-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById('csv-file');
    if (!fileInput.files.length) return;
    const formData = new FormData();
    formData.append('file', fileInput.files[0]);
    try {
      const res = await apiFetch('/api/students/import', { method: 'POST', body: formData });
      const errHtml = res.errors.length
        ? `<div class="mt-12" style="font-size:12px;">${res.errors.map(escapeHtml).join('<br>')}</div>`
        : '';
      document.getElementById('import-result').innerHTML = `
        <div class="alert alert-success">
          Imported <strong>${res.inserted}</strong> new student(s). Skipped <strong>${res.skipped}</strong> duplicate/invalid row(s).
          ${errHtml}
        </div>`;
      showToast(`Imported ${res.inserted} student(s)`, 'success');
      fileInput.value = '';
      loadStudents();
    } catch (err) {
      document.getElementById('import-result').innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
    }
  });
});
