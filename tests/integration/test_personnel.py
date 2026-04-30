"""Integration tests for personnel routes and SAP qualification flow."""
import pytest

PERSON_FORM = {
    'service_number': '90-123456',
    'last_name': 'JANSSEN',
    'first_name': 'Jan',
    'rank': 'Sgt',
    'unit': '1 Para Bn',
    'body_weight': '80',
    'equip_weight': '35',
}


class TestPersonnelList:
    def test_empty_list_loads(self, client):
        r = client.get('/personnel/')
        assert r.status_code == 200
        assert b'Personeelsregister' in r.data

    def test_created_person_appears(self, client, seed_personnel):
        r = client.get('/personnel/')
        assert b'JANSSEN' in r.data

    def test_search_filters_results(self, client, seed_personnel):
        r = client.get('/personnel/?q=JANSSEN')
        assert b'JANSSEN' in r.data

    def test_search_no_match_shows_empty(self, client, seed_personnel):
        r = client.get('/personnel/?q=XXXXXX')
        assert b'Geen resultaten' in r.data


class TestCreatePersonnel:
    def test_get_form(self, client):
        r = client.get('/personnel/new')
        assert r.status_code == 200

    def test_post_creates_person(self, client, db):
        r = client.post('/personnel/new', data=PERSON_FORM)
        assert r.status_code == 302
        assert db.execute('SELECT COUNT(*) FROM personnel').fetchone()[0] == 1

    def test_duplicate_service_number_rejected(self, client, seed_personnel):
        r = client.post('/personnel/new', data=PERSON_FORM)
        assert r.status_code == 200  # stays on form
        assert b'Stamnummer bestaat al' in r.data


class TestPersonnelDetail:
    def test_detail_page_no_jumps(self, client, seed_personnel):
        r = client.get(f'/personnel/{seed_personnel}')
        assert r.status_code == 200
        assert b'JANSSEN' in r.data
        assert b'NIET GEKWALIFICEERD' in r.data

    def test_nonexistent_person_redirects(self, client):
        r = client.get('/personnel/9999')
        assert r.status_code == 302

    def test_executed_jumps_appear_in_history(self, client, db, seed_personnel):
        # Create an executed flight and assign the person to it
        fid = db.execute("""
            INSERT INTO flights (mission_name, dtg, tot, aircraft, jump_type, status)
            VALUES ('JUMP FLIGHT', '291400ZAPR26', '291500ZAPR26',
                    'A-400M', 'DAG_TRAINING', 'executed')
        """).lastrowid
        db.execute("""
            INSERT INTO jumpers (flight_id, stick, position, last_name, with_equipment, personnel_id)
            VALUES (?, 'P-OB', 1, 'JANSSEN', 1, ?)
        """, (fid, seed_personnel))
        db.commit()

        r = client.get(f'/personnel/{seed_personnel}')
        assert b'JUMP FLIGHT' in r.data

    def test_planned_jumps_not_in_history(self, client, db, seed_personnel):
        fid = db.execute("""
            INSERT INTO flights (mission_name, dtg, tot, aircraft, jump_type, status)
            VALUES ('PLANNED FLIGHT', '291400ZAPR26', '291500ZAPR26',
                    'A-400M', 'DAG_TRAINING', 'planned')
        """).lastrowid
        db.execute("""
            INSERT INTO jumpers (flight_id, stick, position, last_name, with_equipment, personnel_id)
            VALUES (?, 'P-OB', 1, 'JANSSEN', 1, ?)
        """, (fid, seed_personnel))
        db.commit()

        r = client.get(f'/personnel/{seed_personnel}')
        assert b'PLANNED FLIGHT' not in r.data


class TestSapQualification:
    def _add_executed_jump(self, db, personnel_id, dtg, jump_type, with_equipment):
        fid = db.execute("""
            INSERT INTO flights (mission_name, dtg, tot, aircraft, jump_type, status)
            VALUES ('F', ?, ?, 'A-400M', ?, 'executed')
        """, (dtg, dtg, jump_type)).lastrowid
        db.execute("""
            INSERT INTO jumpers (flight_id, stick, position, last_name, with_equipment, personnel_id)
            VALUES (?, 'P-OB', 1, 'TEST', ?, ?)
        """, (fid, int(with_equipment), personnel_id))
        db.commit()

    def test_not_qualified_with_zero_jumps(self, client, seed_personnel):
        r = client.get(f'/personnel/{seed_personnel}')
        assert b'NIET GEKWALIFICEERD' in r.data

    def test_qualified_with_minimum_criteria(self, client, db, seed_personnel):
        # 4 jumps: 2 with equipment, 1 night
        self._add_executed_jump(db, seed_personnel, '011200ZJAN26', 'NACHT_TRAINING', True)
        self._add_executed_jump(db, seed_personnel, '021200ZJAN26', 'DAG_TRAINING', True)
        self._add_executed_jump(db, seed_personnel, '031200ZJAN26', 'DAG_TRAINING', False)
        self._add_executed_jump(db, seed_personnel, '041200ZJAN26', 'DAG_TRAINING', False)

        r = client.get(f'/personnel/{seed_personnel}')
        assert b'GEKWALIFICEERD SAP' in r.data

    def test_not_qualified_missing_night(self, client, db, seed_personnel):
        self._add_executed_jump(db, seed_personnel, '011200ZJAN26', 'DAG_TRAINING', True)
        self._add_executed_jump(db, seed_personnel, '021200ZJAN26', 'DAG_TRAINING', True)
        self._add_executed_jump(db, seed_personnel, '031200ZJAN26', 'DAG_TRAINING', False)
        self._add_executed_jump(db, seed_personnel, '041200ZJAN26', 'DAG_TRAINING', False)

        r = client.get(f'/personnel/{seed_personnel}')
        assert b'NIET GEKWALIFICEERD' in r.data

    def test_not_qualified_only_three_jumps(self, client, db, seed_personnel):
        self._add_executed_jump(db, seed_personnel, '011200ZJAN26', 'NACHT_TRAINING', True)
        self._add_executed_jump(db, seed_personnel, '021200ZJAN26', 'DAG_TRAINING', True)
        self._add_executed_jump(db, seed_personnel, '031200ZJAN26', 'DAG_TRAINING', False)

        r = client.get(f'/personnel/{seed_personnel}')
        assert b'NIET GEKWALIFICEERD' in r.data


class TestSapOverview:
    def test_sap_overview_loads(self, client):
        r = client.get('/sap/')
        assert r.status_code == 200
        assert b'SAP Kwalificatie' in r.data

    def test_person_without_jumps_not_qualified(self, client, seed_personnel):
        r = client.get('/sap/')
        assert b'JANSSEN' in r.data
        # Should appear in "not qualified" section
        html = r.data.decode()
        not_qual_section = html[html.find('Niet Gekwalificeerd'):]
        assert 'JANSSEN' in not_qual_section

    def test_qualified_person_in_correct_section(self, client, db, seed_personnel):
        for i, (jtype, equip) in enumerate([
            ('NACHT_TRAINING', 1), ('DAG_TRAINING', 1),
            ('DAG_TRAINING', 0), ('DAG_TRAINING', 0)
        ]):
            fid = db.execute("""
                INSERT INTO flights (mission_name, dtg, tot, aircraft, jump_type, status)
                VALUES ('F', ?, ?, 'A-400M', ?, 'executed')
            """, (f'0{i+1}1200ZJAN26', f'0{i+1}1300ZJAN26', jtype)).lastrowid
            db.execute("""
                INSERT INTO jumpers (flight_id, stick, position, last_name, with_equipment, personnel_id)
                VALUES (?, 'P-OB', 1, 'JANSSEN', ?, ?)
            """, (fid, equip, seed_personnel))
        db.commit()

        r = client.get('/sap/')
        html = r.data.decode()
        qual_section = html[:html.find('Niet Gekwalificeerd')]
        assert 'JANSSEN' in qual_section


class TestEditDeletePersonnel:
    def test_edit_form_loads(self, client, seed_personnel):
        r = client.get(f'/personnel/{seed_personnel}/edit')
        assert r.status_code == 200

    def test_edit_updates_rank(self, client, seed_personnel, db):
        data = dict(PERSON_FORM, rank='Kpt')
        client.post(f'/personnel/{seed_personnel}/edit', data=data)
        rank = db.execute('SELECT rank FROM personnel WHERE id=?', (seed_personnel,)).fetchone()[0]
        assert rank == 'Kpt'

    def test_delete_removes_person(self, client, seed_personnel, db):
        client.post(f'/personnel/{seed_personnel}/delete')
        assert db.execute('SELECT COUNT(*) FROM personnel').fetchone()[0] == 0
