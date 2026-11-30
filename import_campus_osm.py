"""공개 OSM 원본을 출처가 있는 관악캠퍼스 보행 그래프로 변환한다.

Python 표준 라이브러리만 사용한다. 다운로드는 고정된 Overpass HTTPS
엔드포인트를 사용하며 TLS 검증을 유지한다. 건물과 도로 사이를 직선으로
연결하지 않는다. OSM 도로 길이에 보행 속도를 적용한 시간은 추정값이다.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import tempfile
from urllib.request import Request, urlopen

ENDPOINT = 'https://overpass-api.de/api/interpreter'
# 수집 범위이며 서울대학교의 소유지 경계 또는 보행 허용 구역을 뜻하지 않는다.
BOUNDS = (37.445, 126.940, 37.470, 126.970)
WALKABLE = {'footway', 'path', 'pedestrian', 'steps', 'living_street',
            'residential', 'service', 'unclassified', 'tertiary'}
DENIED = {'no', 'private', 'use_sidepath', 'customers', 'permit'}
MAX_BYTES = 40 * 1024 * 1024


def distance_m(a, b):
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    dlat, dlng = lat2 - lat1, math.radians(b[1] - a[1])
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 6371008.8 * 2 * math.asin(min(1, math.sqrt(h)))


def coordinates(row):
    lat, lng = row.get('lat'), row.get('lon')
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
           for v in (lat, lng)) or not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError('OSM 원본의 위도·경도가 올바르지 않습니다.')
    return lat, lng


def inside(point):
    south, west, north, east = BOUNDS
    return south <= point[0] <= north and west <= point[1] <= east


def permitted(tags):
    """명시적 노드/보행로 출입 제한과 해석할 수 없는 조건부 제한 제외."""
    if tags.get('foot') in DENIED:
        return False
    if tags.get('access') in DENIED and tags.get('foot') not in ('yes', 'designated', 'permissive'):
        return False
    # 조건부 제한을 날짜/시간 없이 해석하여 통행 가능하다고 단정하지 않는다.
    if any(key in tags for key in ('access:conditional', 'foot:conditional',
                                   'foot:forward:conditional', 'foot:backward:conditional',
                                   'opening_hours')):
        return False
    return True


def walkable(tags):
    return tags.get('highway') in WALKABLE and tags.get('area') != 'yes' and permitted(tags)


def source_url(kind, ident):
    return f'https://www.openstreetmap.org/{kind}/{ident}'


def category(tags):
    if tags.get('amenity') == 'library':
        return 'library'
    if tags.get('amenity') == 'cafe':
        return 'cafe'
    if tags.get('building') and (tags.get('name') or tags.get('ref')):
        return 'classroom'
    return None


def convert(payload, *, raw_sha256='', retrieved_at=None):
    """Overpass JSON을 /api/campus/import용 데이터로 변환한다.

    원본에 실제로 존재하는 노드만 그래프 정점으로 쓴다. 건물 중심은 위치
    표시용 POI이며 연결이 없으면 경로 계산에서 도달 불가로 남는다.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get('elements'), list):
        raise ValueError('elements 배열이 있는 Overpass JSON이 필요합니다.')
    if payload.get('remark'):
        raise ValueError('Overpass 오류/시간 초과 응답은 불완전할 수 있어 가져오지 않습니다.')
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    retrieved_at = retrieved_at or payload.get('_capture', {}).get('retrieved_at')
    captured_date = (retrieved_at or now)[:10]
    nodes, ways = {}, []
    for item in payload['elements']:
        if not isinstance(item, dict) or not isinstance(item.get('id'), int):
            raise ValueError('OSM 요소 id/type을 확인하세요.')
        if not isinstance(item.get('tags', {}), dict):
            raise ValueError('OSM tags는 객체여야 합니다.')
        if item.get('type') == 'node':
            coordinates(item)
            # Overpass recurse는 앞서 받은 상세 node의 skeleton을 다시 보낼 수 있다.
            old = nodes.get(item['id'], {})
            nodes[item['id']] = dict(old, **item)
            if old.get('tags') and not item.get('tags'):
                nodes[item['id']]['tags'] = old['tags']
        elif item.get('type') == 'way':
            ways.append(item)
    places, edges, included = {}, [], set()
    omitted = {'restricted_or_unsupported_ways': 0, 'incomplete_ways': 0,
               'outside_segments': 0, 'restricted_nodes': 0, 'unconnected_points': 0}

    def add_node(ident):
        key = f'osm:node:{ident}'
        node = nodes[ident]
        lat, lng = coordinates(node)
        tags = node.get('tags', {})
        places[key] = {'id': key, 'name': tags.get('name') or f'보행 분기점 {ident}',
                       'category': category(tags) or 'waypoint', 'lat': lat, 'lng': lng,
                       'source_url': source_url('node', ident), 'checked_on': captured_date,
                       'geometry_source': 'osm_node', 'tags': tags}
        included.add(ident)
        return key

    for way in ways:
        tags = way.get('tags', {})
        if not walkable(tags):
            if 'highway' in tags:
                omitted['restricted_or_unsupported_ways'] += 1
            continue
        ids = way.get('nodes', [])
        if len(ids) < 2 or any(n not in nodes for n in ids):
            omitted['incomplete_ways'] += 1
            continue
        forward = tags.get('foot:forward') not in DENIED
        backward = tags.get('foot:backward') not in DENIED
        if tags.get('oneway:foot') in ('yes', '1', 'true'):
            backward = False
        elif tags.get('oneway:foot') == '-1':
            forward = False
        for first, second in zip(ids, ids[1:]):
            a, b = coordinates(nodes[first]), coordinates(nodes[second])
            if not all(permitted(nodes[n].get('tags', {})) for n in (first, second)):
                omitted['restricted_nodes'] += 1
                continue
            if not inside(a) or not inside(b):
                omitted['outside_segments'] += 1
                continue
            if first == second or a == b or not (forward or backward):
                continue
            start, end = add_node(first), add_node(second)
            geom = [list(a), list(b)]
            if not forward:
                start, end, geom = end, start, geom[::-1]
            edges.append({'from': start, 'to': end, 'distance_m': round(distance_m(a, b), 3),
                          'bidirectional': forward and backward, 'kind': 'osm',
                          'source_url': source_url('way', way['id']), 'checked_on': captured_date,
                          'geometry': geom, 'highway': tags['highway'],
                          'surface': tags.get('surface'), 'incline': tags.get('incline'),
                          'access_basis': 'OSM tags; field verification pending'})

    for ident, node in nodes.items():
        if ident not in included and category(node.get('tags', {})) and inside(coordinates(node)):
            add_node(ident)
    for way in ways:
        tags = way.get('tags', {})
        kind = category(tags)
        if not kind:
            continue
        ids = way.get('nodes', [])
        if not ids or any(n not in nodes for n in ids):
            continue
        # 닫힌 윤곽의 중복 시작/끝점은 한 번만 센다. 중심은 입구나 접속점이 아니다.
        pts = [coordinates(nodes[n]) for n in dict.fromkeys(ids)]
        lat, lng = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        if not inside((lat, lng)):
            continue
        key = f"osm:way:{way['id']}"
        name = tags.get('name') or tags.get('ref') or f"OSM {kind} {way['id']}"
        entry = {'id': key, 'name': name, 'category': kind, 'lat': lat, 'lng': lng,
                 'source_url': source_url('way', way['id']), 'checked_on': captured_date,
                 'geometry_source': 'outline_vertex_mean_not_entrance', 'tags': tags}
        ref = tags.get('ref', '')
        match = re.search(r'(?:^|\s|\()(\d+(?:-\d+)?)동', name)
        if re.fullmatch(r'\d+(?:-\d+)?', ref):
            entry['building_number'] = ref
        elif match:
            entry['building_number'] = match.group(1)
        places[key] = entry
    connected = {edge[key] for edge in edges for key in ('from', 'to')}
    omitted['unconnected_points'] = sum(key not in connected for key in places)
    return {'schema_version': 1, 'campus': 'snu_gwanak', 'places': list(places.values()),
            'edges': edges, 'metadata': {
                'provider': 'OpenStreetMap', 'source_url': ENDPOINT,
                'license': 'ODbL-1.0', 'license_url': 'https://opendatacommons.org/licenses/odbl/1-0/',
                'attribution': '© OpenStreetMap contributors',
                'attribution_url': 'https://www.openstreetmap.org/copyright',
                'retrieved_at': retrieved_at, 'imported_at': now,
                'osm_base_timestamp': payload.get('osm3s', {}).get('timestamp_osm_base'),
                'raw_sha256': raw_sha256, 'bounds_south_west_north_east': list(BOUNDS),
                'campus_boundary_verified': False, 'counts': {'places': len(places), 'edges': len(edges)},
                'omitted': omitted,
                'notice': '직사각형 수집 범위이며 관악캠퍼스 내부 여부는 확인해야 합니다. '
                          'OSM 중심 좌표는 출입구가 아닙니다. 건물-도로 연결을 자동 생성하지 않습니다. '
                          '길 길이와 속도로 계산한 도보 시간은 추정치이며 경사·계단·출입 제한을 확인하세요. '
                          'checked_on은 수집/가져오기 날짜이며 현장 확인 날짜가 아닙니다.'}}


def atomic_write(path, raw):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--input', type=Path, help='보존한 Overpass JSON 원본')
    source.add_argument('--download', action='store_true', help='공개 Overpass 서버에서 새로 수집')
    parser.add_argument('--raw-output', type=Path, default=Path('data/campus_sources/gwanak_raw.json'),
                        help='다운로드 원본 저장 위치')
    parser.add_argument('--output', type=Path, default=Path('data/campus_sources/gwanak_graph.json'),
                        help='변환한 그래프 JSON 저장 위치')
    parser.add_argument('--db', type=Path, help='지정하면 campus SQLite 저장소에도 가져오기')
    parser.add_argument('--retrieved-at', help='원본을 취득한 ISO 8601 시각; 파일 입력 시 선택')
    args = parser.parse_args()
    if args.raw_output and args.raw_output.resolve() == args.output.resolve():
        parser.error('원본과 변환 결과는 서로 다른 파일이어야 합니다.')
    if args.input and args.input.resolve() == args.output.resolve():
        parser.error('입력 원본을 덮어쓸 수 없습니다.')
    try:
        retrieved_at = args.retrieved_at
        if retrieved_at:
            datetime.fromisoformat(retrieved_at.replace('Z', '+00:00'))
        if args.download:
            south, west, north, east = BOUNDS
            bbox = f'{south},{west},{north},{east}'
            query = f'[out:json][timeout:60];(way["highway"]({bbox});nwr["amenity"~"^(library|cafe)$"]({bbox});way["building"]({bbox}););out body;>;out skel qt;'
            request = Request(ENDPOINT, data=query.encode(), headers={
                'User-Agent': 'Capture-the-GAP/1.0 (SNU campus educational project)',
                'Content-Type': 'text/plain; charset=utf-8', 'Accept': 'application/json'})
            with urlopen(request, timeout=75) as response:
                raw = response.read(MAX_BYTES + 1)
            retrieved_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
        else:
            with args.input.open('rb') as stream:
                raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('원본이 40 MiB 제한을 초과했습니다.')
        result = convert(json.loads(raw), raw_sha256=hashlib.sha256(raw).hexdigest(),
                         retrieved_at=retrieved_at)
        if not result['edges']:
            raise ValueError('수집 범위에 보행 간선이 없습니다. 기존 자료는 보존합니다.')
        if args.db:
            from campus import CampusStore
            CampusStore(args.db).import_bundle(result)
        if args.download:
            atomic_write(args.raw_output, raw)
        atomic_write(args.output, json.dumps(result, ensure_ascii=False, indent=2).encode())
        print(json.dumps(result['metadata']['counts'], ensure_ascii=False))
        if args.db:
            print(f'캠퍼스 저장소: {args.db}')
        print(result['metadata']['notice'])
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, f'OSM 가져오기 실패: {exc}\n')


if __name__ == '__main__':
    main()
