"""Synthetic topology only; these coordinates are not surveyed campus data."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from import_campus_osm import convert


def fixture():
    return {'elements': [
        {'type': 'node', 'id': 1, 'lat': 37.46, 'lon': 126.95},
        {'type': 'node', 'id': 2, 'lat': 37.4601, 'lon': 126.95},
        {'type': 'node', 'id': 3, 'lat': 37.4602, 'lon': 126.95},
        {'type': 'way', 'id': 10, 'nodes': [1, 2, 3], 'tags': {'highway': 'footway'}}]}


class OSMImportTests(unittest.TestCase):
    def test_segments_keep_real_shared_nodes_and_distance(self):
        out = convert(fixture(), raw_sha256='known', retrieved_at='2026-11-29T00:00:00Z')
        self.assertEqual(len(out['places']), 3)
        self.assertEqual(len(out['edges']), 2)
        self.assertEqual(out['edges'][0]['to'], out['edges'][1]['from'])
        self.assertAlmostEqual(out['edges'][0]['distance_m'], 11.12, places=2)
        self.assertEqual(out['metadata']['raw_sha256'], 'known')
        self.assertEqual(out['metadata']['license'], 'ODbL-1.0')
        self.assertFalse(out['metadata']['campus_boundary_verified'])

    def test_motor_oneway_does_not_restrict_walk_but_foot_oneway_does(self):
        payload = fixture()
        payload['elements'][-1]['tags']['oneway'] = 'yes'
        self.assertTrue(convert(payload)['edges'][0]['bidirectional'])
        payload['elements'][-1]['tags']['oneway:foot'] = 'yes'
        edge = convert(payload)['edges'][0]
        self.assertFalse(edge['bidirectional'])
        self.assertEqual(edge['from'], 'osm:node:1')
        payload['elements'][-1]['tags']['oneway:foot'] = '-1'
        edge = convert(payload)['edges'][0]
        self.assertEqual(edge['from'], 'osm:node:2')
        self.assertEqual(edge['geometry'][0], [37.4601, 126.95])

    def test_explicit_and_conditional_way_restrictions(self):
        for extra in ({'foot': 'no'}, {'access': 'private'}, {'foot': 'use_sidepath'},
                      {'foot:conditional': 'yes @ (Mo-Fr)'}, {'opening_hours': 'Mo-Fr'},
                      {'foot:forward:conditional': 'yes @ (08:00-20:00)'},
                      {'highway': 'motorway'}, {'area': 'yes'}):
            payload = fixture()
            payload['elements'][-1]['tags'].update(extra)
            with self.subTest(extra=extra):
                self.assertEqual(convert(payload)['edges'], [])
        payload['elements'][-1]['tags'] = {'highway': 'footway', 'access': 'private', 'foot': 'yes'}
        self.assertEqual(len(convert(payload)['edges']), 2)

    def test_restricted_shared_gate_never_connects_its_sides(self):
        for tags in ({'barrier': 'gate', 'access': 'private'}, {'foot': 'no'}):
            payload = fixture()
            payload['elements'][1]['tags'] = tags
            out = convert(payload)
            self.assertEqual(out['edges'], [])
            self.assertEqual(out['metadata']['omitted']['restricted_nodes'], 2)

    def test_duplicate_skeleton_preserves_point_identity(self):
        payload = fixture()
        payload['elements'][0]['tags'] = {'name': 'synthetic cafe', 'amenity': 'cafe'}
        payload['elements'].append({'type': 'node', 'id': 1, 'lat': 37.46, 'lon': 126.95})
        first = convert(payload)['places'][0]
        self.assertEqual(first['name'], 'synthetic cafe')
        self.assertEqual(first['category'], 'cafe')

    def test_incomplete_way_is_not_bridged(self):
        payload = fixture()
        payload['elements'][-1]['nodes'] = [1, 999, 3]
        out = convert(payload)
        self.assertFalse(out['edges'])
        self.assertEqual(out['metadata']['omitted']['incomplete_ways'], 1)

    def test_building_centroid_is_unconnected_and_not_an_entrance(self):
        payload = fixture()
        payload['elements'].append({'type': 'way', 'id': 20, 'nodes': [1, 2, 3, 1],
                                    'tags': {'building': 'university', 'name': '합성 99동', 'ref': '99'}})
        out = convert(payload)
        building = next(p for p in out['places'] if p['id'] == 'osm:way:20')
        self.assertEqual(building['building_number'], '99')
        self.assertEqual(building['geometry_source'], 'outline_vertex_mean_not_entrance')
        self.assertFalse(any(building['id'] in (e['from'], e['to']) for e in out['edges']))

    def test_partial_error_and_invalid_coordinate_rejected(self):
        payload = fixture()
        payload['remark'] = 'runtime timeout'
        with self.assertRaises(ValueError):
            convert(payload)
        del payload['remark']
        payload['elements'][0]['lat'] = float('nan')
        with self.assertRaises(ValueError):
            convert(payload)

    def test_cli_failure_preserves_existing_output(self):
        script = Path(__file__).with_name('import_campus_osm.py')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source, target = path/'raw.json', path/'graph.json'
            source.write_text(json.dumps({'elements': [], 'remark': 'timeout'}))
            target.write_text('preserve')
            run = subprocess.run([sys.executable, str(script), '--input', str(source),
                                  '--output', str(target)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 2)
            self.assertEqual(target.read_text(), 'preserve')

    def test_cli_persists_importable_graph_without_filling_unknown_properties(self):
        from campus import CampusStore
        script = Path(__file__).with_name('import_campus_osm.py')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source, target, database = path/'raw.json', path/'graph.json', path/'campus.sqlite3'
            payload = fixture()
            payload['elements'].append({'type': 'way', 'id': 20, 'nodes': [1, 2, 3, 1],
                                        'tags': {'building': 'university', 'name': '합성 건물'}})
            source.write_text(json.dumps(payload))
            run = subprocess.run([sys.executable, str(script), '--input', str(source),
                                  '--output', str(target), '--db', str(database)],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            snapshot = CampusStore(database).overview()
            self.assertEqual(len(snapshot['edges']), 4)  # 양방향 두 구간의 방향별 간선
            self.assertEqual(len(snapshot['places']), 4)
            self.assertTrue(all(p['hours'] is None and p['accessible'] is None
                                for p in snapshot['places']))


if __name__ == '__main__':
    unittest.main()
