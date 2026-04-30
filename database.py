"""Database connection management and schema migrations."""
import sqlite3
from flask import g, current_app


def get_connection(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> sqlite3.Connection:
    """Return the request-scoped DB connection (Flask g cache)."""
    if 'db' not in g:
        g.db = get_connection(current_app.config['DB_PATH'])
    return g.db


def close_db(exc=None) -> None:
    db = g.pop('db', None)
    if db is not None:
        db.close()


def _add_col(conn: sqlite3.Connection, table: str, col: str, definition: str) -> None:
    existing = [r[1] for r in conn.execute(f'PRAGMA table_info({table})').fetchall()]
    if col not in existing:
        conn.execute(f'ALTER TABLE {table} ADD COLUMN {col} {definition}')


def _migrate_position_constraint(conn: sqlite3.Connection) -> None:
    """Expand position CHECK if created with the old ≤15 limit."""
    try:
        conn.execute(
            "INSERT INTO jumpers (flight_id,stick,position,last_name) "
            "VALUES (-99,'P-OB',29,'__mig__')"
        )
        conn.execute("DELETE FROM jumpers WHERE flight_id=-99")
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("""
            CREATE TABLE jumpers_v2 (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                flight_id        INTEGER NOT NULL,
                stick            TEXT    NOT NULL CHECK(stick IN ('P-OB','P-IB','S-IB','S-OB')),
                position         INTEGER NOT NULL CHECK(position >= 1),
                personnel_id     INTEGER,
                last_name        TEXT NOT NULL,
                first_name       TEXT,
                rank             TEXT,
                service_number   TEXT,
                body_weight      REAL,
                equipment_weight REAL,
                with_equipment   INTEGER NOT NULL DEFAULT 1,
                is_jumpmaster    INTEGER NOT NULL DEFAULT 0,
                notes            TEXT,
                UNIQUE(flight_id, stick, position)
            )
        """)
        conn.execute("""
            INSERT INTO jumpers_v2
            SELECT id,flight_id,stick,position,NULL,last_name,first_name,rank,
                   service_number,body_weight,equipment_weight,
                   COALESCE(with_equipment,1),is_jumpmaster,notes
            FROM jumpers
        """)
        conn.execute("DROP TABLE jumpers")
        conn.execute("ALTER TABLE jumpers_v2 RENAME TO jumpers")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.commit()


def init_db(db_path: str) -> None:
    """Create schema and run all incremental migrations."""
    conn = get_connection(db_path)
    conn.executescript("""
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
    conn.commit()

    _add_col(conn, 'flights', 'jump_type', "TEXT NOT NULL DEFAULT 'DAG_TRAINING'")
    _add_col(conn, 'flights', 'status',    "TEXT NOT NULL DEFAULT 'planned'")
    _add_col(conn, 'jumpers', 'with_equipment', 'INTEGER NOT NULL DEFAULT 1')
    _add_col(conn, 'jumpers', 'personnel_id',
             'INTEGER REFERENCES personnel(id) ON DELETE SET NULL')

    # Migrate legacy is_executed boolean → status column
    cols = [r[1] for r in conn.execute('PRAGMA table_info(flights)').fetchall()]
    if 'is_executed' in cols:
        conn.execute(
            "UPDATE flights SET status='executed' "
            "WHERE is_executed=1 AND status='planned'"
        )

    _migrate_position_constraint(conn)
    conn.commit()
    conn.close()
