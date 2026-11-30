"""Synthetic local fixtures exercise persistence and routing, not surveyed campus data."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from campus import CampusStore


def place(pid, category='library', **changes):
    data = dict(id=pid, name=pid, category=category, lat=37.46, lng=126.95,
                source_url='https://example.org/synthetic-fixture', checked_on='2026-11-01',
                accessible=True, hours={'0': [['09:00', '18:00']]}, quiet=.8,
                uncrowded=.5, preference=.7, facility=dict(study=1, laptop=.9, rest=.4),
                source_note='합성 단위 검사 데이터; 실제 관악 장소 조사 아님')
    data.update(changes)
    return data


def edge(a, b, minutes=5, **changes):
    data = dict(**{'from': a, 'to': b}, minutes=minutes, bidirectional=False,
                walking_confirmed=True, source_url='https://example.org/synthetic-walk',
                checked_on='2026-11-01')
    data.update(changes)
    return data


class CampusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'campus.sqlite3'
        self.store = CampusStore(self.path)
        for pid, category in [('start', 'classroom'), ('end', 'classroom'), ('library', 'library')]:
            self.store.save_place(place(pid, category))
        self.store.save_edge(edge('start', 'library', 5))
        self.store.save_edge(edge('library', 'end', 10))
        self.store.save_binding(dict(room='26동 102호', place_id='start', indoor_minutes=2))
        self.store.save_binding(dict(room='25동 101호', place_id='end', indoor_minutes=2))
        self.request = dict(start='26동 102호', end='25동 101호', weekday=0,
                            start_time='12:00', end_time='13:00', task='study', buffer=5, min_activity=10)

    def tearDown(self):
        self.tmp.cleanup()

    def test_persistence_and_indoor_time_once(self):
        result = CampusStore(self.path).recommend_gap(self.request)
        p = result['ranked_plans'][0]
        self.assertEqual(p['activity_minutes'], 36)
        self.assertEqual(p['indoor_minutes'], 4)
        self.assertEqual(p['outdoor_walk_minutes'], 15)
        self.assertEqual(p['inbound_minutes'], 7)
        self.assertEqual(p['outbound_minutes'], 12)
        self.assertEqual(p['arrival_next'], 775)
        self.assertFalse(p['estimated'])
        self.assertEqual(result['direct_trip']['minutes'], 19)
        self.assertEqual(p['inbound_path'], ['start', 'library'])
        self.assertEqual(p['outbound_path'], ['library', 'end'])

    def test_directed_disconnected_and_missing_bindings(self):
        result = self.store.recommend_gap(dict(self.request, start='25동 101호', end='26동 102호'))
        self.assertEqual(result['ranked_plans'], [])
        self.assertIsNone(result['direct_trip'])
        result = self.store.recommend_gap(dict(self.request, start='연건 26동'))
        self.assertEqual(result['missing_bindings'], ['연건 26동'])
        self.assertEqual(result['ranked_plans'], [])

    def test_unknown_access_hours_scores_excluded(self):
        for changes, text in [({'accessible': None}, '권한 미확인'),
                              ({'accessible': False}, '권한 없음'),
                              ({'hours': None}, '운영 시간 미확인'),
                              ({'hours': {'1': []}}, '운영 시간 미확인'),
                              ({'quiet': None}, '평가 미입력')]:
            with self.subTest(changes=changes):
                self.store.save_place(place('library', **changes))
                result = self.store.recommend_gap(dict(self.request, respect_availability=True))
                self.assertFalse(result['ranked_plans'])
                self.assertIn(text, result['rejected'][0]['reason'])

    def test_closed_or_short_gap_rejects(self):
        self.store.save_place(place('library', hours={'0': []}))
        self.assertFalse(self.store.recommend_gap(dict(self.request, respect_availability=True))['ranked_plans'])
        self.store.save_place(place('library'))
        result = self.store.recommend_gap(dict(self.request, end_time='12:20'))
        self.assertFalse(result['ranked_plans'])
        self.assertFalse(result['direct_trip']['feasible'])

    def test_no_automatic_geometry_connections(self):
        self.store.save_place(place('nearby', lat=37.4600001))
        result = self.store.recommend_gap(self.request)
        self.assertNotIn('nearby', [p['place_id'] for p in result['ranked_plans']])
        self.assertTrue(any(r['place_id'] == 'nearby' for r in result['rejected']))

    def test_directional_update_preserves_reverse(self):
        self.store.save_edge(edge('start', 'library', 6, bidirectional=True))
        self.store.save_edge(edge('start', 'library', 9))
        rows = {(e['from'], e['to']): e['minutes'] for e in self.store.overview()['edges']}
        self.assertEqual(rows['start', 'library'], 9)
        self.assertEqual(rows['library', 'start'], 6)

    def test_osm_distance_model_and_geometry(self):
        bundle = dict(places=[], edges=[edge('end', 'library', kind='osm', distance_m=700,
                      geometry=[[37.46, 126.95], [37.4601, 126.9501]])], metadata={'license': 'ODbL'})
        self.store.import_bundle(bundle)
        self.store.save_edge(edge('library', 'start', 2))
        result = self.store.recommend_gap(dict(self.request, start='end', end='start', speed_m_per_min=100))
        plan = result['ranked_plans'][0]
        self.assertTrue(plan['estimated'])
        self.assertTrue(result['direct_trip']['estimated'])
        self.assertEqual(plan['inbound_minutes'], 7)
        self.assertTrue(plan['path_coordinates']['inbound'])

    def test_import_is_atomic_and_preserves_user_edits(self):
        old = self.store.overview()
        bundle = dict(places=[place('new')], edges=[edge('new', 'missing')])
        with self.assertRaises(ValueError):
            self.store.import_bundle(bundle)
        self.assertEqual(old, self.store.overview())
        self.store.import_bundle(dict(places=[place('library', name='Import overwrite')], edges=[edge('start', 'library', 100)]))
        self.assertEqual(self.store.recommend_gap(self.request)['ranked_plans'][0]['activity_minutes'], 36)
        self.assertEqual(next(p for p in self.store.overview()['places'] if p['id']=='library')['name'], 'library')

    def test_backup_roundtrip_and_validation_before_any_write(self):
        backup = self.store.export_snapshot()
        restored = CampusStore(Path(self.tmp.name) / 'restored.sqlite3')
        restored.restore_snapshot(json.loads(json.dumps(backup)))
        self.assertEqual(restored.export_snapshot(), backup)
        restored.restore_snapshot(backup)
        self.assertEqual(restored.export_snapshot(), backup)
        invalid = copy.deepcopy(backup)
        invalid['places'].append(place('new'))
        invalid['bindings'].append(dict(room='invalid', place_id='unknown', indoor_minutes=0))
        with self.assertRaises(ValueError):
            restored.restore_snapshot(invalid)
        self.assertEqual(restored.export_snapshot(), backup)

    def test_bounds_nonfinite_and_source_validation(self):
        for changes in [{'lat': float('nan')}, {'lat': 37.6}, {'lng': 127.2},
                        {'source_url': 'http://example.org'}, {'source_url': 'https://user:pass@example.org'},
                        {'quiet': True}, {'hours': {'0': [['12:00', '11:00']]}},
                        {'hours': {'0': [['10:00', '12:00'], ['11:00', '13:00']]}},
                        {'checked_on': '2099-01-01'}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.store.save_place(place('invalid', **changes))
        with self.assertRaises(ValueError):
            self.store.save_edge(edge('start', 'end', walking_confirmed=False))
        with self.assertRaises(ValueError):
            self.store.save_edge(edge('start', 'end', float('inf')))

    def test_nonfinite_metadata_rolls_back_direct_import(self):
        original = self.store.export_snapshot()
        for bad in (float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                self.store.import_bundle({'places': [place('new')], 'edges': [], 'metadata': {'x': bad}})
            self.assertEqual(self.store.export_snapshot(), original)

    def test_default_ignores_unknown_closed_and_denied_availability_without_mutating_records(self):
        for changes in ({'accessible': None, 'hours': None},
                        {'accessible': False, 'hours': {'0': []}},
                        {'accessible': True, 'hours': {'0': [['12:45', '12:46']]}}):
            with self.subTest(changes=changes):
                self.store.save_place(place('library', **changes))
                before = self.store.export_snapshot()
                result = self.store.recommend_gap(self.request)
                self.assertEqual(result['ranked_plans'][0]['activity_minutes'], 36)
                self.assertTrue(any('운영시간·이용권한 미반영' in text for text in result['assumptions']))
                self.assertFalse(result['respect_availability'])
                self.assertEqual(self.store.export_snapshot(), before)

    def test_candidates_independent_of_scores_availability_and_locations(self):
        self.store.save_place(place('library', accessible=False, hours=None, quiet=None, source_note=''))
        state = self.store.overview()
        self.assertEqual(state['stats']['candidate_count'], 1)
        self.assertEqual(state['stats']['scored_candidates'], 0)
        self.assertEqual(state['candidates'][0]['id'], 'library')
        catalog = {'metadata': {'policy': 'test'}, 'records': [
            {'id': 'start', 'name': 'source name must not overwrite', 'category': 'study_building',
             'candidate': True, 'candidate_reason': '학업 시설', 'candidate_source': {'url': 'https://example.org/source'},
             'scope': 'building', 'purposes': ['study', 'laptop'], 'location_known': True, 'lat': 37.46, 'lng':126.95},
            {'id': 'named:unknown', 'name': '위치 미상 휴게실', 'category': 'student_space',
             'candidate': True, 'candidate_reason': '명시된 휴게실', 'scope': 'named_space', 'purposes': ['rest'],
             'location_known': False, 'parent_place_id': 'start'}]}
        original = next(p for p in state['places'] if p['id']=='start')
        self.store.apply_candidate_catalog(catalog)
        updated = next(p for p in self.store.overview()['places'] if p['id']=='start')
        self.assertEqual(updated['name'], original['name'])
        self.assertEqual(updated['facility'], original['facility'])
        self.assertEqual((updated['lat'],updated['lng']), (original['lat'],original['lng']))
        self.assertEqual(updated['category'], 'study_building')
        state = self.store.overview()
        self.assertEqual(state['stats']['candidate_count'], 3)
        self.assertEqual(state['stats']['candidate_located_count'], 2)
        self.assertEqual(state['stats']['scored_candidates'], 1)
        self.assertNotIn('named:unknown', [p['id'] for p in state['places']])
        self.assertIn('named:unknown', [p['id'] for p in self.store.candidate_catalog()['records']])
        result = self.store.recommend_gap(dict(self.request, place_ids=['named:unknown']))
        self.assertEqual(result['ranked_plans'], [])
        self.assertIn('위치 미연결', result['rejected'][0]['reason'])
        self.assertNotIn('lat', next(r for r in state['candidates'] if r['id']=='named:unknown'))

    def test_classification_refresh_atomic_and_save_preserves_evidence(self):
        row = {'id': 'library', 'name': 'library', 'category': 'library', 'candidate': True,
               'candidate_reason': '공식 도서관 명칭', 'candidate_source': {'url': 'https://example.org/source'},
               'scope': 'building', 'purposes': ['study'], 'location_known': True, 'lat':37.46, 'lng':126.95}
        self.store.apply_candidate_catalog({'records': [row]})
        self.store.save_place(place('library', name='사용자 이름'))
        saved = next(p for p in self.store.overview()['places'] if p['id']=='library')
        self.assertEqual(saved['candidate_reason'], row['candidate_reason'])
        before = self.store.export_snapshot()
        with self.assertRaises(ValueError):
            self.store.apply_candidate_catalog({'records': [row, dict(row, id='end', candidate='yes')]})
        self.assertEqual(self.store.export_snapshot(), before)
        copy_store = CampusStore(Path(self.tmp.name)/'classified-copy.sqlite3')
        copy_store.restore_snapshot(before)
        self.assertEqual(copy_store.candidate_catalog(), self.store.candidate_catalog())

    def test_department_room_provenance_survives_save_restart_and_csv(self):
        import csv
        import io
        from app import candidates_csv
        record = {'id': 'candidate:synthetic-department-room', 'name': '합성 과방',
                  'category': 'department_room', 'candidate': True, 'scope': 'named_space',
                  'location_known': False, 'candidate_reason': '합성 문서 검증',
                  'department': '합성학과', 'room': '314호',
                  'location_status': 'documented_historical', 'source_date': '2018-03-23',
                  'parent_place_id': 'start', 'source_url': 'https://example.org/historical-document',
                  'checked_on': '2026-11-01'}
        self.store.apply_candidate_catalog({'records': [record]})
        unresolved = next(r for r in self.store.candidate_catalog()['records'] if r['id'] == record['id'])
        self.assertNotIn('lat', unresolved)
        self.assertNotIn(record['id'], [p['id'] for p in self.store.overview()['places']])
        # Explicit synthetic coordinates simulate later user entry; parent coordinates
        # are never copied automatically to a documented indoor room.
        saved = self.store.save_place(place(record['id'], 'department_room', lat=37.461,
                                           **{k: record[k] for k in ('department','room','location_status','source_date','parent_place_id')}))
        self.assertEqual(saved['lat'], 37.461)
        # An ordinary subsequent editor save that omits provenance retains it.
        self.store.save_place(place(record['id'], 'department_room', lat=37.461, name='수정한 이름'))
        reopened = CampusStore(self.path)
        reopened.apply_candidate_catalog({'records': [record]})
        loaded = next(p for p in reopened.overview()['places'] if p['id'] == record['id'])
        self.assertEqual(loaded['name'], '수정한 이름')
        for key in ('department','room','location_status','source_date','parent_place_id'):
            self.assertEqual(loaded[key], record[key])
        output = candidates_csv(reopened.candidate_catalog()).decode('utf-8-sig')
        row = next(r for r in csv.DictReader(io.StringIO(output)) if r['id'] == record['id'])
        for key in ('department','room','location_status','source_date','parent_place_id'):
            self.assertEqual(row[key], record[key])
        self.assertEqual(row['lat'], '37.461')
        for field, invalid in [('department', ['wrong']), ('room', ''), ('location_status', 'x'*101),
                               ('source_date', 2018), ('parent_place_id', 'not a valid id')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.store.save_place(place('invalid-provenance', 'department_room', **{field: invalid}))

    def test_purpose_and_selected_candidates(self):
        self.store.save_place(place('restroom', facility=dict(study=.1, laptop=.2, rest=1)))
        self.store.save_edge(edge('start', 'restroom', 5))
        self.store.save_edge(edge('restroom', 'end', 10))
        study = self.store.recommend_gap(dict(self.request, weights=dict(quiet=0,uncrowded=0,facility=1,preference=0)))
        rest = self.store.recommend_gap(dict(self.request, task='rest', weights=dict(quiet=0,uncrowded=0,facility=1,preference=0)))
        self.assertEqual(study['ranked_plans'][0]['place_id'], 'library')
        self.assertEqual(rest['ranked_plans'][0]['place_id'], 'restroom')
        self.assertEqual(self.store.recommend_gap(dict(self.request, place_ids=[]))['ranked_plans'], [])
        self.assertEqual(self.store.recommend_gap(dict(self.request, place_ids=['library']))['ranked_plans'][0]['place_id'], 'library')


if __name__ == '__main__':
    unittest.main()
