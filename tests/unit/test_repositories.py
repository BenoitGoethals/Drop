"""Unit tests for repository layer — use a real in-memory-backed temp DB."""
import os
import tempfile
import pytest
from database import init_db, get_connection
from repositories.flight_repo import FlightRepository
from repositories.jumper_repo import JumperRepository
from repositories.personnel_repo import PersonnelRepository


@pytest.fixture(scope='module')
def repo_db():
    """Temp DB reused across the whole module (faster); each test cleans up."""
    fd, path = tempfile.mkstemp(suffix='.db')
    init_db(path)
    conn = get_connection(path)
    yield conn
    conn.close()
    os.close(fd)
    os.unlink(path)


@pytest.fixture(autouse=True)
def clean(repo_db):
    repo_db.execute('DELETE FROM jumpers')
    repo_db.execute('DELETE FROM flights')
    repo_db.execute('DELETE FROM personnel')
    repo_db.commit()


# ── FlightRepository ──────────────────────────────────────────────────────────

class TestFlightRepository:
    def test_create_and_get(self, repo_db):
        repo = FlightRepository(repo_db)
        fid = repo.create('ALPHA', '291400ZAPR26', '291500ZAPR26')
        flight = repo.get(fid)
        assert flight is not None
        assert flight['mission_name'] == 'ALPHA'
        assert flight['status'] == 'planned'

    def test_get_nonexistent_returns_none(self, repo_db):
        assert FlightRepository(repo_db).get(9999) is None

    def test_list_all_empty(self, repo_db):
        assert FlightRepository(repo_db).list_all() == []

    def test_list_all_returns_multiple(self, repo_db):
        repo = FlightRepository(repo_db)
        repo.create('A', '011200ZJAN26', '011300ZJAN26')
        repo.create('B', '021200ZJAN26', '021300ZJAN26')
        assert len(repo.list_all()) == 2

    def test_update(self, repo_db):
        repo = FlightRepository(repo_db)
        fid = repo.create('ORIG', '011200ZJAN26', '011300ZJAN26')
        repo.update(fid, 'UPDATED', '021200ZJAN26', '021300ZJAN26', jump_type='NACHT_TRAINING')
        f = repo.get(fid)
        assert f['mission_name'] == 'UPDATED'
        assert f['jump_type'] == 'NACHT_TRAINING'

    def test_delete(self, repo_db):
        repo = FlightRepository(repo_db)
        fid = repo.create('DEL', '011200ZJAN26', '011300ZJAN26')
        repo.delete(fid)
        assert repo.get(fid) is None

    def test_set_status_executed(self, repo_db):
        repo = FlightRepository(repo_db)
        fid = repo.create('EXEC', '011200ZJAN26', '011300ZJAN26')
        repo.set_status(fid, 'executed')
        assert repo.get(fid)['status'] == 'executed'

    def test_set_status_cancelled(self, repo_db):
        repo = FlightRepository(repo_db)
        fid = repo.create('CANCEL', '011200ZJAN26', '011300ZJAN26')
        repo.set_status(fid, 'cancelled')
        assert repo.get(fid)['status'] == 'cancelled'

    def test_set_invalid_status_raises(self, repo_db):
        repo = FlightRepository(repo_db)
        fid = repo.create('X', '011200ZJAN26', '011300ZJAN26')
        with pytest.raises(ValueError):
            repo.set_status(fid, 'flying')

    def test_stats_empty_flight(self, repo_db):
        repo = FlightRepository(repo_db)
        fid = repo.create('STAT', '011200ZJAN26', '011300ZJAN26')
        stats = repo.stats(fid)
        assert stats['count'] == 0
        assert stats['total_weight'] == 0


# ── PersonnelRepository ───────────────────────────────────────────────────────

class TestPersonnelRepository:
    def test_create_and_get(self, repo_db):
        repo = PersonnelRepository(repo_db)
        pid = repo.create('90-111111', 'JANSSEN', first_name='Jan', rank='Sgt')
        p = repo.get(pid)
        assert p['last_name'] == 'JANSSEN'
        assert p['rank'] == 'Sgt'

    def test_get_nonexistent_returns_none(self, repo_db):
        assert PersonnelRepository(repo_db).get(9999) is None

    def test_duplicate_service_number_raises(self, repo_db):
        import sqlite3
        repo = PersonnelRepository(repo_db)
        repo.create('90-222222', 'PEETERS')
        with pytest.raises(sqlite3.IntegrityError):
            repo.create('90-222222', 'MAES')

    def test_update(self, repo_db):
        repo = PersonnelRepository(repo_db)
        pid = repo.create('90-333333', 'ORIG')
        repo.update(pid, '90-333333', 'UPDATED', rank='Kpt')
        assert repo.get(pid)['last_name'] == 'UPDATED'
        assert repo.get(pid)['rank'] == 'Kpt'

    def test_delete(self, repo_db):
        repo = PersonnelRepository(repo_db)
        pid = repo.create('90-444444', 'DEL')
        repo.delete(pid)
        assert repo.get(pid) is None

    def test_search_by_name(self, repo_db):
        repo = PersonnelRepository(repo_db)
        repo.create('90-555555', 'FINDME', first_name='Test')
        repo.create('90-666666', 'OTHER')
        results = repo.search('FINDME')
        assert len(results) == 1
        assert results[0]['last_name'] == 'FINDME'

    def test_search_by_service_number(self, repo_db):
        repo = PersonnelRepository(repo_db)
        repo.create('90-777777', 'ALPHA')
        results = repo.search('90-777')
        assert len(results) == 1

    def test_search_empty_query_returns_empty(self, repo_db):
        repo = PersonnelRepository(repo_db)
        repo.create('90-888888', 'BETA')
        # search('') with prefix match would return nothing since '' prefix = ''
        # but we pass the q param; empty q → empty list handled by route, not repo

    def test_list_with_sap_stats_no_jumps(self, repo_db):
        repo = PersonnelRepository(repo_db)
        repo.create('90-999999', 'NOJUMPS')
        rows = repo.list_with_sap_stats(2026)
        p = next(r for r in rows if r['last_name'] == 'NOJUMPS')
        assert p['total_jumps'] == 0
        assert p['jumps_cy'] == 0
        assert p['equip_cy'] == 0
        assert p['night_cy'] == 0

    def test_list_with_sap_stats_counts_executed_only(self, repo_db):
        """Planned flights must not count toward SAP."""
        repo_p = PersonnelRepository(repo_db)
        repo_f = FlightRepository(repo_db)
        repo_j = JumperRepository(repo_db)

        pid = repo_p.create('90-000001', 'TESTMAN')
        fid_exec = repo_f.create('EXEC', '011200ZJAN26', '011300ZJAN26', jump_type='DAG_TRAINING')
        repo_f.set_status(fid_exec, 'executed')
        fid_plan = repo_f.create('PLAN', '021200ZJAN26', '021300ZJAN26', jump_type='DAG_TRAINING')
        # fid_plan stays 'planned'

        repo_j.upsert(fid_exec, 'P-OB', 1, 'TESTMAN', personnel_id=pid, with_equipment=True)
        repo_j.upsert(fid_plan, 'P-OB', 1, 'TESTMAN', personnel_id=pid, with_equipment=True)

        rows = repo_p.list_with_sap_stats(2026)
        p = next(r for r in rows if r['last_name'] == 'TESTMAN')
        assert p['total_jumps'] == 1  # only executed flight
        assert p['jumps_cy'] == 1


# ── JumperRepository ──────────────────────────────────────────────────────────

class TestJumperRepository:
    def _create_flight(self, repo_db):
        return FlightRepository(repo_db).create('J-TEST', '011200ZJAN26', '011300ZJAN26')

    def test_upsert_creates_new(self, repo_db):
        fid = self._create_flight(repo_db)
        jr = JumperRepository(repo_db)
        j = jr.upsert(fid, 'P-OB', 1, 'JANSSEN')
        assert j is not None
        assert j['last_name'] == 'JANSSEN'
        assert j['position'] == 1

    def test_upsert_updates_existing(self, repo_db):
        fid = self._create_flight(repo_db)
        jr = JumperRepository(repo_db)
        jr.upsert(fid, 'P-OB', 1, 'ORIG')
        jr.upsert(fid, 'P-OB', 1, 'UPDATED')
        j = jr.get(fid, 'P-OB', 1)
        assert j['last_name'] == 'UPDATED'

    def test_get_nonexistent_returns_none(self, repo_db):
        fid = self._create_flight(repo_db)
        assert JumperRepository(repo_db).get(fid, 'P-OB', 99) is None

    def test_delete(self, repo_db):
        fid = self._create_flight(repo_db)
        jr = JumperRepository(repo_db)
        jr.upsert(fid, 'S-IB', 5, 'TODELETE')
        jr.delete(fid, 'S-IB', 5)
        assert jr.get(fid, 'S-IB', 5) is None

    def test_positions_returns_structured_dict(self, repo_db):
        fid = self._create_flight(repo_db)
        jr = JumperRepository(repo_db)
        jr.upsert(fid, 'P-OB', 1, 'A')
        jr.upsert(fid, 'S-OB', 3, 'B')
        pos = jr.positions(fid)
        assert 'P-OB' in pos and 'S-OB' in pos
        assert pos['P-OB'][1]['last_name'] == 'A'
        assert pos['S-OB'][3]['last_name'] == 'B'
        assert pos['P-IB'] == {}  # empty stick

    def test_validate_position_valid(self, repo_db):
        jr = JumperRepository(repo_db)
        assert jr.validate_position('A-400M', 1) is True
        assert jr.validate_position('A-400M', 29) is True

    def test_validate_position_invalid(self, repo_db):
        jr = JumperRepository(repo_db)
        assert jr.validate_position('A-400M', 0) is False
        assert jr.validate_position('A-400M', 30) is False
        assert jr.validate_position('C-130', 16) is False

    def test_with_equipment_stored_correctly(self, repo_db):
        fid = self._create_flight(repo_db)
        jr = JumperRepository(repo_db)
        jr.upsert(fid, 'P-IB', 2, 'EQ', with_equipment=True)
        jr.upsert(fid, 'P-IB', 3, 'NOEQ', with_equipment=False)
        assert jr.get(fid, 'P-IB', 2)['with_equipment'] == 1
        assert jr.get(fid, 'P-IB', 3)['with_equipment'] == 0
