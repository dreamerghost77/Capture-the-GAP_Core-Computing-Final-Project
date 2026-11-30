"""Reproduce real pinned source facts; do not treat upstream geometry as surveyed routing."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from campus import CampusStore
from import_campus_snapshot import DEFAULT_INPUT, SOURCE_COMMIT, SOURCE_SHA256, convert, polygon_point


class PublicSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = DEFAULT_INPUT.read_bytes()
        cls.bundle = convert(cls.raw, acquired_at='2026-11-29T09:31:00+00:00')

    def test_pinned_source_and_upstream_scope(self):
        self.assertEqual(hashlib.sha256(self.raw).hexdigest(), SOURCE_SHA256)
        metadata = self.bundle['metadata']
        self.assertEqual(metadata['source_commit'], SOURCE_COMMIT)
        self.assertEqual(metadata['counts'], {'places': 284, 'official_points': 137,
            'derived_outline_points': 147, 'reference_buildings': 259, 'reference_paths': 997, 'routing_edges': 0})
        self.assertEqual(metadata['upstream_manifest']['publication'], 'prototype')
        self.assertEqual(metadata['upstream_sources'][0]['retrievedAt'][:10], '2026-10-26')
        self.assertEqual(metadata['acquired_at'][:10], '2026-11-29')
        self.assertIn('ODbL', metadata['license'])

    def test_tampered_or_different_source_rejected(self):
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            convert(self.raw + b' ')

    def test_named_libraries_retain_osm_identity_without_invented_building_number(self):
        records = {p['id']: p for p in self.bundle['places']}
        for ident, name in [('148286730', '중앙도서관'), ('329398175', '관정도서관')]:
            p = records['snapshot:osm-way-' + ident]
            self.assertEqual(p['name'], name)
            self.assertEqual(p['category'], 'library')
            self.assertNotIn('building_number', p)
            self.assertEqual(p['geometry_source'], 'outline_vertex_mean_not_entrance')
            self.assertEqual(p['source_url'], 'https://www.openstreetmap.org/way/' + ident)
            self.assertIsNone(p['accessible'])
            self.assertIsNone(p['hours'])
            self.assertIsNone(p['facility']['study'])
            self.assertEqual(p['source_note'], '')
        raw_records = {b['id']: b for b in json.loads(self.raw)['buildings']}
        central = records['snapshot:osm-way-148286730']
        lat, lng = polygon_point(raw_records['osm-way-148286730']['footprint'])
        self.assertEqual((central['lat'], central['lng']), (lat, lng))

    def test_official_number_and_coordinate_preserved_exactly(self):
        place = next(p for p in self.bundle['places'] if p['id'] == 'snapshot:snu-38')
        self.assertEqual(place['building_number'], '38')
        self.assertEqual(place['name'], '글로벌공학교육센터')
        self.assertEqual((place['lng'], place['lat']), (126.95062, 37.4549))
        self.assertEqual(place['geometry_source'], 'upstream_official_point_not_entrance')

    def test_reference_paths_never_become_walk_edges(self):
        self.assertEqual(self.bundle['edges'], [])
        kinds = [p['kind'] for p in self.bundle['metadata']['reference_paths']]
        self.assertEqual(kinds.count('footway'), 681)
        self.assertEqual(kinds.count('road'), 276)
        self.assertEqual(kinds.count('green'), 40)
        with tempfile.TemporaryDirectory() as directory:
            store = CampusStore(Path(directory) / 'campus.sqlite3')
            store.import_bundle(self.bundle)
            self.assertEqual(store.overview()['stats']['places'], 284)
            self.assertEqual(store.overview()['edges'], [])
            result = store.recommend_gap({'start': 'snapshot:snu-38', 'end': 'snapshot:snu-49',
                'weekday': 0, 'start_time': '12:00', 'end_time': '13:00', 'task': 'study',
                'buffer': 5, 'min_activity': 15})
            self.assertEqual(result['ranked_plans'], [])
            self.assertIsNone(result['direct_trip'])
            self.assertEqual(store.overview()['stats']['ready_places'], 0)

    def test_reimport_preserves_local_place_edits(self):
        with tempfile.TemporaryDirectory() as directory:
            store = CampusStore(Path(directory) / 'campus.sqlite3')
            store.import_bundle(self.bundle)
            p = store.overview()['places'][0]
            p['name'] = '사용자가 확인한 이름'
            store.save_place(p)
            store.import_bundle(self.bundle)
            self.assertEqual(next(x for x in store.overview()['places'] if x['id'] == p['id'])['name'], p['name'])
            self.assertEqual(len(store.overview()['places']), 284)


if __name__ == '__main__':
    unittest.main()
