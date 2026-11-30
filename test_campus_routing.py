import copy
import math
import unittest

from campus_routing import build_graph
from import_campus_osm import distance_m
from planner import dijkstra, graph_of


def state(paths, places=(), edges=()):
    return {'metadata': {'source': {'reference_paths': paths}},
            'places': list(places), 'edges': list(edges)}


def path(ident, points, kind='footway'):
    return {'id': ident, 'kind': kind, 'geometry': points, 'source_url': 'https://www.openstreetmap.org/way/1'}


def point(ident, lat, lng):
    return {'id': ident, 'name': ident, 'lat': lat, 'lng': lng}


def distances(result, start):
    return dijkstra(graph_of({'nodes': [n['id'] for n in result['nodes']], 'edges': result['edges']}), start)[0]


class EstimatedCampusRoutingTests(unittest.TestCase):
    def test_geometric_crossing_never_creates_a_junction(self):
        data = state([path('a', [[37.46,126.95],[37.4604,126.9504]]),
                      path('b', [[37.46,126.9504],[37.4604,126.95]])])
        result = build_graph(data)
        self.assertEqual(result['metadata']['reference_component_sizes'], [2,2])
        self.assertEqual(len(result['edges']), 2)

    def test_shared_recorded_coordinate_is_connected(self):
        data = state([path('a', [[37.46,126.95],[37.4602,126.95]]),
                      path('b', [[37.4602,126.95],[37.4604,126.95]])])
        self.assertEqual(build_graph(data)['metadata']['reference_component_sizes'], [3])

    def test_projected_points_split_segment_without_endpoint_detours(self):
        a,b=point('a',37.4601,126.95),point('b',37.4603,126.95)
        data=state([path('line',[[37.46,126.95],[37.4604,126.95]])],[a,b])
        result=build_graph(data)
        self.assertAlmostEqual(distances(result,'a')['b'],distance_m((a['lat'],a['lng']),(b['lat'],b['lng']))/70,places=6)
        self.assertEqual(sum(e['kind']=='estimated_access_connector' for e in result['edges']),2)

    def test_connector_limit_and_no_database_mutation(self):
        data=state([path('line',[[37.46,126.95],[37.4604,126.95]])],
                   [point('far',37.46,126.96)])
        original=copy.deepcopy(data)
        result=build_graph(data,max_connector_m=50)
        self.assertEqual(result['unconnected'],['far'])
        self.assertEqual(data,original)

    def test_road_estimates_require_enabled_model_and_green_is_never_routing(self):
        data=state([path('road',[[37.46,126.95],[37.4604,126.95]],'road'),
                    path('green',[[37.46,126.95],[37.46,126.9504]],'green')])
        self.assertFalse(build_graph(data,include_roads=False)['edges'])
        result=build_graph(data)
        self.assertEqual(len(result['edges']),1)
        self.assertEqual(result['edges'][0]['kind'],'estimated_reference_road')

    def test_recorded_directed_edge_keeps_time_and_direction(self):
        data=state([], [point('a',37.46,126.95),point('b',37.4601,126.95)],
                   [{'from':'a','to':'b','minutes':4,'kind':'verified','bidirectional':False}])
        result=build_graph(data)
        self.assertEqual(distances(result,'a')['b'],4)
        self.assertTrue(math.isinf(distances(result,'b')['a']))
        self.assertFalse(result['edges'][0]['estimated'])

    def test_coordinate_edits_are_not_hidden_by_a_stale_cache(self):
        data=state([path('line',[[37.46,126.95],[37.4604,126.95]])],[point('p',37.4602,126.95)])
        self.assertFalse(build_graph(data)['unconnected'])
        data['places'][0]['lng']=126.96
        self.assertEqual(build_graph(data)['unconnected'],['p'])

    def test_small_stub_fallback_selects_main_access_without_bridging_reference_components(self):
        data=state([path('main',[[37.46+i*.0001,126.95] for i in range(4)]),
                    path('stub',[[37.4601,126.9501],[37.4603,126.9501]])],
                   [point('p',37.4602,126.95011)])
        result=build_graph(data)
        access=result['metadata']['endpoint_access'][0]
        self.assertEqual(access['selection'],'main_component_access_model')
        self.assertEqual(access['nearest_reference_component_vertices'],2)
        self.assertEqual(result['metadata']['reference_component_sizes'],[4,2])
        self.assertEqual(sum(e['kind']=='estimated_access_connector' for e in result['edges']),1)

    def test_fallback_rejects_main_network_over_75_meters(self):
        data=state([path('main',[[37.46+i*.0001,126.951] for i in range(4)]),
                    path('stub',[[37.4601,126.95],[37.4603,126.95]])],
                   [point('p',37.4602,126.95001)])
        result=build_graph(data)
        self.assertEqual(result['metadata']['endpoint_access'][0]['selection'],'nearest_reference_segment')

    def test_fallback_does_not_discard_a_large_separate_component(self):
        data=state([path('main',[[37.46+i*.00003,126.95] for i in range(11)]),
                    path('separate',[[37.46+i*.00003,126.9501] for i in range(10)])],
                   [point('p',37.4602,126.95011)])
        result=build_graph(data)
        self.assertEqual(result['metadata']['endpoint_access'][0]['selection'],'nearest_reference_segment')
        self.assertEqual(result['metadata']['endpoint_access'][0]['nearest_reference_component_vertices'],10)


if __name__=='__main__':unittest.main()
