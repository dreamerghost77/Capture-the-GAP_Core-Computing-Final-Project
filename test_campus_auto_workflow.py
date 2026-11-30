"""Real catalog → timetable gaps → automatic campus planning, without setup data."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from app import Handler, open_campus_store
from planner import clock


ROOT = Path(__file__).resolve().parent
FIXTURE = json.loads((ROOT / 'tests/campus_auto_fixture.json').read_text())


class AutomaticTimetableWorkflowTests(unittest.TestCase):
    def test_real_courses_produce_goal_specific_plans_for_each_gap_offline(self):
        with tempfile.TemporaryDirectory() as directory, patch(
                'urllib.request.urlopen', side_effect=AssertionError('Offline workflow')):
            store = open_campus_store(Path(directory) / 'campus.sqlite3')
            before = store.export_snapshot()
            self.assertFalse(before['edges'])
            self.assertFalse(before['bindings'])
            self.assertTrue(all(place['quiet'] is None and place['preference'] is None
                                for place in before['places']))
            server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            server.campus_store = store
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def post(path, body):
                client = HTTPConnection(*server.server_address, timeout=45)
                try:
                    client.request('POST', path, json.dumps(body),
                                   {'Content-Type': 'application/json'})
                    response = client.getresponse()
                    result = json.loads(response.read())
                    self.assertEqual(response.status, 200, result)
                    return result
                finally:
                    client.close()

            try:
                schedule = post('/api/timetable', {'course_ids': FIXTURE['course_ids']})
                self.assertFalse(schedule['conflicts'])
                self.assertFalse(schedule['pending'])
                self.assertEqual(len(schedule['gaps']), 4)
                for day in FIXTURE['expected_weekdays']:
                    gaps = [gap for gap in schedule['gaps'] if gap['weekday'] == day]
                    self.assertEqual(len(gaps), 2)
                    for gap, expected in zip(gaps, FIXTURE['expected_daily_gaps']):
                        self.assertTrue(gap['applicable'])
                        for key in ('start_time', 'end_time', 'minutes'):
                            self.assertEqual(gap[key], expected[key])
                        self.assertEqual(gap['previous']['node_label'], expected['from'])
                        self.assertEqual(gap['next']['node_label'], expected['to'])

                results = []
                for index, gap in enumerate(schedule['gaps']):
                    request = {
                        'mode': 'automatic', 'start': gap['previous']['node_label'],
                        'end': gap['next']['node_label'], 'weekday': gap['weekday'],
                        'start_time': gap['start_time'], 'end_time': gap['end_time'],
                        'start_meeting': gap['previous'], 'end_meeting': gap['next'],
                        'task': ['study', 'rest', 'laptop', 'study'][index],
                        'buffer': 7, 'min_activity': 25,
                    }
                    result = post('/api/campus/recommend', request)
                    self.assertFalse(result['missing_bindings'], result)
                    self.assertTrue(result['ranked_plans'], result)
                    self.assertEqual(result['request']['task'], request['task'])
                    for plan in result['ranked_plans']:
                        self.assertGreaterEqual(plan['activity_minutes'], 25)
                        self.assertLessEqual(plan['arrival_next'], clock(gap['end_time']) - 7 + 1e-6)
                        self.assertLessEqual(plan['travel_minutes'] + plan['activity_minutes'] + 7,
                                             gap['minutes'] + 1e-6)
                        self.assertTrue(plan['estimated'])
                        self.assertTrue(plan['route_sources'])
                        self.assertGreaterEqual(plan['travel_minutes'], 0)
                    results.append((request, result))

                # A goal change must affect eligibility or scoring, not just labels.
                study_request, study = results[0]
                rest = post('/api/campus/recommend', {**study_request, 'task': 'rest'})
                self.assertTrue(rest['ranked_plans'])
                signature = lambda result: [(plan['place_id'], round(plan['quality'], 6))
                                            for plan in result['ranked_plans']]
                self.assertNotEqual(signature(study), signature(rest))
                # Predictions must never become observed routes or measured ratings.
                self.assertEqual(store.export_snapshot(), before)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()


if __name__ == '__main__':
    unittest.main()
