from datetime import datetime
from flask import Blueprint, render_template
from database import get_db
from repositories.personnel_repo import PersonnelRepository
from services.sap_service import SapService
from config import SAP_TOTAL_MIN, SAP_EQUIP_MIN, SAP_NIGHT_MIN

sap_bp = Blueprint('sap', __name__, url_prefix='/sap')

_sap = SapService()


@sap_bp.route('/')
def sap_overview():
    current_year = datetime.now().year
    repo = PersonnelRepository(get_db())
    persons = repo.list_with_sap_stats(current_year)

    qualified, not_qualified = [], []
    for person in persons:
        p = dict(person)
        sap_result = _sap.compute([
            {'with_equipment': p['equip_cy'] > 0,  # already aggregated
             'jump_type': None}
        ] * 0)  # rebuild from raw counts stored in the row
        # Recompute directly from the aggregated columns
        sap_result = {
            'total':     p['jumps_cy'],
            'with_equip': p['equip_cy'],
            'night':     p['night_cy'],
            'qualified': (
                p['jumps_cy'] >= SAP_TOTAL_MIN
                and p['equip_cy'] >= SAP_EQUIP_MIN
                and p['night_cy'] >= SAP_NIGHT_MIN
            ),
        }
        entry = {'person': p, 'sap': sap_result}
        (qualified if sap_result['qualified'] else not_qualified).append(entry)

    return render_template(
        'sap.html',
        qualified=qualified,
        not_qualified=not_qualified,
        current_year=current_year,
        SAP_TOTAL_MIN=SAP_TOTAL_MIN,
        SAP_EQUIP_MIN=SAP_EQUIP_MIN,
        SAP_NIGHT_MIN=SAP_NIGHT_MIN,
    )
