"""Persistent, provenance-aware Gwanak walking graph and gap recommendations.

Manual mode uses only recorded walking edges. Automatic mode builds a temporary
reference-map routing model with disclosed access connectors and suitability
defaults; model outputs are never persisted as observations. SQLite stores local
user data; no credentials are persisted.
"""
from __future__ import annotations

from contextlib import closing
from datetime import date, datetime, timezone, timedelta
import json
import math
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit
from uuid import uuid4

from planner import FEATURES, TASKS, clock, dijkstra, graph_of, number, path_to, recommend

CATEGORIES = ('library', 'cafe', 'department_room', 'club_room', 'classroom', 'waypoint', 'other',
              'study_building', 'student_space', 'restaurant', 'cultural', 'sports', 'outdoor', 'study_space')
CLASSIFICATION_FIELDS = ('candidate', 'candidate_reason', 'candidate_source', 'purposes', 'scope',
                         'department', 'room', 'location_status', 'source_date', 'parent_place_id')
# Broad bounding box used to reject accidental overseas/other-campus input.
# This is not a campus-boundary polygon or a claim of access permission.
BOUNDS = {'south': 37.43, 'north': 37.49, 'west': 126.93, 'east': 126.99}
DEFAULT_WEIGHTS = {
    'study': {'quiet': .4, 'uncrowded': .2, 'facility': .3, 'preference': .1},
    'laptop': {'quiet': .2, 'uncrowded': .2, 'facility': .5, 'preference': .1},
    'rest': {'quiet': .2, 'uncrowded': .3, 'facility': .2, 'preference': .3},
}


def campus_map(state):
    """Retained geometry for visualization, distinct from modeled routing edges."""
    source=state.get('metadata',{}).get('source',{})
    return {'buildings':source.get('reference_buildings',[]),
            'paths':source.get('reference_paths',[]),
            'places':[{k:p[k] for k in ('id','name','lat','lng','building_number') if k in p}
                      for p in state['places']],
            'attribution':source.get('attribution','© OpenStreetMap contributors'),
            'source_url':source.get('source_url',''), 'license':'ODbL 1.0'}


def _text(value, label, limit=200):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'{label}: 1~{limit}자의 문자열을 입력하세요.')
    return value.strip()


def _id(value):
    value = _text(value, '장소 ID', 160)
    if not re.fullmatch(r'[A-Za-z0-9_.:/-]+', value) or value.startswith('__campus_'):
        raise ValueError('장소 ID에는 영문·숫자·_ . : / - 만 사용할 수 있습니다.')
    return value


def _url(value):
    value = _text(value, '출처 URL', 3000)
    try:
        parsed = urlsplit(value)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None, 443):
            raise ValueError
    except ValueError:
        raise ValueError('출처는 인증 정보가 없는 HTTPS URL이어야 합니다.') from None
    return value


def _date(value):
    try:
        day = date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError('확인 날짜를 YYYY-MM-DD 형식으로 입력하세요.') from None
    if day > datetime.now(timezone(timedelta(hours=9))).date():
        raise ValueError('확인 날짜는 미래일 수 없습니다.')
    return day.isoformat()


def _coords(lat, lng):
    return (number(lat, '관악 지역 위도', BOUNDS['south'], BOUNDS['north']),
            number(lng, '관악 지역 경도', BOUNDS['west'], BOUNDS['east']))


def _hours(value):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - set(map(str, range(7))):
        raise ValueError('운영 시간은 요일 0~6을 키로 갖는 객체입니다.')
    result = {}
    for day, intervals in value.items():
        if not isinstance(intervals, list) or len(intervals) > 24:
            raise ValueError('요일별 운영 구간은 배열이어야 합니다.')
        parsed = []
        for item in intervals:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                raise ValueError('운영 구간은 [개장, 폐장] 시각입니다.')
            a, b = item
            if clock(a) >= clock(b):
                raise ValueError('폐장 시각은 같은 날 개장 시각보다 늦어야 합니다.')
            parsed.append([a, b])
        parsed.sort(key=lambda x: clock(x[0]))
        if any(clock(a[1]) > clock(b[0]) for a, b in zip(parsed, parsed[1:])):
            raise ValueError('운영 구간은 겹칠 수 없습니다.')
        result[day] = parsed
    return result


def _is_candidate(place):
    return place.get('candidate', place.get('category') not in ('classroom', 'waypoint')) is True


def _classification(payload):
    result = {}
    if 'candidate' in payload:
        if type(payload['candidate']) is not bool:
            raise ValueError('공강 후보 여부는 true 또는 false입니다.')
        result['candidate'] = payload['candidate']
    if 'candidate_reason' in payload:
        result['candidate_reason'] = _text(payload['candidate_reason'], '후보 분류 근거', 3000)
    if 'candidate_source' in payload:
        source = payload['candidate_source']
        if not isinstance(source, dict):
            raise ValueError('후보 분류 출처는 객체입니다.')
        json.dumps(source, allow_nan=False)
        for key in ('url', 'snapshot_url'):
            if key in source:
                _url(source[key])
        result['candidate_source'] = source
    if 'purposes' in payload:
        purposes = payload['purposes']
        if not isinstance(purposes, list) or any(t not in TASKS for t in purposes):
            raise ValueError('후보 이용 목적은 study, laptop, rest의 배열입니다.')
        result['purposes'] = list(dict.fromkeys(purposes))
    if 'scope' in payload:
        if payload['scope'] not in ('building', 'named_space'):
            raise ValueError('후보 범위는 building 또는 named_space입니다.')
        result['scope'] = payload['scope']
    for field, label, limit in (
            ('department', '학과', 200), ('room', '실내 위치', 200),
            ('location_status', '위치 확인 상태', 100), ('source_date', '출처 시점', 100)):
        if field in payload:
            result[field] = _text(payload[field], label, limit)
    if payload.get('parent_place_id') is not None:
        result['parent_place_id'] = _id(payload['parent_place_id'])
    return result


def _place(payload):
    if not isinstance(payload, dict):
        raise ValueError('장소 객체가 필요합니다.')
    result = {'id': _id(payload.get('id') or 'local:' + uuid4().hex),
              'name': _text(payload.get('name'), '장소 이름'),
              'category': payload.get('category', 'other')}
    if result['category'] not in CATEGORIES:
        raise ValueError('지원하지 않는 장소 종류입니다.')
    lat, lng = _coords(payload.get('lat'), payload.get('lng'))
    result.update(lat=lat, lng=lng, source_url=_url(payload.get('source_url')),
                  checked_on=_date(payload.get('checked_on')),
                  hours=_hours(payload.get('hours')))
    accessible = payload.get('accessible')
    if accessible is not None and type(accessible) is not bool:
        raise ValueError('이용 권한은 true, false 또는 null입니다.')
    result['accessible'] = accessible
    for key in ('quiet', 'uncrowded', 'preference'):
        value = payload.get(key)
        result[key] = None if value is None else number(value, key, 0, 1)
    facility = payload.get('facility') or {}
    if not isinstance(facility, dict):
        raise ValueError('작업 적합도는 객체여야 합니다.')
    result['facility'] = {task: None if facility.get(task) is None else number(facility[task], task, 0, 1) for task in TASKS}
    result['source_note'] = payload.get('source_note', '')
    if not isinstance(result['source_note'], str) or len(result['source_note']) > 3000:
        raise ValueError('장소 관찰 메모는 3000자 이내 문자열입니다.')
    for key in ('address', 'geometry_source', 'building_number'):
        if key in payload:
            result[key] = _text(payload[key], key, 500)
    result.update(_classification(payload))
    result.setdefault('candidate', result['category'] not in ('classroom', 'waypoint'))
    return result


def _edge(payload, place_ids, allow_osm=False):
    if not isinstance(payload, dict):
        raise ValueError('도보 경로 객체가 필요합니다.')
    a, b = _id(payload.get('from')), _id(payload.get('to'))
    if a not in place_ids or b not in place_ids or a == b:
        raise ValueError('서로 다른 등록 장소를 경로 양 끝으로 선택하세요.')
    two_way = payload.get('bidirectional', False)
    if type(two_way) is not bool:
        raise ValueError('양방향 여부는 true 또는 false입니다.')
    kind = payload.get('kind', 'verified')
    if kind not in ('verified', 'osm') or kind == 'osm' and not allow_osm:
        raise ValueError('공개 지도 경로는 원본 가져오기로만 등록할 수 있습니다.')
    result = {'from': a, 'to': b, 'kind': kind, 'bidirectional': two_way,
              'source_url': _url(payload.get('source_url')), 'checked_on': _date(payload.get('checked_on'))}
    if kind == 'verified':
        if payload.get('walking_confirmed') is not True:
            raise ValueError('실제로 확인한 도보 경로인지 확인해 주세요.')
        result['minutes'] = number(payload.get('minutes'), '도보 시간', .01, 1440)
        result['walking_confirmed'] = True
    if payload.get('distance_m') is not None or kind == 'osm':
        result['distance_m'] = number(payload.get('distance_m'), '보행로 거리', .01, 100000)
    geometry = payload.get('geometry')
    if geometry is not None or kind == 'osm':
        if not isinstance(geometry, list) or not 2 <= len(geometry) <= 10000:
            raise ValueError('보행로 geometry는 2개 이상의 [위도, 경도] 좌표입니다.')
        result['geometry'] = []
        for point in geometry:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise ValueError('보행로 좌표 형식이 올바르지 않습니다.')
            result['geometry'].append(list(_coords(*point)))
    if 'source_note' in payload:
        result['source_note'] = _text(payload['source_note'], '경로 메모', 3000)
    return result


class CampusStore:
    """Local single-user storage. Opening a connection per operation is thread safe."""
    def __init__(self, path):
        self.path = str(path)
        if self.path == ':memory:':
            raise ValueError('CampusStore에는 영구 SQLite 파일 경로가 필요합니다.')
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS places (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS edges (source TEXT NOT NULL, target TEXT NOT NULL,
                    payload TEXT NOT NULL, PRIMARY KEY(source,target));
                CREATE TABLE IF NOT EXISTS bindings (room TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, payload TEXT NOT NULL);
            ''')

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def overview(self):
        with closing(self._connect()) as db:
            places = [json.loads(r[0]) for r in db.execute('SELECT payload FROM places ORDER BY id')]
            edges = [json.loads(r[0]) for r in db.execute('SELECT payload FROM edges ORDER BY source,target')]
            bindings = [json.loads(r[0]) for r in db.execute('SELECT payload FROM bindings ORDER BY room')]
            metadata = {r[0]: json.loads(r[1]) for r in db.execute('SELECT key,payload FROM metadata')}
        stored = {p['id']: p for p in places}
        candidates_by_id = {}
        for record in metadata.get('candidate_catalog', {}).get('records', []):
            merged = dict(record, **stored.get(record['id'], {}))
            if _is_candidate(merged):
                merged['location_known'] = record['id'] in stored
                candidates_by_id[record['id']] = merged
        for p in places:
            if _is_candidate(p):
                candidates_by_id[p['id']] = dict(candidates_by_id.get(p['id'], {}), **p, location_known=True)
        candidates = list(candidates_by_id.values())
        located = [p for p in candidates if p['id'] in stored]
        return {'places': places, 'edges': edges, 'bindings': bindings, 'metadata': metadata,
                'candidates': candidates,
                'stats': {'places': len(places), 'edges': len(edges), 'bindings': len(bindings),
                          'candidate_count': len(candidates), 'candidate_located_count': len(located),
                          'scored_candidates': sum(any(not self._missing(p, t) for t in TASKS) for p in located),
                          'ready_places': sum(not self._missing(p) for p in located)},
                'bounds': BOUNDS, 'default_weights': DEFAULT_WEIGHTS,
                'notice': '공강 후보는 장소 종류와 출처로 분류합니다. 운영시간·이용권한은 기본 추천에서 반영하지 않으며, 점수와 보행 경로 입력 여부는 후보 포함 여부와 별개입니다.'}

    def candidate_catalog(self):
        state = self.overview()
        return {'metadata': state['metadata'].get('candidate_catalog', {}).get('metadata', {}),
                'records': state['candidates'], 'stats': state['stats']}

    def apply_candidate_catalog(self, catalog):
        """Refresh only source-derived classifications, retaining local observations."""
        if not isinstance(catalog, dict) or not isinstance(catalog.get('records'), list):
            raise ValueError('records 배열을 포함한 후보 목록이 필요합니다.')
        records = []
        seen = set()
        for raw in catalog['records']:
            if not isinstance(raw, dict):
                raise ValueError('후보 레코드는 객체입니다.')
            row = dict(raw)
            row['id'] = _id(row.get('id'))
            row['name'] = _text(row.get('name'), '후보 이름')
            if row['id'] in seen:
                raise ValueError('후보 ID가 중복되었습니다.')
            seen.add(row['id'])
            if row.get('category') not in CATEGORIES:
                raise ValueError('후보 종류가 올바르지 않습니다.')
            if type(row.get('location_known')) is not bool:
                raise ValueError('후보 위치 여부는 true 또는 false입니다.')
            if row['location_known']:
                _coords(row.get('lat'), row.get('lng'))
            if row.get('parent_place_id') is not None:
                _id(row['parent_place_id'])
            row.update(_classification(row))
            if 'candidate' not in row:
                raise ValueError('후보 여부를 명시하세요.')
            records.append(row)
        normalized = dict(catalog, records=records)
        serialized = json.dumps(normalized, ensure_ascii=False, allow_nan=False)
        changed = 0
        with closing(self._connect()) as db, db:
            for record in records:
                current = db.execute('SELECT payload FROM places WHERE id=?', (record['id'],)).fetchone()
                if current is None:
                    continue
                place = json.loads(current[0])
                place['category'] = record['category']
                for key in CLASSIFICATION_FIELDS:
                    if key in record:
                        place[key] = record[key]
                db.execute('UPDATE places SET payload=? WHERE id=?',
                           (json.dumps(place, ensure_ascii=False, allow_nan=False), record['id']))
                changed += 1
            db.execute('INSERT OR REPLACE INTO metadata VALUES (?,?)', ('candidate_catalog', serialized))
        return {'classified_places': changed, 'catalog_records': len(records),
                'candidate_count': sum(r['candidate'] for r in records)}

    def save_place(self, payload):
        if not isinstance(payload, dict):
            raise ValueError('장소 객체가 필요합니다.')
        with closing(self._connect()) as db, db:
            merged = dict(payload)
            if isinstance(payload.get('id'), str):
                row = db.execute('SELECT payload FROM places WHERE id=?', (payload['id'],)).fetchone()
                if row:
                    current = json.loads(row[0])
                    for key in CLASSIFICATION_FIELDS:
                        if key not in merged and key in current:
                            merged[key] = current[key]
            place = _place(merged)
            db.execute('INSERT INTO places VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',
                       (place['id'], json.dumps(place, ensure_ascii=False, allow_nan=False)))
        return place

    def save_edge(self, payload):
        with closing(self._connect()) as db, db:
            ids = {r[0] for r in db.execute('SELECT id FROM places')}
            edge = _edge(payload, ids)
            # Store directed records. Updating one direction never overwrites the other.
            self._put_edge(db, edge, replace=True)
        return edge

    @staticmethod
    def _put_edge(db, edge, replace=False):
        pairs = [(edge['from'], edge['to'], edge)]
        if edge['bidirectional']:
            reverse = dict(edge, **{'from': edge['to'], 'to': edge['from']})
            if 'geometry' in reverse:
                reverse['geometry'] = reverse['geometry'][::-1]
            pairs.append((edge['to'], edge['from'], reverse))
        for a, b, e in pairs:
            stored = dict(e, bidirectional=False)
            sql = 'INSERT OR REPLACE' if replace else 'INSERT OR IGNORE'
            db.execute(sql + ' INTO edges VALUES (?,?,?)', (a, b, json.dumps(stored, ensure_ascii=False, allow_nan=False)))

    def save_binding(self, payload):
        if not isinstance(payload, dict):
            raise ValueError('강의실 연결 객체가 필요합니다.')
        binding = {'room': _text(payload.get('room'), '시간표 강의실', 160),
                   'place_id': _id(payload.get('place_id')),
                   'indoor_minutes': number(payload.get('indoor_minutes', 0), '실내 이동 시간', 0, 120)}
        with closing(self._connect()) as db, db:
            if not db.execute('SELECT 1 FROM places WHERE id=?', (binding['place_id'],)).fetchone():
                raise ValueError('강의실을 연결할 장소를 먼저 저장하세요.')
            db.execute('INSERT INTO bindings VALUES (?,?) ON CONFLICT(room) DO UPDATE SET payload=excluded.payload',
                       (binding['room'], json.dumps(binding, ensure_ascii=False, allow_nan=False)))
        return binding

    def import_bundle(self, bundle):
        """Import source-reviewed map nodes/ways atomically; preserve user edits."""
        if not isinstance(bundle, dict) or not isinstance(bundle.get('places'), list) or not isinstance(bundle.get('edges'), list):
            raise ValueError('places와 edges 배열이 있는 지도 묶음이 필요합니다.')
        places = [_place(p) for p in bundle['places']]
        if len({p['id'] for p in places}) != len(places):
            raise ValueError('가져온 장소 ID가 중복되었습니다.')
        with closing(self._connect()) as db, db:
            ids = {r[0] for r in db.execute('SELECT id FROM places')} | {p['id'] for p in places}
            edges = [_edge(e, ids, allow_osm=True) for e in bundle['edges']]
            before = db.total_changes
            for p in places:
                db.execute('INSERT OR IGNORE INTO places VALUES (?,?)', (p['id'], json.dumps(p, ensure_ascii=False, allow_nan=False)))
            for e in edges:
                self._put_edge(db, e)
            inserted = db.total_changes - before
            metadata = bundle.get('metadata', {})
            if not isinstance(metadata, dict):
                raise ValueError('지도 출처 metadata는 객체여야 합니다.')
            # Metadata describes the imported snapshot, not proof of live verification.
            db.execute('INSERT OR REPLACE INTO metadata VALUES (?,?)', ('source', json.dumps(metadata, ensure_ascii=False, allow_nan=False)))
        return {'inserted_records': inserted, 'places_in_bundle': len(places), 'edges_in_bundle': len(edges)}

    def import_snapshot(self, payload):
        return self.import_bundle(payload)

    def export_snapshot(self):
        state = self.overview()
        return dict(schema='gap-campus', version=1, **{key: state[key] for key in ('places', 'edges', 'bindings', 'metadata')})

    def restore_snapshot(self, payload):
        """Merge a backup or normalized map bundle; never discard existing data."""
        if not isinstance(payload, dict):
            raise ValueError('가져올 지도 자료가 객체가 아닙니다.')
        if 'schema' not in payload:
            return self.import_bundle(payload)
        if payload.get('schema') != 'gap-campus' or payload.get('version') != 1:
            raise ValueError('지원하지 않는 캠퍼스 백업 형식입니다.')
        if any(not isinstance(payload.get(key), list) for key in ('places', 'edges', 'bindings')):
            raise ValueError('백업에는 places, edges, bindings 배열이 필요합니다.')
        places = [_place(p) for p in payload['places']]
        if len({p['id'] for p in places}) != len(places):
            raise ValueError('백업 장소 ID가 중복되었습니다.')
        metadata = payload.get('metadata', {})
        if not isinstance(metadata, dict):
            raise ValueError('백업 metadata는 객체여야 합니다.')
        with closing(self._connect()) as db, db:
            ids = {r[0] for r in db.execute('SELECT id FROM places')} | {p['id'] for p in places}
            edges = [_edge(e, ids, allow_osm=True) for e in payload['edges']]
            bindings = []
            for item in payload['bindings']:
                if not isinstance(item, dict):
                    raise ValueError('잘못된 강의실 연결입니다.')
                b = {'room': _text(item.get('room'), '시간표 강의실', 160),
                     'place_id': _id(item.get('place_id')),
                     'indoor_minutes': number(item.get('indoor_minutes', 0), '실내 이동 시간', 0, 120)}
                if b['place_id'] not in ids:
                    raise ValueError('백업 강의실 연결의 장소를 찾지 못했습니다.')
                bindings.append(b)
            before = db.total_changes
            for p in places:
                db.execute('INSERT OR IGNORE INTO places VALUES (?,?)', (p['id'], json.dumps(p, ensure_ascii=False, allow_nan=False)))
            for e in edges:
                self._put_edge(db, e)
            for b in bindings:
                db.execute('INSERT OR IGNORE INTO bindings VALUES (?,?)', (b['room'], json.dumps(b, ensure_ascii=False, allow_nan=False)))
            for key, value in metadata.items():
                db.execute('INSERT OR IGNORE INTO metadata VALUES (?,?)', (key, json.dumps(value, ensure_ascii=False, allow_nan=False)))
            inserted = db.total_changes - before
        return {'inserted_records': inserted, 'existing_records_preserved': True}

    @staticmethod
    def _missing(place, task=None, weekday=None, respect_availability=False):
        missing = []
        if respect_availability and place['accessible'] is not True:
            missing.append('이용 권한 미확인' if place['accessible'] is None else '이용 권한 없음')
        if respect_availability and (place['hours'] is None or weekday is not None and str(weekday) not in place['hours']):
            missing.append('운영 시간 미확인')
        if any(place[k] is None for k in ('quiet', 'uncrowded', 'preference')) or any(place['facility'][t] is None for t in ([task] if task else TASKS)):
            missing.append('목적별 장소 평가 미입력')
        if not place['source_note'].strip():
            missing.append('장소 평가 출처·관찰 메모 미입력')
        return missing

    def recommend_gap(self, payload):
        if isinstance(payload, dict) and payload.get('mode') == 'automatic':
            from campus_auto import recommend_automatic
            return recommend_automatic(self, payload)
        if not isinstance(payload, dict):
            raise ValueError('공강 요청 객체가 필요합니다.')
        q = {key: payload.get(key) for key in ('start', 'end', 'weekday', 'start_time', 'end_time', 'task', 'buffer', 'min_activity')}
        _text(q['start'], '직전 강의실', 160); _text(q['end'], '다음 강의실', 160)
        if type(q['weekday']) is not int or not 0 <= q['weekday'] <= 6:
            raise ValueError('요일은 0(월)~6(일) 정수입니다.')
        if q['task'] not in TASKS:
            raise ValueError('목적은 study, laptop, rest 중 하나입니다.')
        begin, end = clock(q['start_time']), clock(q['end_time'])
        if begin >= end:
            raise ValueError('공강 종료는 같은 날 시작 시각보다 늦어야 합니다.')
        number(q['buffer'], '수업 준비 시간', 0, 1440)
        number(q['min_activity'], '최소 활동 시간', .01, 1440)
        speed = number(payload.get('speed_m_per_min', 70), '추정 보행 속도(m/분)', 10, 200)
        weights = payload.get('weights', DEFAULT_WEIGHTS[q['task']])
        if not isinstance(weights, dict) or set(weights) != set(FEATURES):
            raise ValueError('중요도는 quiet, uncrowded, facility, preference 네 항목입니다.')
        for key, val in weights.items():
            number(val, key, 0, 100)
        if sum(weights.values()) <= 0:
            raise ValueError('목적 중요도의 합은 양수여야 합니다.')
        selected = payload.get('place_ids')
        if selected is not None and (not isinstance(selected, list) or any(not isinstance(p, str) for p in selected)):
            raise ValueError('후보 장소 ID는 배열입니다.')
        respect_availability = payload.get('respect_availability', False)
        if type(respect_availability) is not bool:
            raise ValueError('운영시간·권한 반영 여부는 true 또는 false입니다.')
        state = self.overview()
        places = {p['id']: p for p in state['places']}
        candidate_records = {p['id']: p for p in state['candidates']}
        bindings = {p['room']: p for p in state['bindings']}
        resolved = {}
        missing_bindings = []
        for key in ('start', 'end'):
            room = q[key]
            if room in bindings:
                resolved[key] = bindings[room]
            elif room in places:
                resolved[key] = {'place_id': room, 'indoor_minutes': 0}
            else:
                missing_bindings.append(room)
        assumptions = [
            '등록된 실제 보행 간선에서 다익스트라 최단 경로를 계산합니다. 직선 거리는 보행로로 사용하지 않습니다.',
            '추천 점수 = 연속 활동 가능 시간 × 사용자가 입력한 목적 적합도 가중평균입니다.',
            f'공개 지도 보행로의 시간은 거리 ÷ {speed:g}m/분의 추정값입니다. 경사·신호·혼잡은 반영하지 않습니다.',
            '운영시간·이용권한을 반영합니다.' if respect_availability else '운영시간·이용권한 미반영: 공강 시간 전체를 이용 가능한 것으로 계산합니다. 저장된 실제 정보는 변경하지 않습니다.',
        ]
        if selected is not None and any(pid not in places and pid not in candidate_records for pid in selected):
            raise ValueError('등록되지 않은 후보 장소입니다.')
        if missing_bindings:
            return {'request': q, 'ranked_plans': [], 'rejected': [], 'missing_bindings': list(dict.fromkeys(missing_bindings)),
                    'direct_trip': None, 'assumptions': assumptions, 'weights': weights,
                    'respect_availability': respect_availability, 'candidate_count': len(candidate_records)}
        edges = [dict(e, minutes=e['distance_m'] / speed if e['kind'] == 'osm' else e['minutes']) for e in state['edges']]
        # Explicit virtual endpoint connectors account for classroom-to-entrance time.
        nodes = list(places) + ['__campus_start', '__campus_end']
        edges.extend([
            {'from': '__campus_start', 'to': resolved['start']['place_id'], 'minutes': resolved['start']['indoor_minutes'], 'bidirectional': False},
            {'from': resolved['end']['place_id'], 'to': '__campus_end', 'minutes': resolved['end']['indoor_minutes'], 'bidirectional': False},
        ])
        candidates = []
        rejected = [{'place': r['name'], 'place_id': r['id'], 'reason': '도보 계산용 위치 미연결'}
                    for r in candidate_records.values() if r['id'] not in places and (selected is None or r['id'] in selected)]
        for p in places.values():
            if not _is_candidate(p) or selected is not None and p['id'] not in selected:
                continue
            missing = self._missing(p, q['task'], q['weekday'], respect_availability)
            if missing:
                rejected.append({'place': p['name'], 'place_id': p['id'], 'reason': ' · '.join(missing)})
                continue
            candidates.append(dict(p, node=p['id'], restaurant=False,
                                   accessible=p['accessible'] if respect_availability else True,
                                   hours=p['hours'] if respect_availability else {str(q['weekday']): [['00:00', '24:00']]},
                                   facility={t: p['facility'][t] if p['facility'][t] is not None else 0 for t in TASKS}))
        data = {'nodes': nodes, 'edges': edges, 'places': candidates,
                'weights': {t: weights for t in TASKS},
                'request': dict(q, start='__campus_start', end='__campus_end', meal_required=False, meal_minutes=0)}
        result = recommend(data)
        dist, parent = dijkstra(graph_of(data), '__campus_start')
        direct_minutes = dist['__campus_end']
        direct_ids = path_to(parent, '__campus_start', '__campus_end')
        edge_map = {(e['from'], e['to']): e for e in edges}
        direct = None if not math.isfinite(direct_minutes) else {
            'minutes': direct_minutes, 'arrival': begin + direct_minutes,
            'available_minutes': end - begin - q['buffer'],
            'feasible': begin + direct_minutes <= end - q['buffer'],
            'estimated': any(edge_map[(a,b)].get('kind') == 'osm' for a,b in zip(direct_ids, direct_ids[1:])),
            'indoor_minutes': resolved['start']['indoor_minutes'] + resolved['end']['indoor_minutes'],
            'path': [places[n]['name'] for n in direct_ids if n in places]}
        for plan in result['ranked_plans']:
            pid = plan['place']
            plan['place_id'], plan['place'] = pid, places[pid]['name']
            plan['category'] = places[pid]['category']
            plan['outbound_minutes'] = plan['walk_minutes'] - plan['inbound_minutes']
            plan['travel_minutes'] = plan['walk_minutes']
            plan['indoor_minutes'] = resolved['start']['indoor_minutes'] + resolved['end']['indoor_minutes']
            plan['outdoor_walk_minutes'] = plan['travel_minutes'] - plan['indoor_minutes']
            plan['route_sources'] = []
            plan['path_coordinates'] = {}
            plan['estimated'] = False
            for side in ('inbound', 'outbound'):
                ids = plan[side + '_path']
                coords = []
                for a, b in zip(ids, ids[1:]):
                    edge = edge_map[(a, b)]
                    if a not in places or b not in places:
                        continue
                    plan['estimated'] |= edge['kind'] == 'osm'
                    plan['route_sources'].append(dict(edge, from_name=places[a]['name'], to_name=places[b]['name']))
                    # Verified routes without geometry remain schematic links only.
                    if 'geometry' in edge:
                        coords.append(edge['geometry'])
                plan['path_coordinates'][side] = coords
                plan[side + '_node_ids'] = [n for n in ids if n in places]
                plan[side + '_path'] = [places[n]['name'] for n in ids if n in places]
            plan['explanation'] = f"활동 {plan['activity_minutes']:.1f}분 × 목적 적합도 {plan['quality']:.3f} = {plan['score']:.2f}점"
        for item in result['rejected']:
            item['place_id'] = item['place']
            item['place'] = places[item['place']]['name']
        result.update(request=q, rejected=rejected + result['rejected'], missing_bindings=[],
                      direct_trip=direct, assumptions=assumptions, weights=weights, respect_availability=respect_availability,
                      candidate_count=len(candidate_records))
        return result
