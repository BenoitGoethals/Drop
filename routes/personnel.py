import sqlite3
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash
from database import get_db
from repositories.personnel_repo import PersonnelRepository
from services.sap_service import SapService
from config import RANKS, SAP_TOTAL_MIN, SAP_EQUIP_MIN, SAP_NIGHT_MIN, JUMP_TYPE_LABEL, JUMP_TYPE_BADGE

personnel_bp = Blueprint('personnel', __name__, url_prefix='/personnel')

_sap = SapService()


@personnel_bp.route('/')
def personnel_list():
    q = request.args.get('q', '').strip()
    current_year = datetime.now().year
    persons = PersonnelRepository(get_db()).list_with_sap_stats(current_year, q)
    return render_template(
        'personnel.html',
        persons=persons, q=q, ranks=RANKS,
        current_year=current_year,
        SAP_TOTAL_MIN=SAP_TOTAL_MIN,
        SAP_EQUIP_MIN=SAP_EQUIP_MIN,
        SAP_NIGHT_MIN=SAP_NIGHT_MIN,
    )


@personnel_bp.route('/new', methods=['GET', 'POST'])
def personnel_new():
    if request.method == 'POST':
        repo = PersonnelRepository(get_db())
        try:
            repo.create(
                service_number=request.form['service_number'].strip(),
                last_name=request.form['last_name'].strip().upper(),
                first_name=(request.form.get('first_name') or '').strip() or None,
                rank=request.form.get('rank') or None,
                unit=(request.form.get('unit') or '').strip() or None,
                body_weight=request.form.get('body_weight') or None,
                equip_weight=request.form.get('equip_weight') or None,
                notes=(request.form.get('notes') or '').strip() or None,
            )
            flash('Personeelslid toegevoegd.', 'success')
            return redirect(url_for('personnel.personnel_list'))
        except sqlite3.IntegrityError:
            flash('Stamnummer bestaat al.', 'danger')
    return render_template('personnel_form.html', person=None, ranks=RANKS)


@personnel_bp.route('/<int:pid>')
def personnel_detail(pid: int):
    repo = PersonnelRepository(get_db())
    person = repo.get(pid)
    if not person:
        flash('Personeelslid niet gevonden.', 'danger')
        return redirect(url_for('personnel.personnel_list'))

    raw_jumps = repo.get_executed_jumps(pid)
    jumps = [dict(j, jump_type=j['flight_jump_type']) for j in raw_jumps]

    current_year = datetime.now().year
    by_year = _sap.group_by_year(jumps)
    years_sorted = sorted(by_year.keys(), reverse=True)
    year_stats = _sap.year_stats(jumps)
    current_sap = _sap.compute(by_year.get(current_year, []))

    return render_template(
        'personnel_detail.html',
        person=person,
        jumps=jumps,
        by_year=by_year,
        years_sorted=years_sorted,
        year_stats=year_stats,
        current_year=current_year,
        current_sap=current_sap,
        jump_type_label=JUMP_TYPE_LABEL,
        jump_type_badge=JUMP_TYPE_BADGE,
        SAP_TOTAL_MIN=SAP_TOTAL_MIN,
        SAP_EQUIP_MIN=SAP_EQUIP_MIN,
        SAP_NIGHT_MIN=SAP_NIGHT_MIN,
    )


@personnel_bp.route('/<int:pid>/edit', methods=['GET', 'POST'])
def personnel_edit(pid: int):
    repo = PersonnelRepository(get_db())
    person = repo.get(pid)
    if not person:
        flash('Personeelslid niet gevonden.', 'danger')
        return redirect(url_for('personnel.personnel_list'))
    if request.method == 'POST':
        try:
            repo.update(
                pid,
                service_number=request.form['service_number'].strip(),
                last_name=request.form['last_name'].strip().upper(),
                first_name=(request.form.get('first_name') or '').strip() or None,
                rank=request.form.get('rank') or None,
                unit=(request.form.get('unit') or '').strip() or None,
                body_weight=request.form.get('body_weight') or None,
                equip_weight=request.form.get('equip_weight') or None,
                notes=(request.form.get('notes') or '').strip() or None,
            )
            flash('Personeelslid bijgewerkt.', 'success')
            return redirect(url_for('personnel.personnel_list'))
        except sqlite3.IntegrityError:
            flash('Stamnummer bestaat al.', 'danger')
    return render_template('personnel_form.html', person=person, ranks=RANKS)


@personnel_bp.route('/<int:pid>/delete', methods=['POST'])
def personnel_delete(pid: int):
    PersonnelRepository(get_db()).delete(pid)
    flash('Personeelslid verwijderd.', 'warning')
    return redirect(url_for('personnel.personnel_list'))
