"""Disposable estimated routing graph from the retained campus reference map.

This module never writes to CampusStore. Reference ways lack access/layer/node-ID
tags; the result is a stated geometric model, not verified walking directions.
Only identical recorded vertices connect ways. Geometric crossings are not split.
Endpoint access links are separate, bounded straight-line model connectors.
"""
from __future__ import annotations

import math

from import_campus_osm import distance_m
from planner import number

BOUNDS = (37.43, 126.93, 37.49, 126.99)
SCALE_Y = math.pi * 6371008.8 / 180
SCALE_X = SCALE_Y * math.cos(math.radians(37.46))


def _point(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    lat, lng = value
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value):
        return None
    if not BOUNDS[0] <= lat <= BOUNDS[2] or not BOUNDS[1] <= lng <= BOUNDS[3]:
        return None
    return lat, lng


def _xy(point):
    return (point[1] - 126.95) * SCALE_X, (point[0] - 37.46) * SCALE_Y


def _nearest(point, segments):
    """Project to one segment, never snap different disconnected paths together."""
    x, y = _xy(point)
    best = None
    for index, segment in enumerate(segments):
        ax, ay, dx, dy, squared = segment['projection']
        fraction = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / squared))
        ex, ey = x - ax - fraction * dx, y - ay - fraction * dy
        candidate = (ex * ex + ey * ey, index, fraction)
        if best is None or candidate[:2] < best[:2]:
            best = candidate
    if best is None:
        return None
    _, index, fraction = best
    segment = segments[index]
    a, b = segment['a'], segment['b']
    projected = (a[0] + fraction * (b[0] - a[0]), a[1] + fraction * (b[1] - a[1]))
    return index, fraction, projected, distance_m(point, projected)


def build_graph(state, endpoints=None, *, speed_m_per_min=70, include_roads=True,
                max_connector_m=150, indoor_minutes=0, main_component_fallback=True):
    """Return {nodes, edges, metadata, unconnected} for the automatic planner.

    `state` is CampusStore.overview() or an imported snapshot. `endpoints` is a
    list of actual located place objects, normally all stored buildings. Named
    rooms without coordinates should use their documented parent building in the
    caller, with separately disclosed indoor-time allowances.
    """
    speed = number(speed_m_per_min, '추정 보행 속도(m/분)', 10, 200)
    limit = number(max_connector_m, '모델 접근 연결 상한(m)', 0, 500)
    indoor = number(indoor_minutes, '모델 실내 접근 시간(분)', 0, 30)
    if type(include_roads) is not bool or type(main_component_fallback) is not bool:
        raise ValueError('경로 모델 선택은 true 또는 false여야 합니다.')
    metadata = state.get('metadata', {})
    source = metadata.get('source', metadata)
    references = source.get('reference_paths', [])
    if not isinstance(references, list):
        raise ValueError('참고 지도 경로 배열이 필요합니다.')
    if endpoints is None:
        endpoints = state.get('places', [])
    if not isinstance(endpoints, list):
        raise ValueError('좌표가 있는 장소 목록이 필요합니다.')
    nodes, vertices, segments, seen_segments = {}, {}, [], {}
    omitted = {'non_walk_reference': 0, 'invalid_or_outside_segments': 0,
               'duplicate_segments': 0}

    def vertex(point):
        if point not in vertices:
            ident = f'__estimate_vertex_{len(vertices)}'
            vertices[point] = ident
            nodes[ident] = {'id': ident, 'name': '지도 경유점', 'lat': point[0], 'lng': point[1]}
        return vertices[point]

    # Footway precedes road so duplicated geometry retains the more specific kind.
    for way in sorted(references, key=lambda r: (r.get('kind') != 'footway', r.get('id', ''))):
        kind = way.get('kind')
        if kind not in ('footway', 'road') or kind == 'road' and not include_roads:
            omitted['non_walk_reference'] += 1
            continue
        geometry = way.get('geometry', [])
        if not isinstance(geometry, list):
            continue
        for left, right in zip(geometry, geometry[1:]):
            a, b = _point(left), _point(right)
            if a is None or b is None or a == b:
                omitted['invalid_or_outside_segments'] += 1
                continue
            key = tuple(sorted((a, b)))
            if key in seen_segments:
                omitted['duplicate_segments'] += 1
                continue
            seen_segments[key] = len(segments)
            ax, ay = _xy(a); bx, by = _xy(b)
            dx, dy = bx - ax, by - ay
            segments.append({'a': a, 'b': b, 'from': vertex(a), 'to': vertex(b),
                             'kind': kind, 'source_url': way.get('source_url'),
                             'source_way_id': way.get('id'),
                             'projection': (ax, ay, dx, dy, dx * dx + dy * dy),
                             'anchors': {0.0: vertex(a), 1.0: vertex(b)}})
    reference_vertex_count = len(vertices)
    # Components of the reference topology, before any building access models.
    adjacent = {ident: set() for ident in vertices.values()}
    for segment in segments:
        adjacent[segment['from']].add(segment['to'])
        adjacent[segment['to']].add(segment['from'])
    component_by_vertex, component_sizes = {}, []
    for ident in adjacent:
        if ident in component_by_vertex:
            continue
        component = len(component_sizes)
        pending = [ident]; component_by_vertex[ident] = component; size = 0
        while pending:
            current = pending.pop(); size += 1
            for other in adjacent[current]:
                if other not in component_by_vertex:
                    component_by_vertex[other] = component; pending.append(other)
        component_sizes.append(size)
    main_component = max(range(len(component_sizes)), key=component_sizes.__getitem__) if component_sizes else None
    main_indices = [i for i, s in enumerate(segments) if component_by_vertex[s['from']] == main_component]
    main_segments = [segments[i] for i in main_indices]
    edges, unconnected, access = [], [], []
    endpoint_ids = set()
    for place in endpoints:
        pid = place.get('id')
        if not isinstance(pid, str) or not pid or pid.startswith('__estimate_') or pid in endpoint_ids:
            raise ValueError('장소 ID는 중복 없는 문자열이며 내부 경유점 ID와 달라야 합니다.')
        endpoint_ids.add(pid)
        point = _point((place.get('lat'), place.get('lng')))
        if point is None:
            unconnected.append(pid)
            access.append({'place_id': pid, 'connected': False, 'reason': '좌표 미확인 또는 관악 범위 밖'})
            continue
        nodes[pid] = {'id': pid, 'name': place.get('name', pid), 'lat': point[0], 'lng': point[1]}
        nearest = _nearest(point, segments)
        selection = 'nearest_reference_segment'
        original_nearest_distance = None if nearest is None else nearest[3]
        original_component = None if nearest is None else component_by_vertex[segments[nearest[0]]['from']]
        if (main_component_fallback and nearest is not None and original_component != main_component
                and component_sizes[original_component] < 10):
            main_nearest = _nearest(point, main_segments)
            if main_nearest is not None and main_nearest[3] <= min(75, limit):
                nearest = (main_indices[main_nearest[0]], *main_nearest[1:])
                selection = 'main_component_access_model'
        if nearest is None or nearest[3] > limit:
            unconnected.append(pid)
            access.append({'place_id': pid, 'connected': False,
                           'reason': '근처 참고 경로 없음' if nearest is None else '모델 접근 연결 상한 초과',
                           'nearest_distance_m': None if nearest is None else nearest[3]})
            continue
        index, fraction, projected, meters = nearest
        fraction = round(fraction, 12)
        segment = segments[index]
        if fraction not in segment['anchors']:
            anchor = f'__estimate_anchor_{index}_{fraction:.12f}'
            segment['anchors'][fraction] = anchor
            # Segment-specific anchors do not merge at geometric crossings.
            nodes[anchor] = {'id': anchor, 'name': '모델 경로 접속점', 'lat': projected[0], 'lng': projected[1]}
        anchor = segment['anchors'][fraction]
        edges.append({'from': pid, 'to': anchor, 'minutes': meters / speed + indoor,
                      'distance_m': meters, 'bidirectional': True,
                      'kind': 'estimated_access_connector', 'estimated': True,
                      'geometry': [list(point), [nodes[anchor]['lat'], nodes[anchor]['lng']]],
                      'source_url': place.get('source_url'), 'source_way_id': segment['source_way_id'],
                      'indoor_minutes': indoor,
                      'source_note': '건물 대표점과 인접 경로 사이의 직선 접근 모델; 실제 출입구·통로 확인값 아님'})
        access.append({'place_id': pid, 'connected': True, 'connector_distance_m': meters,
                       'source_way_id': segment['source_way_id'], 'selection': selection,
                       'nearest_reference_distance_m': original_nearest_distance,
                       'nearest_reference_component_vertices': component_sizes[original_component],
                       'selected_reference_component': component_by_vertex[segment['from']],
                       'selected_reference_component_vertices': component_sizes[component_by_vertex[segment['from']]]})
    for segment in segments:
        anchors = sorted(segment['anchors'].items())
        for (_, start), (_, end) in zip(anchors, anchors[1:]):
            a = nodes[start]['lat'], nodes[start]['lng']
            b = nodes[end]['lat'], nodes[end]['lng']
            meters = distance_m(a, b)
            edges.append({'from': start, 'to': end, 'minutes': meters / speed,
                          'distance_m': meters, 'bidirectional': True,
                          'kind': 'estimated_reference_' + segment['kind'], 'estimated': True,
                          'geometry': [list(a), list(b)], 'source_url': segment['source_url'],
                          'source_way_id': segment['source_way_id'],
                          'source_note': '공개 참고 선형에 보행 속도를 적용한 추정; 통행 권한·경사·방향·층 정보 미반영'})
    # Preserve actual directed observations and OSM-tagged imported walking edges.
    # Stored places that are not requested endpoints may still be intermediate nodes.
    for place in state.get('places', []):
        point = _point((place.get('lat'), place.get('lng')))
        if point is not None and place.get('id') not in nodes:
            nodes[place['id']] = {'id': place['id'], 'name': place.get('name', place['id']), 'lat': point[0], 'lng': point[1]}
    observed_count = 0
    for observed in state.get('edges', []):
        if observed.get('from') not in nodes or observed.get('to') not in nodes:
            continue
        edge = dict(observed)
        if edge.get('kind') == 'osm':
            edge['minutes'] = number(edge.get('distance_m'), '기록된 보행 거리', .01, 100000) / speed
            edge['estimated'] = True
        else:
            number(edge.get('minutes'), '기록된 도보 시간', .01, 1440)
            edge['estimated'] = False
        edges.append(edge)
        observed_count += 1
    assumptions = [
        '참고 지도의 동일 좌표 정점만 연결하며 선이 화면에서 교차한다는 이유로 연결하지 않습니다.',
        '원본 노드 ID·층·보행 통행 태그가 없어 같은 좌표의 연결과 양방향 통행은 모델 가정입니다.',
        f'거리 ÷ {speed:g}m/분으로 이동시간을 추정합니다. 경사·계단·신호·혼잡은 반영하지 않습니다.',
        f'건물 대표점에서 가장 가까운 경로까지 최대 {limit:g}m의 직선 접근 모델을 별도로 연결합니다. 실제 출입구가 아닙니다.',
        ('도로 참고선도 보행 가능하다고 가정한 추정 모델입니다. 실제 보도와 통행 가능 여부를 확인한 경로가 아닙니다.'
         if include_roads else '보행로로 분류된 참고선만 사용하며 도로 참고선은 제외합니다.'),
        '이 추정 그래프와 연결선은 확인된 보행 간선 데이터베이스에 저장하지 않습니다.',
    ]
    if main_component_fallback:
        assumptions.append('가장 가까운 선이 10개 미만 정점의 고립 조각에 속하면, 75m 이내의 주연결망 접근점을 모델로 선택합니다. 기존 지도 조각끼리 새 간선을 만들지 않습니다.')
    return {'nodes': list(nodes.values()), 'edges': edges, 'unconnected': unconnected,
            'metadata': {'mode': 'estimated_reference_geometry', 'include_roads': include_roads,
                         'speed_m_per_min': speed, 'max_connector_m': limit, 'indoor_minutes': indoor,
                         'main_component_fallback': main_component_fallback,
                         'reference_component_sizes': sorted(component_sizes, reverse=True),
                         'source_url': source.get('source_url'), 'source_commit': source.get('source_commit'),
                         'assumptions': assumptions, 'endpoint_access': access, 'omitted': omitted,
                         'counts': {'reference_vertices': reference_vertex_count, 'reference_segments': len(segments),
                                    'graph_nodes': len(nodes), 'graph_edges': len(edges),
                                    'model_connectors': sum(r['connected'] for r in access),
                                    'stored_edges': observed_count}}}
