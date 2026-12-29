let examsCache = [];

async function loadExams() {
  try {
    examsCache = await apiFetch('/api/exams');
    const tbody = document.getElementById('exams-tbody');
    if (!examsCache.length) {
      tbody.innerHTML = '<tr><td colspan="9" class="empty-state">No exams scheduled yet.</td></tr>';
      return;
    }

    tbody.innerHTML = examsCache.map((ex) => {
      const badge = ex.status === 'allocated'
        ? '<span class="badge badge-success">Allocated</span>'
        : (ex.status === 'completed' ? '<span class="badge badge-info">Completed</span>' : '<span class="badge badge-neutral">Scheduled</span>');
      return `
        <tr>
          <td><strong class="mono">${escapeHtml(ex.exam_code)}</strong></td>
          <td>${escapeHtml(ex.subject_name)}</td>
          <td>${escapeHtml(ex.department)} &middot; Sem ${ex.semester}</td>
          <td>${escapeHtml(ex.exam_date)} <span class="badge badge-primary">${escapeHtml(ex.session)}</span></td>
          <td class="text-muted">${escapeHtml(ex.start_time)}–${escapeHtml(ex.end_time)}</td>
          <td>${escapeHtml(formatMode(ex.seating_mode))}</td>
          <td><strong>${ex.allocated_students}</strong> / ${ex.eligible_students}</td>
          <td>${badge}</td>
          <td>
            <div class="btn-group">
              <button class="btn btn-secondary btn-sm" onclick="editExam(${ex.id})">Edit</button>
              <button class="btn btn-danger btn-sm" onclick="deleteExam(${ex.id}, '${escapeHtml(ex.exam_code)}')">Delete</button>
            </div>
          </td>
        </tr>
      `;
    }).join('');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function resetExamForm() {
  document.getElementById('exam-id').value = '';
  document.getElementById('ex-code').value = '';
  document.getElementById('ex-subject').value = '';
  document.getElementById('ex-dept').value = 'CSE';
  document.getElementById('ex-sem').value = 5;
  document.getElementById('ex-date').value = '2027-01-05';
  document.getElementById('ex-session').value = 'FN';
  document.getElementById('ex-start').value = '09:30';
  document.getElementById('ex-end').value = '12:30';
  document.getElementById('ex-mode').value = 'interleave_exams';
  document.getElementById('exam-modal-title').textContent = 'Schedule Exam';
}

function editExam(id) {
  const ex = examsCache.find((x) => Number(x.id) === Number(id));
  if (!ex) return;
  document.getElementById('exam-id').value = ex.id;
  document.getElementById('ex-code').value = ex.exam_code;
  document.getElementById('ex-subject').value = ex.subject_name;
  document.getElementById('ex-dept').value = ex.department;
  document.getElementById('ex-sem').value = ex.semester;
  document.getElementById('ex-date').value = ex.exam_date;
  document.getElementById('ex-session').value = ex.session;
  document.getElementById('ex-start').value = ex.start_time;
  document.getElementById('ex-end').value = ex.end_time;
  document.getElementById('ex-mode').value = ex.seating_mode;
  document.getElementById('exam-modal-title').textContent = `Edit ${ex.exam_code}`;
  openModal('exam-modal');
}

async function deleteExam(id, code) {
  if (!confirm(`Delete exam ${code} and any seat allocations linked to it?`)) return;
  try {
    await apiFetch(`/api/exams/${id}`, { method: 'DELETE' });
    showToast(`Deleted exam ${code}`, 'success');
    loadExams();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  loadExams();

  document.getElementById('add-exam-btn').addEventListener('click', () => {
    resetExamForm();
    openModal('exam-modal');
  });

  document.getElementById('ex-session').addEventListener('change', (e) => {
    if (e.target.value === 'FN') {
      document.getElementById('ex-start').value = '09:30';
      document.getElementById('ex-end').value = '12:30';
    } else {
      document.getElementById('ex-start').value = '14:00';
      document.getElementById('ex-end').value = '17:00';
    }
  });

  document.getElementById('exam-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = document.getElementById('exam-id').value;
    const payload = {
      exam_code: document.getElementById('ex-code').value.trim(),
      subject_name: document.getElementById('ex-subject').value.trim(),
      department: document.getElementById('ex-dept').value.trim(),
      semester: Number(document.getElementById('ex-sem').value),
      exam_date: document.getElementById('ex-date').value,
      session: document.getElementById('ex-session').value,
      start_time: document.getElementById('ex-start').value,
      end_time: document.getElementById('ex-end').value,
      seating_mode: document.getElementById('ex-mode').value,
    };
    try {
      if (id) {
        await apiFetch(`/api/exams/${id}`, { method: 'PUT', body: payload });
        showToast('Exam updated', 'success');
      } else {
        await apiFetch('/api/exams', { method: 'POST', body: payload });
        showToast('Exam scheduled', 'success');
      }
      closeModal('exam-modal');
      loadExams();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
});
