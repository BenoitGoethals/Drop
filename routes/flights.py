import json
from flask import Blueprint, render_template, request, redirect, url_for, flash
from database import get_db
from repositories.flight_repo import FlightRepository
from repositories.jumper_repo import JumperRepository
from config import (
    AIRCRAFT_CONFIG, AIRCRAFT_TYPES, STICKS, RANKS,
    JUMP_TYPES, JUMP_TYPE_LABEL, JUMP_TYPE_BADGE,
)

flights_bp = Blueprint('flights', __name__)


def _flight_or_404(fid: int):
    repo = FlightRepository(get_db())
    flight = repo.get(fid)
    if not flight:
        flash('Missie niet gevonden.', 'danger')
        return None, redirect(url_for('flights.index'))
    return flight, None


@flights_bp.route('/')
def index():
    flights = FlightRepository(get_db()).list_all()
    return render_template('index.html', flights=flights,
                           aircraft_config=AIRCRAFT_CONFIG,
                           jump_type_label=JUMP_TYPE_LABEL)


@flights_bp.route('/flight/new', methods=['GET', 'POST'])
def new_flight():
    if request.method == 'POST':
        fid = FlightRepository(get_db()).create(
            mission_name=request.form['mission_name'],
            dtg=request.form['dtg'],
            tot=request.form['tot'],
            aircraft=request.form.get('aircraft') or 'A-400M',
            unit=request.form.get('unit') or None,
            dz_name=request.form.get('dz_name') or None,
            altitude=request.form.get('altitude') or None,
            jump_type=request.form.get('jump_type') or 'DAG_TRAINING',
            notes=request.form.get('notes') or None,
        )
        flash('Missie aangemaakt.', 'success')
        return redirect(url_for('flights.flight_detail', fid=fid))
    return render_template('flight_form.html', flight=None, ranks=RANKS,
                           aircraft_types=AIRCRAFT_TYPES, jump_types=JUMP_TYPES)


@flights_bp.route('/flight/<int:fid>')
def flight_detail(fid: int):
    flight, err = _flight_or_404(fid)
    if err:
        return err
    db = get_db()
    jr = JumperRepository(db)
    positions = jr.positions(fid)
    stats = FlightRepository(db).stats(fid)
    ac = AIRCRAFT_CONFIG.get(flight['aircraft'], AIRCRAFT_CONFIG['A-400M'])
    return render_template(
        'flight_detail.html',
        flight=flight,
        positions=positions,
        positions_json=json.dumps(positions),
        sticks=STICKS,
        ranks=RANKS,
        stats=stats,
        max_pos=ac['max_pos'],
        max_jumpers=ac['max_jumpers'],
        has_ramp=ac['has_ramp'],
        jt_label=JUMP_TYPE_LABEL.get(flight['jump_type'], flight['jump_type']),
        jt_badge=JUMP_TYPE_BADGE.get(flight['jump_type'], 'bg-secondary'),
    )


@flights_bp.route('/flight/<int:fid>/status', methods=['POST'])
def set_flight_status(fid: int):
    new_status = request.form.get('status', 'planned')
    repo = FlightRepository(get_db())
    if not repo.get(fid):
        flash('Missie niet gevonden.', 'danger')
        return redirect(url_for('flights.index'))
    try:
        repo.set_status(fid, new_status)
    except ValueError:
        flash('Ongeldige status.', 'danger')
        return redirect(url_for('flights.flight_detail', fid=fid))
    msgs = {
        'executed':  ('Drop geregistreerd als uitgevoerd. Springers tellen mee voor SAP.', 'success'),
        'cancelled': ('Drop geannuleerd. Springers tellen niet mee voor SAP.', 'warning'),
        'planned':   ('Drop teruggezet naar gepland.', 'info'),
    }
    msg, cat = msgs[new_status]
    flash(msg, cat)
    return redirect(url_for('flights.flight_detail', fid=fid))


@flights_bp.route('/flight/<int:fid>/edit', methods=['GET', 'POST'])
def edit_flight(fid: int):
    repo = FlightRepository(get_db())
    flight = repo.get(fid)
    if not flight:
        flash('Missie niet gevonden.', 'danger')
        return redirect(url_for('flights.index'))
    if request.method == 'POST':
        repo.update(
            fid,
            mission_name=request.form['mission_name'],
            dtg=request.form['dtg'],
            tot=request.form['tot'],
            aircraft=request.form.get('aircraft') or 'A-400M',
            unit=request.form.get('unit') or None,
            dz_name=request.form.get('dz_name') or None,
            altitude=request.form.get('altitude') or None,
            jump_type=request.form.get('jump_type') or 'DAG_TRAINING',
            notes=request.form.get('notes') or None,
        )
        flash('Missie bijgewerkt.', 'success')
        return redirect(url_for('flights.flight_detail', fid=fid))
    return render_template('flight_form.html', flight=flight, ranks=RANKS,
                           aircraft_types=AIRCRAFT_TYPES, jump_types=JUMP_TYPES)


@flights_bp.route('/flight/<int:fid>/delete', methods=['POST'])
def delete_flight(fid: int):
    FlightRepository(get_db()).delete(fid)
    flash('Missie verwijderd.', 'warning')
    return redirect(url_for('flights.index'))


@flights_bp.route('/flight/<int:fid>/manifest')
def manifest(fid: int):
    flight, err = _flight_or_404(fid)
    if err:
        return err
    db = get_db()
    jr = JumperRepository(db)
    sticks_data = {stick: jr.list_by_stick(fid, stick) for stick in STICKS}
    stats = FlightRepository(db).stats(fid)
    ac = AIRCRAFT_CONFIG.get(flight['aircraft'], AIRCRAFT_CONFIG['A-400M'])
    return render_template(
        'manifest.html',
        flight=flight,
        sticks_data=sticks_data,
        sticks=STICKS,
        total_jumpers=stats['count'],
        total_weight=stats['total_weight'],
        max_pos=ac['max_pos'],
        max_jumpers=ac['max_jumpers'],
        has_ramp=ac['has_ramp'],
        jt_label=JUMP_TYPE_LABEL.get(flight['jump_type'], flight['jump_type']),
        jt_badge=JUMP_TYPE_BADGE.get(flight['jump_type'], 'bg-secondary'),
    )
