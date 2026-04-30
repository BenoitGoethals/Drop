"""Integration tests for the JSON API endpoints."""
import json
import pytest


class TestPersonnelSearchApi:
    def test_empty_query_returns_empty_list(self, client):
        r = client.get('/api/personnel/search?q=')
        assert r.status_code == 200
        assert r.get_json() == []

    def test_no_query_param_returns_empty_list(self, client):
        r = client.get('/api/personnel/search')
        assert r.get_json() == []

    def test_finds_by_last_name(self, client, seed_personnel):
        r = client.get('/api/personnel/search?q=JANSSEN')
        data = r.get_json()
        assert len(data) == 1
        assert data[0]['last_name'] == 'JANSSEN'

    def test_finds_by_service_number_prefix(self, client, seed_personnel):
        r = client.get('/api/personnel/search?q=90-123')
        data = r.get_json()
        assert len(data) == 1

    def test_no_match_returns_empty_list(self, client, seed_personnel):
        r = client.get('/api/personnel/search?q=XXXXXX')
        assert r.get_json() == []

    def test_get_personnel_by_id(self, client, seed_personnel):
        r = client.get(f'/api/personnel/{seed_personnel}')
        data = r.get_json()
        assert data['last_name'] == 'JANSSEN'

    def test_get_nonexistent_personnel_returns_null(self, client):
        r = client.get('/api/personnel/9999')
        assert r.get_json() is None


class TestJumperApi:
    def _post_jumper(self, client, fid, stick='P-OB', pos=1, **kwargs):
        payload = {
            'stick': stick,
            'position': pos,
            'last_name': 'TESTMAN',
            'with_equipment': True,
            **kwargs,
        }
        return client.post(
            f'/api/flight/{fid}/jumper',
            data=json.dumps(payload),
            content_type='application/json',
        )

    def test_set_jumper_creates_new(self, client, seed_flight):
        r = self._post_jumper(client, seed_flight)
        assert r.status_code == 200
        data = r.get_json()
        assert data['last_name'] == 'TESTMAN'
        assert data['position'] == 1

    def test_set_jumper_updates_existing(self, client, seed_flight):
        self._post_jumper(client, seed_flight, last_name='FIRST')
        r = self._post_jumper(client, seed_flight, last_name='SECOND')
        assert r.get_json()['last_name'] == 'SECOND'

    def test_set_jumper_links_personnel(self, client, seed_flight, seed_personnel):
        r = self._post_jumper(client, seed_flight, personnel_id=seed_personnel)
        assert r.get_json()['personnel_id'] == seed_personnel

    def test_get_jumper(self, client, seed_flight):
        self._post_jumper(client, seed_flight, stick='S-IB', pos=5)
        r = client.get(f'/api/flight/{seed_flight}/jumper/S-IB/5')
        assert r.status_code == 200
        assert r.get_json()['position'] == 5

    def test_get_nonexistent_jumper_returns_null(self, client, seed_flight):
        r = client.get(f'/api/flight/{seed_flight}/jumper/P-OB/99')
        assert r.get_json() is None

    def test_delete_jumper(self, client, seed_flight):
        self._post_jumper(client, seed_flight, stick='P-IB', pos=3)
        r = client.delete(f'/api/flight/{seed_flight}/jumper/P-IB/3')
        assert r.get_json()['success'] is True
        assert client.get(f'/api/flight/{seed_flight}/jumper/P-IB/3').get_json() is None

    def test_set_jumper_invalid_stick(self, client, seed_flight):
        payload = {'stick': 'INVALID', 'position': 1, 'last_name': 'X'}
        r = client.post(
            f'/api/flight/{seed_flight}/jumper',
            data=json.dumps(payload),
            content_type='application/json',
        )
        assert r.status_code == 400
        assert 'error' in r.get_json()

    def test_set_jumper_position_out_of_range(self, client, seed_flight):
        payload = {'stick': 'P-OB', 'position': 99, 'last_name': 'X'}
        r = client.post(
            f'/api/flight/{seed_flight}/jumper',
            data=json.dumps(payload),
            content_type='application/json',
        )
        assert r.status_code == 400

    def test_set_jumper_missing_name(self, client, seed_flight):
        payload = {'stick': 'P-OB', 'position': 1, 'last_name': ''}
        r = client.post(
            f'/api/flight/{seed_flight}/jumper',
            data=json.dumps(payload),
            content_type='application/json',
        )
        assert r.status_code == 400

    def test_set_jumper_no_body(self, client, seed_flight):
        r = client.post(f'/api/flight/{seed_flight}/jumper', content_type='application/json')
        assert r.status_code == 400

    def test_set_jumper_nonexistent_flight(self, client):
        payload = {'stick': 'P-OB', 'position': 1, 'last_name': 'X'}
        r = client.post(
            '/api/flight/9999/jumper',
            data=json.dumps(payload),
            content_type='application/json',
        )
        assert r.status_code == 404


class TestFlightStatsApi:
    def test_stats_empty_flight(self, client, seed_flight):
        r = client.get(f'/api/flight/{seed_flight}/stats')
        data = r.get_json()
        assert data['count'] == 0
        assert data['total_weight'] == 0

    def test_stats_with_jumpers(self, client, seed_flight, db):
        db.execute("""
            INSERT INTO jumpers
              (flight_id, stick, position, last_name, body_weight, equipment_weight, with_equipment)
            VALUES (?, 'P-OB', 1, 'A', 80.0, 35.0, 1),
                   (?, 'P-OB', 2, 'B', 75.0, 0.0,  0)
        """, (seed_flight, seed_flight))
        db.commit()
        r = client.get(f'/api/flight/{seed_flight}/stats')
        data = r.get_json()
        assert data['count'] == 2
        assert data['total_weight'] == pytest.approx(80 + 35 + 75)  # B has no equip
