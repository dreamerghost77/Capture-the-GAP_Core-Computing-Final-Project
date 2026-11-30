"""HTTP integration against an isolated, synthetic campus database."""
import json
import csv
import io
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

from app import Handler, open_campus_store
from campus import CampusStore


class CampusApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.campus_store = CampusStore(Path(self.tmp.name) / 'campus.sqlite3')
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tmp.cleanup()

    def request(self, path, data=None, origin=None):
        conn = HTTPConnection(*self.server.server_address, timeout=5)
        headers = {'Content-Type': 'application/json'}
        if origin:
            headers['Origin'] = origin
        conn.request('GET' if data is None else 'POST', path,
                     None if data is None else json.dumps(data), headers)
        response = conn.getresponse()
        status, body = response.status, response.read()
        conn.close()
        return status, json.loads(body)

    def place(self, ident, category='classroom'):
        return {'id': ident, 'name': '합성 검증 ' + ident, 'category': category,
                'lat': 37.46, 'lng': 126.95,
                'source_url': 'https://www.openstreetmap.org/node/1',
                'checked_on': '2026-11-01', 'accessible': True,
                'hours': {'0': [['09:00', '18:00']]},
                'quiet': .8, 'uncrowded': .8, 'preference': .8,
                'facility': {'study': .9, 'laptop': .7, 'rest': .6},
                'source_note': '자동 검증용 합성 자료. 실제 장소가 아님.'}

    def test_persist_route_recommendation_and_backup(self):
        for ident, category in [('a', 'classroom'), ('b', 'library'), ('c', 'classroom')]:
            self.assertEqual(self.request('/api/campus/places', self.place(ident, category))[0], 200)
        for a, b, minutes in [('a', 'b', 7), ('b', 'c', 8)]:
            status, _ = self.request('/api/campus/edges', {
                'from': a, 'to': b, 'minutes': minutes, 'bidirectional': False,
                'walking_confirmed': True, 'kind': 'verified',
                'source_url': 'https://map.naver.com/p/directions/synthetic',
                'checked_on': '2026-11-01'})
            self.assertEqual(status, 200)
        for room, place in [('이전 호실', 'a'), ('다음 호실', 'c')]:
            self.assertEqual(self.request('/api/campus/bindings', {
                'room': room, 'place_id': place, 'indoor_minutes': 2})[0], 200)
        status, result = self.request('/api/campus/recommend', {
            'start': '이전 호실', 'end': '다음 호실', 'weekday': 0,
            'start_time': '12:00', 'end_time': '13:00', 'task': 'study',
            'buffer': 5, 'min_activity': 20, 'place_ids': ['b']})
        self.assertEqual(status, 200, result)
        self.assertEqual(len(result['ranked_plans']), 1)
        self.assertAlmostEqual(result['ranked_plans'][0]['activity_minutes'], 36)
        status, backup = self.request('/api/campus/export')
        self.assertEqual(status, 200)
        self.assertEqual(self.request('/api/campus/import', backup)[0], 200)
        self.assertEqual(len(self.request('/api/campus')[1]['places']), 3)

    def test_invalid_data_and_cross_origin_writes(self):
        self.assertEqual(self.request('/api/campus/places', self.place('a'), 'https://elsewhere.example')[0], 403)
        invalid = self.place('outside'); invalid['lat'] = 35.0
        self.assertEqual(self.request('/api/campus/places', invalid)[0], 400)
        self.assertEqual(self.request('/api/campus/import', {'unexpected': []})[0], 400)
        self.assertEqual(self.request('/api/campus/places', [1, 2])[0], 400)
        self.assertEqual(self.request('/api/campus')[1]['places'], [])

    def test_nonfinite_metadata_cannot_corrupt_saved_state(self):
        for value in (float('nan'), float('inf'), float('-inf')):
            status, _ = self.request('/api/campus/import', {
                'places': [self.place('a')], 'edges': [], 'metadata': {'value': value}})
            self.assertEqual(status, 400)
        status, state = self.request('/api/campus')
        self.assertEqual(status, 200)
        self.assertEqual(state['places'], [])

    def test_candidate_exports_include_unlocated_facilities(self):
        self.server.campus_store.apply_candidate_catalog({
            'metadata': {'version': 'synthetic-test'},
            'records': [{'id': 'space:test-room', 'name': '합성 스터디실',
                         'category': 'study_space', 'candidate': True,
                         'candidate_reason': '검증용 상세 학습 공간',
                         'candidate_source': {'url': 'https://example.com/source',
                                              'snapshot_url': 'https://example.com/source',
                                              'evidence': 'synthetic fixture', 'source_record_id': 'room'},
                         'location_known': False, 'scope': 'named_space', 'purposes': ['study', 'laptop'],
                         'source_url': 'https://example.com/source', 'checked_on': '2026-11-01'}]})
        status, catalog = self.request('/api/campus/candidates')
        self.assertEqual(status, 200)
        self.assertEqual(catalog['records'][0]['name'], '합성 스터디실')
        self.assertFalse(catalog['records'][0]['location_known'])
        conn = HTTPConnection(*self.server.server_address, timeout=5)
        conn.request('GET', '/api/campus/candidates.csv')
        response = conn.getresponse()
        self.assertEqual(response.status, 200)
        rows = list(csv.DictReader(io.StringIO(response.read().decode('utf-8-sig'))))
        conn.close()
        self.assertEqual([r['name'] for r in rows], ['합성 스터디실'])
        self.assertEqual(rows[0]['lat'], '')


class CampusSeedTests(unittest.TestCase):
    def test_empty_database_seeds_offline_and_keeps_user_changes_on_restart(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory, patch('urllib.request.urlopen', side_effect=AssertionError('Network not permitted')):
            path = Path(directory) / 'offline.sqlite3'
            store = open_campus_store(path)
            state = store.overview()
            self.assertEqual(len(state['places']), 284)
            self.assertEqual(len(state['metadata']['source']['reference_paths']), 997)
            place = next(p for p in state['places'] if p['name'] == '관정도서관')
            place['preference'] = .75
            store.save_place(place)
            reopened = open_campus_store(path).overview()
            self.assertEqual(next(p for p in reopened['places'] if p['id'] == place['id'])['preference'], .75)
            self.assertEqual(len(reopened['places']), 284)

    def test_empty_database_mode_does_not_seed(self):
        with tempfile.TemporaryDirectory() as directory:
            store = open_campus_store(Path(directory) / 'empty.sqlite3', seed=False)
            self.assertEqual(store.overview()['places'], [])


if __name__ == '__main__':
    unittest.main()
