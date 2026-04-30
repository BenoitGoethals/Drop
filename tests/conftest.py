"""Shared pytest fixtures for all test suites."""
import os
import tempfile
import pytest
from app import create_app
from database import init_db, get_connection


@pytest.fixture(scope='session')
def app():
    """One Flask app with a dedicated temp-file DB for the entire test session."""
    db_fd, db_path = tempfile.mkstemp(suffix='.db')
    flask_app = create_app({'TESTING': True, 'DB_PATH': db_path})
    yield flask_app
    os.close(db_fd)
    os.unlink(db_path)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture(autouse=True)
def clean_db(app):
    """Truncate all data tables before every test to prevent state bleed."""
    conn = get_connection(app.config['DB_PATH'])
    conn.execute('DELETE FROM jumpers')
    conn.execute('DELETE FROM flights')
    conn.execute('DELETE FROM personnel')
    conn.commit()
    conn.close()
    yield


@pytest.fixture
def db(app):
    """Raw connection for direct DB assertions inside tests."""
    conn = get_connection(app.config['DB_PATH'])
    yield conn
    conn.close()


# ── Seed helpers ──────────────────────────────────────────────────────────────

@pytest.fixture
def seed_flight(db):
    """Insert one planned flight and return its id."""
    cur = db.execute("""
        INSERT INTO flights (mission_name, dtg, tot, aircraft, jump_type, status)
        VALUES ('TEST MISSIE', '291400ZAPR26', '291500ZAPR26', 'A-400M', 'DAG_TRAINING', 'planned')
    """)
    db.commit()
    return cur.lastrowid


@pytest.fixture
def seed_personnel(db):
    """Insert one personnel record and return its id."""
    cur = db.execute("""
        INSERT INTO personnel (service_number, last_name, first_name, rank, unit)
        VALUES ('90-123456', 'JANSSEN', 'Jan', 'Sgt', '1 Para Bn')
    """)
    db.commit()
    return cur.lastrowid


@pytest.fixture
def seed_night_flight(db):
    """Insert a night executed flight."""
    cur = db.execute("""
        INSERT INTO flights (mission_name, dtg, tot, aircraft, jump_type, status)
        VALUES ('NACHT MISSIE', '291400ZAPR26', '291500ZAPR26', 'C-130', 'NACHT_TRAINING', 'executed')
    """)
    db.commit()
    return cur.lastrowid
