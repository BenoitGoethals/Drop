from flask import Flask, render_template, request, redirect, url_for, jsonify, flash
import sqlite3
import json
import os
from datetime import datetime
from collections import defaultdict

app = Flask(__name__)
app.secret_key = 'airborne_drop_ops_secret_2024'

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'drop.db')
STICKS = ['P-OB', 'P-IB', 'S-IB', 'S-OB']

AIRCRAFT_CONFIG = {
    'A-400M': {'max_pos': 29, 'max_jumpers': 116, 'has_ramp': True},
    'C-130':  {'max_pos': 15, 'max_jumpers':  60, 'has_ramp': False},
    'C-17':   {'max_pos': 25, 'max_jumpers': 100, 'has_ramp': True},
    'C-160':  {'max_pos': 12, 'max_jumpers':  48, 'has_ramp': False},
}
AIRCRAFT_TYPES = list(AIRCRAFT_CONFIG.keys())

RANKS = [
    'Sdt', 'Sdt 1Kl', 'Kpl',
    'Sgt', 'Sgt-Maj', '1Sgt-Maj', 'Adj', 'Adj-Maj',
    'OLt', 'Lt', 'Kpt', 'Kpt-Cdt', 'Maj', 'LtKol', 'Kol',
]

JUMP_TYPES = [
    ('DAG_TRAINING',   'Dag — Trainingsprong',  'bg-success'),
    ('NACHT_TRAINING', 'Nacht — Trainingsprong', 'bg-dark'),
    ('DAG_GEVECHT',    'Dag — Gevechtssprong',   'bg-warning text-dark'),
    ('NACHT_GEVECHT',  'Nacht — Gevechtssprong', 'bg-danger'),
    ('HALO',           'HALO — Hoog Hoogte / Laag Opening', 'bg-primary'),
    ('HAHO',           'HAHO — Hoog Hoogte / Hoog Opening', 'bg-info text-dark'),
]
JUMP_TYPE_LABEL = {code: label for code, label, _ in JUMP_TYPES}
JUMP_TYPE_BADGE = {code: badge for code, _, badge in JUMP_TYPES}

# SAP qualification thresholds (per calendar year)
SAP_TOTAL_MIN = 4
SAP_EQUIP_MIN = 2
SAP_NIGHT_MIN = 1


# ── SAP helpers ───────────────────────────────────────────────────────────────

def dtg_year(dtg):
    """Extract 4-digit year from DDHHMMZMONYY military DTG (e.g. 291400ZAPR26 → 2026)."""
    try:
        return 2000 + int(str(dtg)[-2:])
    except (ValueError, TypeError, IndexError):
        return None


def is_night_jump(jump_type):
    return bool(jump_type and 'NACHT' in jump_type)


def compute_sap(jumps):
    """Return SAP qualification dict for a list of jump dicts."""
    total = len(jumps)
    with_equip = sum(1 for j in jumps if j.get('with_equipment'))
    night = sum(1 for j in jumps if is_night_jump(j.get('jump_type')))
    qualified = (total >= SAP_TOTAL_MIN and
                 with_equip >= SAP_EQUIP_MIN and
                 night >= SAP_NIGHT_MIN)
    return dict(total=total, with_equip=with_equip, night=night, qualified=qualified)


# ── DB helpers ────────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_aircraft_config(aircraft):
    return AIRCRAFT_CONFIG.get(aircraft, AIRCRAFT_CONFIG['A-400M'])


def _add_col(db, table, col, definition):
    """Add a column only if it doesn't exist yet."""
    existing = [r[1] for r in db.execute(f'PRAGMA table_info({table})').fetchall()]
    if col not in existing:
        db.execute(f'ALTER TABLE {table} ADD COLUMN {col} {definition}')


def init_db():
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS personnel (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            service_number TEXT    NOT NULL UNIQUE,
            last_name      TEXT    NOT NULL,
            first_name     TEXT,
            rank           TEXT,
            unit           TEXT,
            body_weight    REAL,
            equip_weight   REAL,
            notes          TEXT,
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS flights (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            mission_name TEXT    NOT NULL,
            dtg          TEXT    NOT NULL,
            tot          TEXT    NOT NULL,
            aircraft     TEXT    NOT NULL DEFAULT 'A-400M',
            unit         TEXT,
            dz_name      TEXT,
            altitude     INTEGER,
            jump_type    TEXT    NOT NULL DEFAULT 'DAG_TRAINING',
            notes        TEXT,
            status       TEXT    NOT NULL DEFAULT 'planned',
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS jumpers (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            flight_id        INTEGER NOT NULL REFERENCES flights(id) ON DELETE CASCADE,
            stick            TEXT    NOT NULL CHECK(stick IN ('P-OB','P-IB','S-IB','S-OB')),
            position         INTEGER NOT NULL CHECK(position >= 1),
            personnel_id     INTEGER REFERENCES personnel(id) ON DELETE SET NULL,
            last_name        TEXT    NOT NULL,
            first_name       TEXT,
            rank             TEXT,
            service_number   TEXT,
            body_weight      REAL,
            equipment_weight REAL,
            with_equipment   INTEGER NOT NULL DEFAULT 1,
            is_jumpmaster    INTEGER NOT NULL DEFAULT 0,
            notes            TEXT,
            UNIQUE(flight_id, stick, position)
        );
    """)
    db.commit()

    _add_col(db, 'flights',  'jump_type', "TEXT NOT NULL DEFAULT 'DAG_TRAINING'")
    _add_col(db, 'flights',  'status',    "TEXT NOT NULL DEFAULT 'planned'")
    _add_col(db, 'jumpers',  'with_equipment', 'INTEGER NOT NULL DEFAULT 1')
    _add_col(db, 'jumpers',  'personnel_id', 'INTEGER REFERENCES personnel(id) ON DELETE SET NULL')
    # Migrate legacy is_executed boolean → status column
    existing_cols = [r[1] for r in db.execute('PRAGMA table_info(flights)').fetchall()]
    if 'is_executed' in existing_cols:
        db.execute("UPDATE flights SET status='executed' WHERE is_executed=1 AND status='planned'")
    _migrate_position_constraint(db)
    db.commit()
    db.close()


def _migrate_position_constraint(db):
    """Expand position CHECK constraint if it was created with old ≤15 limit."""
    try:
        db.execute(
            "INSERT INTO jumpers (flight_id,stick,position,last_name) "
            "VALUES (-99,'P-OB',29,'__mig__')"
        )
        db.execute("DELETE FROM jumpers WHERE flight_id=-99")
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        db.execute("PRAGMA foreign_keys = OFF")
        db.execute("""CREATE TABLE jumpers_v2 (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            flight_id INTEGER NOT NULL,
            stick TEXT NOT NULL CHECK(stick IN ('P-OB','P-IB','S-IB','S-OB')),
            position INTEGER NOT NULL CHECK(position >= 1),
            personnel_id INTEGER,
            last_name TEXT NOT NULL, first_name TEXT, rank TEXT,
            service_number TEXT, body_weight REAL, equipment_weight REAL,
            with_equipment INTEGER NOT NULL DEFAULT 1,
            is_jumpmaster INTEGER NOT NULL DEFAULT 0, notes TEXT,
            UNIQUE(flight_id, stick, position))""")
        db.execute("""INSERT INTO jumpers_v2
            SELECT id,flight_id,stick,position,NULL,last_name,first_name,rank,
                   service_number,body_weight,equipment_weight,
                   COALESCE(with_equipment,1),is_jumpmaster,notes FROM jumpers""")
        db.execute("DROP TABLE jumpers")
        db.execute("ALTER TABLE jumpers_v2 RENAME TO jumpers")
        db.execute("PRAGMA foreign_keys = ON")
        db.commit()


# ── Data helpers ──────────────────────────────────────────────────────────────

def build_positions(flight_id):
    db = get_db()
    rows = db.execute('SELECT * FROM jumpers WHERE flight_id=?', (flight_id,)).fetchall()
    db.close()
    pos = {s: {} for s in STICKS}
    for r in rows:
        pos[r['stick']][r['position']] = dict(r)
    return pos


def flight_stats(flight_id):
    db = get_db()
    row = db.execute("""
        SELECT COUNT(*) AS cnt,
               COALESCE(SUM(
                   COALESCE(body_weight,0) +
                   CASE WHEN with_equipment=1 THEN COALESCE(equipment_weight,0) ELSE 0 END
               ), 0) AS tw
        FROM jumpers WHERE flight_id=?
    """, (flight_id,)).fetchone()
    db.close()
    return {'count': row['cnt'], 'total_weight': row['tw']}


# ── Page routes ───────────────────────────────────────────────────────────────

@app.route('/')
def index():
    db = get_db()
    flights = db.execute("""
        SELECT f.*,
               COUNT(j.id) AS jumper_count,
               COALESCE(SUM(
                   COALESCE(j.body_weight,0) +
                   CASE WHEN j.with_equipment=1 THEN COALESCE(j.equipment_weight,0) ELSE 0 END
               ), 0) AS total_weight
        FROM flights f
        LEFT JOIN jumpers j ON f.id = j.flight_id
        GROUP BY f.id ORDER BY f.created_at DESC
    """).fetchall()
    db.close()
    return render_template('index.html', flights=flights,
                           aircraft_config=AIRCRAFT_CONFIG,
                           jump_type_label=JUMP_TYPE_LABEL)


@app.route('/flight/new', methods=['GET', 'POST'])
def new_flight():
    if request.method == 'POST':
        db = get_db()
        cur = db.execute("""
            INSERT INTO flights (mission_name,dtg,tot,aircraft,unit,dz_name,altitude,jump_type,notes)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (
            request.form['mission_name'], request.form['dtg'], request.form['tot'],
            request.form.get('aircraft') or 'A-400M',
            request.form.get('unit') or None,
            request.form.get('dz_name') or None,
            request.form.get('altitude') or None,
            request.form.get('jump_type') or 'DAG_TRAINING',
            request.form.get('notes') or None,
        ))
        db.commit()
        fid = cur.lastrowid
        db.close()
        flash('Missie aangemaakt.', 'success')
        return redirect(url_for('flight_detail', fid=fid))
    return render_template('flight_form.html', flight=None, ranks=RANKS,
                           aircraft_types=AIRCRAFT_TYPES, jump_types=JUMP_TYPES)


@app.route('/flight/<int:fid>')
def flight_detail(fid):
    db = get_db()
    flight = db.execute('SELECT * FROM flights WHERE id=?', (fid,)).fetchone()
    db.close()
    if not flight:
        flash('Missie niet gevonden.', 'danger')
        return redirect(url_for('index'))
    positions = build_positions(fid)
    stats = flight_stats(fid)
    ac = get_aircraft_config(flight['aircraft'])
    jt_label = JUMP_TYPE_LABEL.get(flight['jump_type'], flight['jump_type'])
    jt_badge = JUMP_TYPE_BADGE.get(flight['jump_type'], 'bg-secondary')
    return render_template('flight_detail.html',
                           flight=flight, positions=positions,
                           positions_json=json.dumps(positions),
                           sticks=STICKS, ranks=RANKS, stats=stats,
                           max_pos=ac['max_pos'], max_jumpers=ac['max_jumpers'],
                           has_ramp=ac['has_ramp'],
                           jt_label=jt_label, jt_badge=jt_badge)


@app.route('/flight/<int:fid>/status', methods=['POST'])
def set_flight_status(fid):
    new_status = request.form.get('status', 'planned')
    if new_status not in ('planned', 'executed', 'cancelled'):
        flash('Ongeldige status.', 'danger')
        return redirect(url_for('flight_detail', fid=fid))
    db = get_db()
    if not db.execute('SELECT id FROM flights WHERE id=?', (fid,)).fetchone():
        db.close()
        flash('Missie niet gevonden.', 'danger')
        return redirect(url_for('index'))
    db.execute('UPDATE flights SET status=? WHERE id=?', (new_status, fid))
    db.commit()
    db.close()
    msgs = {
        'executed':  ('Drop geregistreerd als uitgevoerd. Springers tellen mee voor SAP.', 'success'),
        'cancelled': ('Drop geannuleerd. Springers tellen niet mee voor SAP.', 'warning'),
        'planned':   ('Drop teruggezet naar gepland.', 'info'),
    }
    msg, cat = msgs[new_status]
    flash(msg, cat)
    return redirect(url_for('flight_detail', fid=fid))


@app.route('/flight/<int:fid>/edit', methods=['GET', 'POST'])
def edit_flight(fid):
    db = get_db()
    flight = db.execute('SELECT * FROM flights WHERE id=?', (fid,)).fetchone()
    if not flight:
        db.close()
        flash('Missie niet gevonden.', 'danger')
        return redirect(url_for('index'))
    if request.method == 'POST':
        db.execute("""
            UPDATE flights SET mission_name=?,dtg=?,tot=?,aircraft=?,unit=?,
                               dz_name=?,altitude=?,jump_type=?,notes=?
            WHERE id=?
        """, (
            request.form['mission_name'], request.form['dtg'], request.form['tot'],
            request.form.get('aircraft') or 'A-400M',
            request.form.get('unit') or None,
            request.form.get('dz_name') or None,
            request.form.get('altitude') or None,
            request.form.get('jump_type') or 'DAG_TRAINING',
            request.form.get('notes') or None,
            fid,
        ))
        db.commit()
        db.close()
        flash('Missie bijgewerkt.', 'success')
        return redirect(url_for('flight_detail', fid=fid))
    db.close()
    return render_template('flight_form.html', flight=flight, ranks=RANKS,
                           aircraft_types=AIRCRAFT_TYPES, jump_types=JUMP_TYPES)


@app.route('/flight/<int:fid>/delete', methods=['POST'])
def delete_flight(fid):
    db = get_db()
    db.execute('DELETE FROM flights WHERE id=?', (fid,))
    db.commit()
    db.close()
    flash('Missie verwijderd.', 'warning')
    return redirect(url_for('index'))


@app.route('/flight/<int:fid>/manifest')
def manifest(fid):
    db = get_db()
    flight = db.execute('SELECT * FROM flights WHERE id=?', (fid,)).fetchone()
    if not flight:
        db.close()
        flash('Missie niet gevonden.', 'danger')
        return redirect(url_for('index'))
    ac = get_aircraft_config(flight['aircraft'])
    sticks_data = {}
    for stick in STICKS:
        sticks_data[stick] = db.execute(
            'SELECT * FROM jumpers WHERE flight_id=? AND stick=? ORDER BY position DESC',
            (fid, stick)
        ).fetchall()
    total_jumpers = db.execute('SELECT COUNT(*) FROM jumpers WHERE flight_id=?', (fid,)).fetchone()[0]
    total_weight = db.execute("""
        SELECT COALESCE(SUM(
            COALESCE(body_weight,0) +
            CASE WHEN with_equipment=1 THEN COALESCE(equipment_weight,0) ELSE 0 END
        ), 0) FROM jumpers WHERE flight_id=?
    """, (fid,)).fetchone()[0]
    db.close()
    return render_template('manifest.html', flight=flight,
                           sticks_data=sticks_data, sticks=STICKS,
                           total_jumpers=total_jumpers, total_weight=total_weight,
                           max_pos=ac['max_pos'], max_jumpers=ac['max_jumpers'],
                           has_ramp=ac['has_ramp'],
                           jt_label=JUMP_TYPE_LABEL.get(flight['jump_type'], flight['jump_type']),
                           jt_badge=JUMP_TYPE_BADGE.get(flight['jump_type'], 'bg-secondary'))


# ── Personnel routes ──────────────────────────────────────────────────────────

@app.route('/personnel')
def personnel_list():
    db = get_db()
    q = request.args.get('q', '').strip()
    current_year = datetime.now().year

    base_query = """
        SELECT p.*,
            (SELECT COUNT(*) FROM jumpers j JOIN flights f ON f.id=j.flight_id
             WHERE j.personnel_id=p.id AND f.status='executed') AS total_jumps,
            (SELECT COUNT(*) FROM jumpers j JOIN flights f ON f.id=j.flight_id
             WHERE j.personnel_id=p.id AND f.status='executed'
             AND (2000+CAST(SUBSTR(f.dtg,11,2) AS INTEGER))=?) AS jumps_cy,
            (SELECT COUNT(*) FROM jumpers j JOIN flights f ON f.id=j.flight_id
             WHERE j.personnel_id=p.id AND f.status='executed' AND j.with_equipment=1
             AND (2000+CAST(SUBSTR(f.dtg,11,2) AS INTEGER))=?) AS equip_cy,
            (SELECT COUNT(*) FROM jumpers j JOIN flights f ON f.id=j.flight_id
             WHERE j.personnel_id=p.id AND f.status='executed' AND f.jump_type LIKE 'NACHT%'
             AND (2000+CAST(SUBSTR(f.dtg,11,2) AS INTEGER))=?) AS night_cy
        FROM personnel p
    """
    args = [current_year, current_year, current_year]

    if q:
        base_query += " WHERE p.service_number LIKE ? OR p.last_name LIKE ? OR p.first_name LIKE ?"
        args += [f'%{q}%', f'%{q}%', f'%{q}%']

    base_query += " ORDER BY p.last_name, p.first_name"
    persons = db.execute(base_query, args).fetchall()
    db.close()

    return render_template('personnel.html', persons=persons, q=q, ranks=RANKS,
                           current_year=current_year,
                           SAP_TOTAL_MIN=SAP_TOTAL_MIN,
                           SAP_EQUIP_MIN=SAP_EQUIP_MIN,
                           SAP_NIGHT_MIN=SAP_NIGHT_MIN)


@app.route('/personnel/new', methods=['GET', 'POST'])
def personnel_new():
    if request.method == 'POST':
        db = get_db()
        try:
            db.execute("""
                INSERT INTO personnel
                  (service_number,last_name,first_name,rank,unit,body_weight,equip_weight,notes)
                VALUES (?,?,?,?,?,?,?,?)
            """, (
                request.form['service_number'].strip(),
                request.form['last_name'].strip().upper(),
                (request.form.get('first_name') or '').strip() or None,
                request.form.get('rank') or None,
                (request.form.get('unit') or '').strip() or None,
                request.form.get('body_weight') or None,
                request.form.get('equip_weight') or None,
                (request.form.get('notes') or '').strip() or None,
            ))
            db.commit()
            flash('Personeelslid toegevoegd.', 'success')
            return redirect(url_for('personnel_list'))
        except sqlite3.IntegrityError:
            flash('Stamnummer bestaat al.', 'danger')
        finally:
            db.close()
    return render_template('personnel_form.html', person=None, ranks=RANKS)


@app.route('/personnel/<int:pid>')
def personnel_detail(pid):
    db = get_db()
    person = db.execute('SELECT * FROM personnel WHERE id=?', (pid,)).fetchone()
    if not person:
        db.close()
        flash('Personeelslid niet gevonden.', 'danger')
        return redirect(url_for('personnel_list'))

    jumps = db.execute("""
        SELECT j.*, f.mission_name, f.dtg, f.jump_type AS flight_jump_type,
               f.aircraft, f.dz_name, f.id AS flight_id
        FROM jumpers j
        JOIN flights f ON f.id = j.flight_id
        WHERE j.personnel_id = ? AND f.status = 'executed'
        ORDER BY f.dtg DESC
    """, (pid,)).fetchall()
    db.close()

    jumps = [dict(j) for j in jumps]
    # Use flight's jump_type for SAP calculation
    for j in jumps:
        j['jump_type'] = j['flight_jump_type']

    by_year = defaultdict(list)
    for j in jumps:
        yr = dtg_year(j['dtg'])
        if yr:
            by_year[yr].append(j)

    current_year = datetime.now().year
    years_sorted = sorted(by_year.keys(), reverse=True)
    year_stats = {yr: compute_sap(by_year[yr]) for yr in years_sorted}
    current_sap = compute_sap(by_year.get(current_year, []))

    return render_template('personnel_detail.html',
                           person=person, jumps=jumps,
                           by_year=by_year, years_sorted=years_sorted,
                           year_stats=year_stats,
                           current_year=current_year,
                           current_sap=current_sap,
                           jump_type_label=JUMP_TYPE_LABEL,
                           jump_type_badge=JUMP_TYPE_BADGE,
                           SAP_TOTAL_MIN=SAP_TOTAL_MIN,
                           SAP_EQUIP_MIN=SAP_EQUIP_MIN,
                           SAP_NIGHT_MIN=SAP_NIGHT_MIN)


@app.route('/personnel/<int:pid>/edit', methods=['GET', 'POST'])
def personnel_edit(pid):
    db = get_db()
    person = db.execute('SELECT * FROM personnel WHERE id=?', (pid,)).fetchone()
    if not person:
        db.close()
        flash('Personeelslid niet gevonden.', 'danger')
        return redirect(url_for('personnel_list'))
    if request.method == 'POST':
        try:
            db.execute("""
                UPDATE personnel SET service_number=?,last_name=?,first_name=?,rank=?,
                    unit=?,body_weight=?,equip_weight=?,notes=? WHERE id=?
            """, (
                request.form['service_number'].strip(),
                request.form['last_name'].strip().upper(),
                (request.form.get('first_name') or '').strip() or None,
                request.form.get('rank') or None,
                (request.form.get('unit') or '').strip() or None,
                request.form.get('body_weight') or None,
                request.form.get('equip_weight') or None,
                (request.form.get('notes') or '').strip() or None,
                pid,
            ))
            db.commit()
            flash('Personeelslid bijgewerkt.', 'success')
            return redirect(url_for('personnel_list'))
        except sqlite3.IntegrityError:
            flash('Stamnummer bestaat al.', 'danger')
        finally:
            db.close()
    db.close()
    return render_template('personnel_form.html', person=person, ranks=RANKS)


@app.route('/personnel/<int:pid>/delete', methods=['POST'])
def personnel_delete(pid):
    db = get_db()
    db.execute('DELETE FROM personnel WHERE id=?', (pid,))
    db.commit()
    db.close()
    flash('Personeelslid verwijderd.', 'warning')
    return redirect(url_for('personnel_list'))


# ── SAP Overview ──────────────────────────────────────────────────────────────

@app.route('/sap')
def sap_overview():
    db = get_db()
    current_year = datetime.now().year
    persons = db.execute('SELECT * FROM personnel ORDER BY last_name, first_name').fetchall()

    qualified = []
    not_qualified = []

    for person in persons:
        jumps = db.execute("""
            SELECT j.with_equipment, f.jump_type, f.dtg
            FROM jumpers j
            JOIN flights f ON f.id = j.flight_id
            WHERE j.personnel_id = ? AND f.status = 'executed'
        """, (person['id'],)).fetchall()

        year_jumps = [dict(j) for j in jumps if dtg_year(j['dtg']) == current_year]
        sap = compute_sap(year_jumps)
        entry = {'person': dict(person), 'sap': sap}
        if sap['qualified']:
            qualified.append(entry)
        else:
            not_qualified.append(entry)

    db.close()
    return render_template('sap.html',
                           qualified=qualified,
                           not_qualified=not_qualified,
                           current_year=current_year,
                           SAP_TOTAL_MIN=SAP_TOTAL_MIN,
                           SAP_EQUIP_MIN=SAP_EQUIP_MIN,
                           SAP_NIGHT_MIN=SAP_NIGHT_MIN)


# ── API ───────────────────────────────────────────────────────────────────────

@app.route('/api/personnel/search')
def api_personnel_search():
    q = request.args.get('q', '').strip()
    if not q:
        return jsonify([])
    db = get_db()
    rows = db.execute("""
        SELECT id, service_number, rank, last_name, first_name, unit, body_weight, equip_weight
        FROM personnel
        WHERE service_number LIKE ? OR last_name LIKE ? OR first_name LIKE ?
        ORDER BY last_name LIMIT 10
    """, (f'{q}%', f'%{q}%', f'%{q}%')).fetchall()
    db.close()
    return jsonify([dict(r) for r in rows])


@app.route('/api/personnel/<int:pid>')
def api_personnel_get(pid):
    db = get_db()
    p = db.execute('SELECT * FROM personnel WHERE id=?', (pid,)).fetchone()
    db.close()
    return jsonify(dict(p) if p else None)


@app.route('/api/flight/<int:fid>/jumper', methods=['POST'])
def api_set_jumper(fid):
    data = request.get_json(silent=True)
    if not data:
        return jsonify(error='No JSON body'), 400
    stick = data.get('stick')
    pos   = data.get('position')
    if stick not in STICKS:
        return jsonify(error='Ongeldige stick'), 400
    db = get_db()
    flight = db.execute('SELECT aircraft FROM flights WHERE id=?', (fid,)).fetchone()
    if not flight:
        db.close()
        return jsonify(error='Missie niet gevonden'), 404
    ac = get_aircraft_config(flight['aircraft'])
    if not isinstance(pos, int) or pos < 1 or pos > ac['max_pos']:
        db.close()
        return jsonify(error=f"Positie moet 1–{ac['max_pos']} zijn voor {flight['aircraft']}"), 400
    if not data.get('last_name', '').strip():
        db.close()
        return jsonify(error='Naam vereist'), 400

    existing = db.execute(
        'SELECT id FROM jumpers WHERE flight_id=? AND stick=? AND position=?', (fid, stick, pos)
    ).fetchone()
    vals = (
        data['last_name'].strip().upper(),
        (data.get('first_name') or '').strip() or None,
        data.get('rank') or None,
        (data.get('service_number') or '').strip() or None,
        data.get('body_weight') or None,
        data.get('equipment_weight') or None,
        int(bool(data.get('with_equipment', True))),
        int(bool(data.get('is_jumpmaster'))),
        data.get('personnel_id') or None,
        (data.get('notes') or '').strip() or None,
    )
    if existing:
        db.execute("""
            UPDATE jumpers SET last_name=?,first_name=?,rank=?,service_number=?,
                body_weight=?,equipment_weight=?,with_equipment=?,is_jumpmaster=?,
                personnel_id=?,notes=? WHERE id=?
        """, (*vals, existing['id']))
    else:
        db.execute("""
            INSERT INTO jumpers
              (flight_id,stick,position,last_name,first_name,rank,service_number,
               body_weight,equipment_weight,with_equipment,is_jumpmaster,personnel_id,notes)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (fid, stick, pos, *vals))
    db.commit()
    j = db.execute(
        'SELECT * FROM jumpers WHERE flight_id=? AND stick=? AND position=?', (fid, stick, pos)
    ).fetchone()
    db.close()
    return jsonify(dict(j))


@app.route('/api/flight/<int:fid>/jumper/<stick>/<int:pos>', methods=['GET'])
def api_get_jumper(fid, stick, pos):
    if stick not in STICKS or pos < 1:
        return jsonify(None)
    db = get_db()
    j = db.execute(
        'SELECT * FROM jumpers WHERE flight_id=? AND stick=? AND position=?', (fid, stick, pos)
    ).fetchone()
    db.close()
    return jsonify(dict(j) if j else None)


@app.route('/api/flight/<int:fid>/jumper/<stick>/<int:pos>', methods=['DELETE'])
def api_delete_jumper(fid, stick, pos):
    if stick not in STICKS or pos < 1:
        return jsonify(error='Ongeldig'), 400
    db = get_db()
    db.execute('DELETE FROM jumpers WHERE flight_id=? AND stick=? AND position=?', (fid, stick, pos))
    db.commit()
    db.close()
    return jsonify(success=True)


@app.route('/api/flight/<int:fid>/stats')
def api_stats(fid):
    return jsonify(flight_stats(fid))


if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)
