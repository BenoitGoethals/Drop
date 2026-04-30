from flask import Blueprint, request, jsonify
from database import get_db
from repositories.flight_repo import FlightRepository
from repositories.jumper_repo import JumperRepository
from repositories.personnel_repo import PersonnelRepository
from config import STICKS, AIRCRAFT_CONFIG

api_bp = Blueprint('api', __name__, url_prefix='/api')


@api_bp.route('/personnel/search')
def personnel_search():
    q = request.args.get('q', '').strip()
    if not q:
        return jsonify([])
    rows = PersonnelRepository(get_db()).search(q)
    return jsonify([dict(r) for r in rows])


@api_bp.route('/personnel/<int:pid>')
def personnel_get(pid: int):
    p = PersonnelRepository(get_db()).get(pid)
    return jsonify(dict(p) if p else None)


@api_bp.route('/flight/<int:fid>/jumper', methods=['POST'])
def set_jumper(fid: int):
    data = request.get_json(silent=True)
    if not data:
        return jsonify(error='No JSON body'), 400

    stick = data.get('stick')
    pos = data.get('position')

    if stick not in STICKS:
        return jsonify(error='Ongeldige stick'), 400

    db = get_db()
    flight = FlightRepository(db).get(fid)
    if not flight:
        return jsonify(error='Missie niet gevonden'), 404

    jr = JumperRepository(db)
    if not jr.validate_position(flight['aircraft'], pos if isinstance(pos, int) else 0):
        max_pos = AIRCRAFT_CONFIG.get(flight['aircraft'], AIRCRAFT_CONFIG['A-400M'])['max_pos']
        return jsonify(error=f'Positie moet 1–{max_pos} zijn voor {flight["aircraft"]}'), 400

    if not data.get('last_name', '').strip():
        return jsonify(error='Naam vereist'), 400

    jumper = jr.upsert(
        flight_id=fid,
        stick=stick,
        position=pos,
        last_name=data['last_name'].strip().upper(),
        first_name=(data.get('first_name') or '').strip() or None,
        rank=data.get('rank') or None,
        service_number=(data.get('service_number') or '').strip() or None,
        body_weight=data.get('body_weight') or None,
        equipment_weight=data.get('equipment_weight') or None,
        with_equipment=bool(data.get('with_equipment', True)),
        is_jumpmaster=bool(data.get('is_jumpmaster')),
        personnel_id=data.get('personnel_id') or None,
        notes=(data.get('notes') or '').strip() or None,
    )
    return jsonify(dict(jumper))


@api_bp.route('/flight/<int:fid>/jumper/<stick>/<int:pos>', methods=['GET'])
def get_jumper(fid: int, stick: str, pos: int):
    if stick not in STICKS or pos < 1:
        return jsonify(None)
    j = JumperRepository(get_db()).get(fid, stick, pos)
    return jsonify(dict(j) if j else None)


@api_bp.route('/flight/<int:fid>/jumper/<stick>/<int:pos>', methods=['DELETE'])
def delete_jumper(fid: int, stick: str, pos: int):
    if stick not in STICKS or pos < 1:
        return jsonify(error='Ongeldig'), 400
    JumperRepository(get_db()).delete(fid, stick, pos)
    return jsonify(success=True)


@api_bp.route('/flight/<int:fid>/stats')
def flight_stats(fid: int):
    return jsonify(FlightRepository(get_db()).stats(fid))
