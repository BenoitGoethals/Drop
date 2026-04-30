import os

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    SECRET_KEY = 'airborne_drop_ops_secret_2024'
    DB_PATH = os.path.join(_BASE_DIR, 'drop.db')
    TESTING = False


class TestingConfig(Config):
    TESTING = True
    DB_PATH = ':memory:'  # overridden per-fixture via tmp file


AIRCRAFT_CONFIG: dict[str, dict] = {
    'A-400M': {'max_pos': 29, 'max_jumpers': 116, 'has_ramp': True},
    'C-130':  {'max_pos': 15, 'max_jumpers':  60, 'has_ramp': False},
    'C-17':   {'max_pos': 25, 'max_jumpers': 100, 'has_ramp': True},
    'C-160':  {'max_pos': 12, 'max_jumpers':  48, 'has_ramp': False},
}
AIRCRAFT_TYPES: list[str] = list(AIRCRAFT_CONFIG.keys())

STICKS: list[str] = ['P-OB', 'P-IB', 'S-IB', 'S-OB']

RANKS: list[str] = [
    'Sdt', 'Sdt 1Kl', 'Kpl',
    'Sgt', 'Sgt-Maj', '1Sgt-Maj', 'Adj', 'Adj-Maj',
    'OLt', 'Lt', 'Kpt', 'Kpt-Cdt', 'Maj', 'LtKol', 'Kol',
]

# (db_value, display_label, badge_css_class)
JUMP_TYPES: list[tuple[str, str, str]] = [
    ('DAG_TRAINING',   'Dag — Trainingsprong',               'bg-success'),
    ('NACHT_TRAINING', 'Nacht — Trainingsprong',             'bg-dark'),
    ('DAG_GEVECHT',    'Dag — Gevechtssprong',               'bg-warning text-dark'),
    ('NACHT_GEVECHT',  'Nacht — Gevechtssprong',             'bg-danger'),
    ('HALO',           'HALO — Hoog Hoogte / Laag Opening',  'bg-primary'),
    ('HAHO',           'HAHO — Hoog Hoogte / Hoog Opening',  'bg-info text-dark'),
]
JUMP_TYPE_LABEL: dict[str, str] = {code: label for code, label, _ in JUMP_TYPES}
JUMP_TYPE_BADGE: dict[str, str] = {code: badge for code, _, badge in JUMP_TYPES}

VALID_FLIGHT_STATUSES: frozenset[str] = frozenset({'planned', 'executed', 'cancelled'})

# SAP qualification thresholds (per calendar year)
SAP_TOTAL_MIN: int = 4
SAP_EQUIP_MIN: int = 2
SAP_NIGHT_MIN: int = 1
