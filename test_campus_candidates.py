import json
import hashlib
from pathlib import Path
import tempfile
import unittest

from campus_candidates import (OUTPUT, STUDENT_ROOMS, build_catalog, classify_building, load_named_sources,
                               load_student_room_sources, write_outputs)
from import_campus_snapshot import DEFAULT_INPUT


class CampusCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = build_catalog(DEFAULT_INPUT.read_bytes(), load_named_sources())
        cls.rows = {r['id']: r for r in cls.catalog['records']}

    def test_every_original_building_and_named_space_has_an_audit_record(self):
        original = json.loads(DEFAULT_INPUT.read_bytes())
        building_ids = {'snapshot:' + b['id'] for b in original['buildings']}
        self.assertEqual(building_ids, {r['id'] for r in self.rows.values() if r['scope'] == 'building'})
        self.assertEqual(len(self.rows), 354)
        self.assertEqual(sum(r['scope'] == 'named_space' for r in self.rows.values()), 70)
        for row in self.rows.values():
            self.assertIsInstance(row['candidate'], bool)
            self.assertTrue(row['candidate_reason'])
            self.assertTrue(row['candidate_source']['evidence'])
            self.assertTrue(row['source_url'].startswith('https://'))
            self.assertNotIn('hours', row)
            self.assertNotIn('accessible', row)

    def test_requested_facility_types_are_real_and_covered(self):
        expected = {'snapshot:osm-way-329398175': 'library',
                    'snapshot:osm-way-148286730': 'library',
                    'snapshot:osm-way-167607356': 'student_space',
                    'snapshot:osm-way-231168242': 'student_space',
                    'snapshot:osm-way-439693757': 'cultural',
                    'snapshot:osm-way-252233408': 'cultural',
                    'snapshot:osm-way-439687811': 'sports',
                    'snapshot:osm-way-193893586': 'outdoor',
                    'snapshot:snu-75-1': 'restaurant'}
        for key, category in expected.items():
            with self.subTest(key=key):
                self.assertTrue(self.rows[key]['candidate'])
                self.assertEqual(self.rows[key]['category'], category)

    def test_mixed_teaching_buildings_included_and_research_storage_excluded(self):
        for key in ['snapshot:snu-25-1', 'snapshot:snu-220', 'snapshot:osm-way-439704946']:
            self.assertEqual(self.rows[key]['category'], 'study_building')
            self.assertTrue(self.rows[key]['candidate'])
        for name in ['위험물저장고', '관악서울대학교치과병원', '생물공학연구소', '외국인학생기숙사', '건물명 확인 필요']:
            self.assertFalse(classify_building(name)[0])

    def test_named_spaces_never_invent_coordinates_or_cafes(self):
        for row in self.rows.values():
            if row['scope'] == 'named_space':
                self.assertFalse(row['location_known'])
                self.assertNotIn('lat', row)
                self.assertNotIn('lng', row)
        internet = self.rows['candidate:space-sinyang-info']
        self.assertEqual(internet['category'], 'study_space')
        self.assertEqual(internet['parent_place_id'], 'snapshot:snu-44-1')
        self.assertEqual(self.catalog['metadata']['missing_categories'],
                         ['음료 카페 명칭', '대부분 학과의 과방 위치', '동아리별 동아리방'])

    def test_department_room_and_unassigned_student_spaces_remain_distinct(self):
        room = self.rows['department-room:computer-science-301-314']
        self.assertEqual(room['category'], 'department_room')
        self.assertEqual((room['department'], room['building_number'], room['room']),
                         ('컴퓨터공학부', '301', '314'))
        self.assertEqual(room['location_status'], 'documented_historical')
        self.assertEqual(room['source_date'], '2018-03-23')
        self.assertEqual(room['parent_place_id'], 'snapshot:snu-301')
        self.assertGreaterEqual(len(room['evidence_sources']), 2)
        spaces = [r for r in self.rows.values() if r.get('location_status') == 'assignment_unverified']
        self.assertEqual(len(spaces), 24)
        self.assertTrue(all(r['category'] == 'student_space' and not r.get('department') for r in spaces))
        self.assertEqual({r['building_number'] for r in spaces}, {'16', '16-1'})
        self.assertFalse(self.catalog['metadata']['department_room_coverage']['all_departments_covered'])

    def test_modified_room_evidence_is_rejected_before_catalog_generation(self):
        manifest = json.loads(STUDENT_ROOMS.read_text())
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)/'student_rooms.json'
            target.write_text(json.dumps(manifest))
            first = Path(directory)/manifest['source_files'][0]['saved_path']
            first.parent.mkdir(parents=True)
            first.write_bytes(b'tampered source')
            with self.assertRaisesRegex(ValueError, '원본 해시 불일치'):
                load_student_room_sources(target)

    def test_room_coverage_tracks_actual_offering_units_without_claiming_full_roster(self):
        root = Path(__file__).parent
        roster = json.loads((root/'data/campus_sources/department_room_coverage.json').read_text())
        raw = (root/'courses_2026_2.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), roster['source_catalog_sha256'])
        units = {(c['college'], c['department']) for c in json.loads(raw)['courses']
                 if c['degree'] == '학사' and c['department']}
        self.assertEqual(units, {(r['college'], r['department']) for r in roster['records']})
        self.assertEqual(len(units), 99)
        self.assertTrue(all(not r['current_location_verified'] for r in roster['records']))

    def test_special_activity_types_keep_their_meaning(self):
        sculpture = self.rows['snapshot:snu-207']
        self.assertEqual(sculpture['category'], 'outdoor')
        self.assertNotIn('laptop', sculpture['purposes'])
        self.assertEqual(sculpture['activity_tags'], ['art_practice'])
        self.assertEqual(self.rows['candidate:space-gece-naverstudio']['category'], 'cultural')
        self.assertEqual(self.rows['candidate:space-sinyang-print201']['activity_tags'], ['printing'])

    def test_saved_catalog_reproduces_from_bundled_pinned_sources(self):
        self.assertEqual(self.catalog, json.loads(OUTPUT.read_text()))
        counts = self.catalog['metadata']['counts']
        self.assertEqual(counts['reviewed'], counts['included'] + counts['excluded'])
        self.assertEqual(counts['included'], counts['located_candidates'] + counts['unlocated_candidates'])

    def test_csv_includes_excluded_rows_for_complete_audit(self):
        import csv
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)/'candidates.json'
            write_outputs(self.catalog, target)
            with target.with_suffix('.csv').open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 354)
            self.assertTrue(any(r['candidate'] == 'False' for r in rows))
            selected_path = target.with_name(target.stem + '_selected.csv')
            self.assertTrue(selected_path.read_bytes().startswith(b'\xef\xbb\xbf'))
            with selected_path.open(encoding='utf-8-sig', newline='') as stream:
                selected = list(csv.DictReader(stream))
            self.assertEqual(len(selected), 156)
            self.assertTrue(all(r['candidate'] == 'True' for r in selected))
            self.assertEqual({r['id'] for r in selected},
                             {r['id'] for r in self.catalog['records'] if r['candidate']})


if __name__ == '__main__':
    unittest.main()
