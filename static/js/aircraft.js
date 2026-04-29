/* ══════════════════════════════════════════════════════════════════════════
   AIRDROP OPS — Aircraft Floor Plan Interaction
   ══════════════════════════════════════════════════════════════════════════ */

let _flightId   = null;
let _seatData   = {};
let _maxPos     = 29;
let _maxJumpers = 116;
let _currentStick = null;
let _currentPos   = null;
let _seatModal    = null;

const STICKS   = ['P-OB', 'P-IB', 'S-IB', 'S-OB'];
const OUTBOARD = new Set(['P-OB', 'S-OB']);

function initAircraft(flightId, seatData, maxPos, maxJumpers) {
  _flightId   = flightId;
  _seatData   = seatData;
  _maxPos     = maxPos     || 29;
  _maxJumpers = maxJumpers || 116;
  _seatModal  = new bootstrap.Modal(document.getElementById('seatModal'));
  updateAllStats();
}

// ── Seat click / modal ────────────────────────────────────────────────────

function openSeatModal(stick, pos) {
  _currentStick = stick;
  _currentPos   = pos;
  const j = getJumper(stick, pos);

  document.getElementById('modal-stick-display').textContent = stick;
  document.getElementById('modal-pos-display').textContent   = pos;
  document.getElementById('modal-side-display').textContent  =
    stick.startsWith('P') ? 'POORT' : 'STBRD';

  document.getElementById('modal-stick').value = stick;
  document.getElementById('modal-pos').value   = pos;

  setVal('modal-rank',       j ? (j.rank            || '') : '');
  setVal('modal-last-name',  j ? (j.last_name        || '') : '');
  setVal('modal-first-name', j ? (j.first_name       || '') : '');
  setVal('modal-svc-num',    j ? (j.service_number   || '') : '');
  setVal('modal-body-wt',    j ? (j.body_weight      || '') : '');
  setVal('modal-equip-wt',   j ? (j.equipment_weight || '') : '');
  document.getElementById('modal-jm').checked = j ? !!j.is_jumpmaster : false;
  setVal('modal-notes', j ? (j.notes || '') : '');

  document.getElementById('btn-modal-delete').classList.toggle('d-none', !j);
  clearError();
  _seatModal.show();
  document.getElementById('seatModal').addEventListener('shown.bs.modal', () => {
    document.getElementById('modal-last-name').focus();
  }, { once: true });
}

async function saveSeat() {
  clearError();
  const lastName = document.getElementById('modal-last-name').value.trim().toUpperCase();
  if (!lastName) {
    showError('Naam is verplicht.');
    document.getElementById('modal-last-name').focus();
    return;
  }

  const payload = {
    stick:            _currentStick,
    position:         _currentPos,
    last_name:        lastName,
    first_name:       document.getElementById('modal-first-name').value.trim() || null,
    rank:             document.getElementById('modal-rank').value || null,
    service_number:   document.getElementById('modal-svc-num').value.trim() || null,
    body_weight:      parseFloatOrNull(document.getElementById('modal-body-wt').value),
    equipment_weight: parseFloatOrNull(document.getElementById('modal-equip-wt').value),
    is_jumpmaster:    document.getElementById('modal-jm').checked,
    notes:            document.getElementById('modal-notes').value.trim() || null,
  };

  const btn = document.getElementById('btn-modal-save');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Opslaan…';

  try {
    const res  = await fetch(`/api/flight/${_flightId}/jumper`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) { showError(data.error || 'Opslaan mislukt.'); return; }

    if (!_seatData[_currentStick]) _seatData[_currentStick] = {};
    _seatData[_currentStick][String(_currentPos)] = data;
    updateSeatCell(_currentStick, _currentPos, data);
    updateRosterEntry(_currentStick, _currentPos, data);
    updateAllStats();
    _seatModal.hide();
  } catch {
    showError('Netwerkfout — probeer opnieuw.');
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<i class="fas fa-save me-1"></i>Opslaan';
  }
}

async function deleteSeat() {
  if (!confirm(`Springer verwijderen van ${_currentStick} positie ${_currentPos}?`)) return;
  try {
    const res = await fetch(
      `/api/flight/${_flightId}/jumper/${encodeURIComponent(_currentStick)}/${_currentPos}`,
      { method: 'DELETE' }
    );
    if (res.ok) {
      if (_seatData[_currentStick]) delete _seatData[_currentStick][String(_currentPos)];
      updateSeatCell(_currentStick, _currentPos, null);
      removeRosterEntry(_currentStick, _currentPos);
      updateAllStats();
      _seatModal.hide();
    }
  } catch { showError('Netwerkfout — probeer opnieuw.'); }
}

function quickDelete(stick, pos) {
  if (!confirm(`Springer verwijderen van ${stick} positie ${pos}?`)) return;
  fetch(`/api/flight/${_flightId}/jumper/${encodeURIComponent(stick)}/${pos}`, { method: 'DELETE' })
    .then(res => {
      if (res.ok) {
        if (_seatData[stick]) delete _seatData[stick][String(pos)];
        updateSeatCell(stick, pos, null);
        removeRosterEntry(stick, pos);
        updateAllStats();
      }
    });
}

// ── DOM updates ───────────────────────────────────────────────────────────

function updateSeatCell(stick, pos, jumper) {
  const cell = document.getElementById(`seat-${stick}-${pos}`);
  if (!cell) return;
  const isOB = OUTBOARD.has(stick);

  if (jumper) {
    cell.className = `fp-seat ${jumper.is_jumpmaster ? 'jm-seat' : (isOB ? 'outboard' : 'inboard')}`;
    const rank    = jumper.rank ? `<span class="seat-rank">${escHtml(jumper.rank)}</span>` : '';
    const name    = `<span class="seat-name">${escHtml((jumper.last_name || '').substring(0, 9))}</span>`;
    const smBadge = jumper.is_jumpmaster ? '<span class="jm-badge">SM</span>' : '';
    cell.innerHTML = rank + name + smBadge;
  } else {
    cell.className = 'fp-seat empty';
    cell.innerHTML = `<span class="seat-pos-num">${pos}</span>`;
  }
}

function updateRosterEntry(stick, pos, jumper) {
  const key         = stick.replace('-', '');
  const existingRow = document.getElementById(`roster-${stick}-${pos}`);

  if (existingRow) {
    existingRow.innerHTML = rosterRowInner(stick, pos, jumper);
  } else {
    const block = document.querySelector(`#roster-count-${key}`)?.closest('.roster-stick-block');
    if (!block) return;
    block.querySelector('.roster-empty')?.remove();

    const newRow = document.createElement('div');
    newRow.className = 'roster-row';
    newRow.id = `roster-${stick}-${pos}`;
    newRow.innerHTML = rosterRowInner(stick, pos, jumper);

    // Insert sorted descending by position number
    const rows = [...block.querySelectorAll('.roster-row')].filter(r => r.id !== newRow.id);
    let inserted = false;
    for (const row of rows) {
      if (pos > parseInt(row.id.split('-').at(-1))) {
        block.insertBefore(newRow, row);
        inserted = true;
        break;
      }
    }
    if (!inserted) block.appendChild(newRow);
  }
  // Update count badge
  updateRosterCount(stick);
}

function rosterRowInner(stick, pos, jumper) {
  const smBadge   = jumper.is_jumpmaster
    ? '<span class="badge bg-warning text-dark ms-1" style="font-size:.5rem;">SM</span>' : '';
  const firstName = jumper.first_name ? `, ${escHtml(jumper.first_name.charAt(0))}.` : '';
  return `<span class="roster-pos">${pos}</span>
          <span class="roster-rank">${escHtml(jumper.rank || '')}</span>
          <span class="roster-name">${escHtml(jumper.last_name || '')}${firstName}</span>
          ${smBadge}
          <button class="btn-roster-del ms-auto"
                  onclick="quickDelete('${stick}', ${pos})" title="Verwijder">×</button>`;
}

function removeRosterEntry(stick, pos) {
  document.getElementById(`roster-${stick}-${pos}`)?.remove();
  updateRosterCount(stick);

  const key   = stick.replace('-', '');
  const block = document.querySelector(`#roster-count-${key}`)?.closest('.roster-stick-block');
  if (block && block.querySelectorAll('.roster-row').length === 0) {
    const div = document.createElement('div');
    div.className = 'roster-empty';
    div.textContent = 'Geen springers toegewezen';
    block.appendChild(div);
  }
}

function updateRosterCount(stick) {
  const key   = stick.replace('-', '');
  const block = document.querySelector(`#roster-count-${key}`)?.closest('.roster-stick-block');
  if (!block) return;
  const count = block.querySelectorAll('.roster-row').length;
  const el    = document.getElementById(`roster-count-${key}`);
  if (el) el.textContent = `${count}/${_maxPos}`;
  const statEl = document.getElementById(`stat-stick-${key}`);
  if (statEl) statEl.textContent = count;
}

function updateAllStats() {
  let totalCount  = 0;
  let totalWeight = 0;

  for (const stick of STICKS) {
    const stickJumpers = Object.values(_seatData[stick] || {});
    totalCount  += stickJumpers.length;
    for (const j of stickJumpers) totalWeight += (j.body_weight || 0) + (j.equipment_weight || 0);
  }

  const countEl = document.getElementById('stat-count');
  if (countEl) countEl.textContent = totalCount;

  const capEl = document.getElementById('stat-cap');
  if (capEl) capEl.textContent = `${totalCount}/${_maxJumpers} capaciteit`;

  const barEl = document.getElementById('stat-bar');
  if (barEl) barEl.style.width = `${Math.round(totalCount / _maxJumpers * 100)}%`;

  const weightEl = document.getElementById('stat-weight');
  if (weightEl) weightEl.textContent = Math.round(totalWeight);
}

// ── Helpers ───────────────────────────────────────────────────────────────

function getJumper(stick, pos) {
  return (_seatData[stick] || {})[String(pos)] || null;
}
function setVal(id, val) {
  const el = document.getElementById(id);
  if (el) el.value = val ?? '';
}
function parseFloatOrNull(v) {
  const n = parseFloat(v);
  return isNaN(n) ? null : n;
}
function showError(msg) {
  const el = document.getElementById('modal-error');
  if (el) { el.textContent = msg; el.classList.remove('d-none'); }
}
function clearError() {
  document.getElementById('modal-error')?.classList.add('d-none');
}
function escHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

document.addEventListener('keydown', e => {
  if (e.key === 'Enter' && document.getElementById('seatModal')?.classList.contains('show')) {
    if (e.target.tagName !== 'BUTTON') saveSeat();
  }
});
