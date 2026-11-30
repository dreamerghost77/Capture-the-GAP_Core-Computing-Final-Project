"""The user-facing automatic workflow against a fresh, offline campus database."""
import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest

from app import Handler, open_campus_store


class AutomaticCampusHttpTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.store = open_campus_store(Path(self.directory.name) / 'campus.sqlite3')
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.campus_store = self.store
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.directory.cleanup()

    def post(self, **overrides):
        body = {'mode': 'automatic', 'start': '26동 102호', 'end': '28동 101호',
                'weekday': 0, 'start_time': '12:00', 'end_time': '14:00',
                'task': 'study', 'buffer': 5, 'min_activity': 20, **overrides}
        client = HTTPConnection(*self.server.server_address, timeout=30)
        client.request('POST', '/api/campus/recommend', json.dumps(body),
                       {'Content-Type': 'application/json'})
        response = client.getresponse()
        status, result = response.status, json.loads(response.read())
        client.close()
        return status, result

    def test_fresh_offline_data_produces_plans_without_mutating_observations(self):
        before = self.store.export_snapshot()
        self.assertEqual(before['edges'], [])
        self.assertEqual(before['bindings'], [])
        status, result = self.post()
        self.assertEqual(status, 200, result)
        self.assertGreater(len(result['ranked_plans']), 0, result)
        self.assertFalse(result['missing_bindings'])
        for plan in result['ranked_plans']:
            self.assertGreaterEqual(plan['activity_minutes'], 20)
            self.assertLessEqual(plan['arrival_next'], 14 * 60 - 5 + 1e-6)
            self.assertGreaterEqual(plan['travel_minutes'], 0)
            self.assertTrue(plan['estimated'])
            self.assertTrue(plan['route_sources'])
        self.assertEqual(before, self.store.export_snapshot())

    def test_another_campus_is_not_silently_mapped_to_gwanak(self):
        status, result = self.post(start='연건 26동 102호',
                                   start_meeting={'room': '#26-102', 'campus': '연건'})
        self.assertEqual(status, 200, result)
        self.assertEqual(result['ranked_plans'], [])
        self.assertTrue(result['missing_bindings'])


if __name__ == '__main__':
    unittest.main()
