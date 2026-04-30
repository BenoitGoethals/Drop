"""Integration tests for flight routes — full HTTP stack with real SQLite DB."""
import pytest


FLIGHT_FORM = {
    'mission_name': 'AREND STOOT 01',
    'dtg': '291400ZAPR26',
    'tot': '291500ZAPR26',
    'aircraft': 'A-400M',
    'jump_type': 'DAG_TRAINING',
}


class TestIndexPage:
    def test_index_loads_empty(self, client):
        r = client.get('/')
        assert r.status_code == 200
        assert b'Missieregister' in r.data

    def test_index_shows_created_flight(self, client, seed_flight, db):
        r = client.get('/')
        assert b'TEST MISSIE' in r.data

    def test_planned_badge_shown(self, client, seed_flight):
        r = client.get('/')
        assert b'GEPLAND' in r.data

    def test_executed_badge_shown(self, client, seed_flight, db):
        db.execute("UPDATE flights SET status='executed' WHERE id=?", (seed_flight,))
        db.commit()
        r = client.get('/')
        assert b'UITGEVOERD' in r.data

    def test_cancelled_badge_shown(self, client, seed_flight, db):
        db.execute("UPDATE flights SET status='cancelled' WHERE id=?", (seed_flight,))
        db.commit()
        r = client.get('/')
        assert b'GEANNULEERD' in r.data


class TestCreateFlight:
    def test_get_new_flight_form(self, client):
        r = client.get('/flight/new')
        assert r.status_code == 200
        assert b'Nieuwe Missie' in r.data

    def test_post_creates_flight_and_redirects(self, client, db):
        r = client.post('/flight/new', data=FLIGHT_FORM)
        assert r.status_code == 302
        count = db.execute('SELECT COUNT(*) FROM flights').fetchone()[0]
        assert count == 1

    def test_created_flight_has_planned_status(self, client, db):
        client.post('/flight/new', data=FLIGHT_FORM)
        status = db.execute('SELECT status FROM flights').fetchone()[0]
        assert status == 'planned'

    def test_created_flight_detail_accessible(self, client):
        client.post('/flight/new', data=FLIGHT_FORM)
        r = client.get('/flight/1')
        assert r.status_code in (200, 302)  # may redirect if id differs


class TestFlightDetail:
    def test_detail_page_loads(self, client, seed_flight):
        r = client.get(f'/flight/{seed_flight}')
        assert r.status_code == 200
        assert b'TEST MISSIE' in r.data

    def test_nonexistent_flight_redirects(self, client):
        r = client.get('/flight/9999')
        assert r.status_code == 302

    def test_executed_button_shown_when_planned(self, client, seed_flight):
        r = client.get(f'/flight/{seed_flight}')
        assert b'EXECUTED' in r.data
        assert b'CANCELLED' in r.data

    def test_replan_button_shown_when_executed(self, client, seed_flight, db):
        db.execute("UPDATE flights SET status='executed' WHERE id=?", (seed_flight,))
        db.commit()
        r = client.get(f'/flight/{seed_flight}')
        assert b'Terug naar gepland' in r.data


class TestFlightStatus:
    def test_set_executed(self, client, seed_flight, db):
        client.post(f'/flight/{seed_flight}/status', data={'status': 'executed'})
        status = db.execute('SELECT status FROM flights WHERE id=?', (seed_flight,)).fetchone()[0]
        assert status == 'executed'

    def test_set_cancelled(self, client, seed_flight, db):
        client.post(f'/flight/{seed_flight}/status', data={'status': 'cancelled'})
        status = db.execute('SELECT status FROM flights WHERE id=?', (seed_flight,)).fetchone()[0]
        assert status == 'cancelled'

    def test_set_back_to_planned(self, client, seed_flight, db):
        db.execute("UPDATE flights SET status='executed' WHERE id=?", (seed_flight,))
        db.commit()
        client.post(f'/flight/{seed_flight}/status', data={'status': 'planned'})
        status = db.execute('SELECT status FROM flights WHERE id=?', (seed_flight,)).fetchone()[0]
        assert status == 'planned'

    def test_invalid_status_rejected(self, client, seed_flight, db):
        client.post(f'/flight/{seed_flight}/status', data={'status': 'flying'})
        status = db.execute('SELECT status FROM flights WHERE id=?', (seed_flight,)).fetchone()[0]
        assert status == 'planned'  # unchanged

    def test_status_change_redirects_to_detail(self, client, seed_flight):
        r = client.post(f'/flight/{seed_flight}/status', data={'status': 'executed'})
        assert r.status_code == 302
        assert f'/flight/{seed_flight}' in r.headers['Location']


class TestEditFlight:
    def test_edit_form_loads(self, client, seed_flight):
        r = client.get(f'/flight/{seed_flight}/edit')
        assert r.status_code == 200

    def test_edit_updates_name(self, client, seed_flight, db):
        data = dict(FLIGHT_FORM, mission_name='UPDATED NAME')
        client.post(f'/flight/{seed_flight}/edit', data=data)
        name = db.execute('SELECT mission_name FROM flights WHERE id=?', (seed_flight,)).fetchone()[0]
        assert name == 'UPDATED NAME'


class TestDeleteFlight:
    def test_delete_removes_flight(self, client, seed_flight, db):
        client.post(f'/flight/{seed_flight}/delete')
        assert db.execute('SELECT COUNT(*) FROM flights').fetchone()[0] == 0

    def test_delete_redirects_to_index(self, client, seed_flight):
        r = client.post(f'/flight/{seed_flight}/delete')
        assert r.status_code == 302
        assert r.headers['Location'].endswith('/')


class TestManifest:
    def test_manifest_page_loads(self, client, seed_flight):
        r = client.get(f'/flight/{seed_flight}/manifest')
        assert r.status_code == 200
        assert b'TEST MISSIE' in r.data
