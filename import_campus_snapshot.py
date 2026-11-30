"""Import the pinned public SNU Ieum campus reference snapshot for offline use.

This source is a prototype with unreviewed building/footprint matches. Its paths
lack original OSM topology and access tags: they are retained as references and
never stored as verified walking edges. Automatic routing can use a separate,
explicitly estimated graph. Existing private records are preserved.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

from import_campus_osm import atomic_write

SOURCE_COMMIT = 'e5574b4d5a9dc9b99f7ce216b65fbfcc0b319340'
SOURCE_PATH = 'data/campus/campus-draft.json'
SOURCE_URL = f'https://raw.githubusercontent.com/sesepark/snu-ieum/{SOURCE_COMMIT}/{SOURCE_PATH}'
SOURCE_PAGE = f'https://github.com/sesepark/snu-ieum/blob/{SOURCE_COMMIT}/{SOURCE_PATH}'
SOURCE_SHA256 = '3d8d3865c418006f0670743d24212e9c49c7856528240236712be57aa5850948'
DEFAULT_INPUT = Path(__file__).parent / 'data/campus_sources/snu_ieum_20261031.json'
DEFAULT_OUTPUT = Path(__file__).parent / 'data/campus_sources/gwanak_snapshot.json'
MAX_BYTES = 10 * 1024 * 1024


def point(value):
    """Source GeoJSON order is longitude, latitude."""
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError('원본 좌표는 [경도, 위도]여야 합니다.')
    lng, lat = value
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value):
        raise ValueError('원본 좌표가 유한한 수가 아닙니다.')
    if not -180 <= lng <= 180 or not -90 <= lat <= 90:
        raise ValueError('원본 WGS84 좌표 범위가 잘못되었습니다.')
    return lat, lng


def polygon_point(geometry):
    if not isinstance(geometry, dict) or geometry.get('type') != 'Polygon':
        raise ValueError('원본 건물 윤곽 Polygon이 필요합니다.')
    ring = geometry.get('coordinates', [[]])[0]
    coords = [point(p) for p in ring]
    if len(coords) < 4 or coords[0] != coords[-1]:
        raise ValueError('건물 윤곽은 닫힌 외곽선이어야 합니다.')
    vertices = list(dict.fromkeys(coords[:-1]))
    if len(vertices) < 3:
        raise ValueError('건물 윤곽의 서로 다른 꼭짓점이 부족합니다.')
    return (sum(p[0] for p in vertices) / len(vertices), sum(p[1] for p in vertices) / len(vertices))


def convert(raw, *, acquired_at=None):
    """Only the pinned source bytes are accepted; no upstream branch drift."""
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError('고정된 공개 원본의 SHA-256이 일치하지 않습니다. 원본을 덮어쓰지 말고 출처를 확인하세요.')
    data = json.loads(raw)
    source_by_id = {s['id']: s for s in data['sources']}
    places, references = [], []
    for building in data['buildings']:
        pid = 'snapshot:' + building['id']
        geometry = building['footprint']
        official_point = building.get('point')
        if official_point is not None:
            lat, lng = point(official_point)
            geometry_source = 'upstream_official_point_not_entrance'
            source = source_by_id['snu-buildings']
            source_url = source['url']
        else:
            lat, lng = polygon_point(geometry)
            geometry_source = 'outline_vertex_mean_not_entrance'
            source = source_by_id['osm']
            # The original OSM way identity is retained only when present.
            prefix, separator, ident = building['id'].rpartition('osm-way-')
            source_url = f'https://www.openstreetmap.org/way/{ident}' if separator and ident.isdigit() else SOURCE_PAGE
        checked_on = source['retrievedAt'][:10]
        name = building['name']
        place = {'id': pid, 'name': name,
                 'category': 'library' if '도서관' in name else 'classroom',
                 'lat': lat, 'lng': lng, 'source_url': source_url, 'checked_on': checked_on,
                 'geometry_source': geometry_source,
                 'accessible': None, 'hours': None, 'quiet': None, 'uncrowded': None,
                 'preference': None, 'facility': {'study': None, 'laptop': None, 'rest': None},
                 'source_note': ''}
        if building.get('number'):
            place['building_number'] = str(building['number'])
        places.append(place)
        if geometry is not None:
            polygon_point(geometry)  # Validate before keeping source geometry.
            reference = {'id': pid, 'name': name, 'geometry': geometry,
                         'match_status': building['matchStatus'], 'source_url': SOURCE_PAGE}
            if building.get('number'):
                reference['building_number'] = str(building['number'])
            references.append(reference)
    paths = []
    for path in data['paths']:
        geometry = [list(point(p)) for p in path['points']]
        if len(geometry) < 2:
            raise ValueError('원본 참고 도형의 점 수가 부족합니다.')
        ident = path['id'].removeprefix('osm-way-')
        paths.append({'id': path['id'], 'kind': path['kind'], 'geometry': geometry,
                      'source_url': f'https://www.openstreetmap.org/way/{ident}' if ident.isdigit() else SOURCE_PAGE})
    return {'schema_version': 1, 'campus': 'snu_gwanak', 'places': places, 'edges': [],
            'metadata': {
                'provider': 'SNU Ieum public reference snapshot (upstream SNU campus map / OpenStreetMap)',
                'source_url': SOURCE_URL, 'source_page': SOURCE_PAGE, 'source_commit': SOURCE_COMMIT,
                'raw_sha256': digest, 'acquired_at': acquired_at,
                'upstream_manifest': data['manifest'], 'upstream_sources': [source_by_id[k] for k in ('osm', 'snu-buildings')],
                'attribution': '© OpenStreetMap contributors · 서울대학교 캠퍼스맵 최소 건물 사실 · SNU Ieum 공개 스냅샷',
                'license': 'OSM geometry: ODbL-1.0; SNU identity facts: upstream metadata-only declaration',
                'license_url': 'https://opendatacommons.org/licenses/odbl/1-0/',
                'counts': {'places': len(places), 'official_points': sum(b['point'] is not None for b in data['buildings']),
                           'derived_outline_points': sum(b['point'] is None for b in data['buildings']),
                           'reference_buildings': len(references), 'reference_paths': len(paths), 'routing_edges': 0},
                'reference_buildings': references, 'reference_paths': paths,
                'notice': '2026-10-26 취득 사실을 담은 공개 prototype 스냅샷입니다. 현재 현장 확인이나 공식 인증을 뜻하지 않습니다. '
                          '일부 건물 명칭과 윤곽의 대응은 검수 전입니다. 윤곽 평균점은 출입구가 아닙니다. '
                          '참고 선에는 원본 OSM 노드 ID·보행 권한·층 정보가 없어 확인된 보행 간선으로 저장하지 않습니다. 자동 추천은 별도 추정 모델을 사용합니다. '
                          '운영 시간·이용 권한·시설 평가는 이 원본에 포함되어 있지 않습니다.'}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--db', type=Path, help='지정하면 기존 항목을 보존하여 로컬 캠퍼스 DB에 병합')
    parser.add_argument('--acquired-at', help='이 고정 원본 파일을 확보한 ISO 8601 시각')
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error('원본 파일을 변환 결과로 덮어쓸 수 없습니다.')
    try:
        raw = args.input.read_bytes()
        if len(raw) > MAX_BYTES:
            raise ValueError('원본 크기 제한을 초과했습니다.')
        acquired_at = args.acquired_at
        acquisition_file = args.input.with_name('acquisition.json')
        if acquired_at is None and acquisition_file.exists():
            acquisition = json.loads(acquisition_file.read_text(encoding='utf-8'))
            if acquisition.get('sha256') == hashlib.sha256(raw).hexdigest():
                acquired_at = acquisition.get('acquired_at')
        if acquired_at:
            datetime.fromisoformat(acquired_at.replace('Z', '+00:00'))
        bundle = convert(raw, acquired_at=acquired_at)
        encoded = json.dumps(bundle, ensure_ascii=False, indent=2, allow_nan=False).encode()
        if args.db:
            from campus import CampusStore
            CampusStore(args.db).import_bundle(bundle)
        atomic_write(args.output, encoded)
        print(json.dumps(bundle['metadata']['counts'], ensure_ascii=False))
        print('참고 지도 저장 완료. 보행 경로는 확인 후 별도로 등록합니다.')
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(2, f'공개 캠퍼스 스냅샷 가져오기 실패: {exc}\n')


if __name__ == '__main__':
    main()
