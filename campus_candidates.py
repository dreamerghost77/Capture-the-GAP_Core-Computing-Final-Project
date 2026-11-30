"""출처 스냅샷의 모든 시설을 검토해 공강 후보 목록과 제외 근거를 재현한다.

운영 시간·이용 권한은 후보 선정 조건이 아니다. 후보 선정은 실제 영업 여부,
현재 좌석, 출입 허가, 시설 적합도 점수를 확정하지 않는다.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import re

from import_campus_snapshot import (DEFAULT_INPUT, SOURCE_COMMIT, SOURCE_PAGE,
                                    SOURCE_SHA256, convert)
from import_campus_osm import atomic_write

ROOT = Path(__file__).parent
OUTPUT = ROOT / 'data/campus_sources/gwanak_candidates.json'
STUDENT_ROOMS = ROOT / 'data/campus_sources/student_rooms.json'
CATEGORIES = {
    'library': '도서관', 'study_building': '학습 건물', 'study_space': '학습·작업 공간',
    'student_space': '학생·교류 공간', 'department_room': '과방', 'restaurant': '식당', 'cafe': '카페',
    'cultural': '문화·전시 공간', 'sports': '체육 공간', 'outdoor': '야외 공간',
    'other': '용도 확인 필요'}
SOURCE_FILES = {
    'data/drafts/shared.json': '9e728469d0882a09a6805f4245e11557ba1596b46e82716f8ac038595dd3fc0c',
    'data/drafts/gece-spaces.json': 'b474ded3d21e89c0269ba7d5e275d22977790ed88e566de09f6b5e02161831fe'}


def classify_building(name):
    """명시된 시설 용도에 근거한 후보 분류. 권한/운영시간 값을 받지 않는다."""
    if '도서관' in name:
        return True, 'library', ['study', 'laptop', 'rest'], '자료의 도서관 명칭을 근거로 학습·독서 후보에 포함'
    if '학술정보관' in name or '학술문화관' in name or '교육정보관' in name:
        return True, 'study_building', ['study', 'laptop'], '학술·정보 시설 명칭을 근거로 건물 단위 학습 후보에 포함; 개별 열람실 존재는 별도 근거 필요'
    if '식당' in name:
        return True, 'restaurant', ['rest'], '명시된 식당 시설을 식사·짧은 휴식 후보에 포함'
    if '카페' in name:
        return True, 'cafe', ['study', 'laptop', 'rest'], '자료에 명시된 카페를 후보에 포함'
    if any(k in name for k in ('학생회관', '학생문예관', '동원생활관', '글로벌사회공헌센터')):
        return True, 'student_space', ['study', 'laptop', 'rest'], '학생 생활·교류 시설의 건물 단위 후보; 내부 과방·동아리방을 개별 시설로 추정하지 않음'
    if any(k in name for k in ('박물관', '미술관', '문화관', '컨벤션센터', '국제회의동')):
        return True, 'cultural', ['rest'], '문화·전시·행사 시설 명칭을 근거로 문화활동 후보에 포함'
    if any(k in name for k in ('체육', '스포츠', '종합운동장')):
        return True, 'sports', ['rest'], '명시된 체육 시설을 신체활동·휴식 후보에 포함; 본부석을 전체 운동장 좌표로 바꾸지 않음'
    if '풍산마당' in name:
        return True, 'outdoor', ['rest'], '명시된 야외 마당을 휴식·문화활동 후보에 포함'
    if '야외조각실습장' in name:
        return True, 'outdoor', ['rest'], '명시된 야외 조각 실습 공간을 야외 예술활동 후보로 포함; 일반 실내 학습·노트북 시설을 뜻하지 않음'
    if any(k in name for k in ('병원', '어린이집')):
        return False, 'other', [], '진료·보육 목적 시설로 일반 공강 학습·휴식 용도 근거 없음'
    if any(k in name for k in ('기숙사', '아파트', '공관', '게스트하우스', 'BK국제관', '호암동관', '호암서관')):
        return False, 'other', [], '주거·숙박 목적 시설로 명시된 공강 활동 공간 근거 없음'
    if any(k in name for k in ('저장', '보관', '창고', '변전소', '파워플랜트', '정비고', '저류조', '차고지', '구조대')):
        return False, 'other', [], '설비·보관·정비·비상 대응 시설로 공강 활동 목적과 맞지 않음'
    if any(k in name for k in ('강의', '교육관', '교육연구동')):
        return True, 'study_building', ['study', 'laptop'], '명칭에 교육·강의 기능이 명시된 혼합 건물의 잠재 학습 후보; 개별 빈 강의실·휴게실은 미확인'
    if any(k in name for k in ('연구소', '연구원', '연구동', '실험동', '관측소', '천문대', '가속기', '공동기기원', '자원관리원', '연구공원', 'R&D', '신약개발')):
        return False, 'other', [], '연구·실험 시설만 확인되어 일반 학습·휴식 공간으로 판단할 근거가 부족함'
    if any(k in name for k in ('연결동', '군사교육단', '행정관', '교수회관', '대학신문', '정보화본부', '환경안전원')):
        return False, 'other', [], '통로·행정·특정 업무 목적만 확인되어 별도 공강 활동 장소 근거가 없음'
    if name == '건물명 확인 필요' or re.fullmatch(r'(?:[A-I]|\d+[A-D]?(?:동)?)', name):
        return False, 'other', [], '번호·도형만 있고 시설 용도를 확인할 명칭이 없어 후보 판단 보류'
    if any(k in name for k in ('공학관', '강의', '인문관', '사범관', '자연과학', '약학관', '법학관', '경영관', '사회과학관', '대학', '대학원', '과학교육관', '교육센터', '교육협력센터', '교육원', '교육관', '어학관', '예술관', '실습', '물리관', '경제관', '엔지니어하우스')):
        return True, 'study_building', ['study', 'laptop'], '교육·강의 건물 단위의 잠재 학습 후보; 빈 강의실·휴게실·과방의 실제 존재나 사용 가능 여부를 뜻하지 않음'
    return False, 'other', [], '명칭만으로 일반 공강 활동 용도를 확인하기 어려워 후보 판단 보류'


def load_named_sources(source_root=None):
    """Pinned repository에서 최소 명명 시설 사실만 추출한다."""
    rows = []
    for filename, expected in SOURCE_FILES.items():
        path = (Path(source_root) / filename if source_root is not None else
                ROOT / 'data/campus_sources' / ('snu_ieum_' + Path(filename).name))
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f'추가 시설 원본 해시 불일치: {filename}')
        payload = json.loads(raw)
        sources = {s['id']: s for s in payload['sources']}
        for record in payload['resources']:
            if record.get('kind') != 'space':
                continue
            evidence = record['summary'].split('. ')[0].rstrip('.')
            if '장비 설치 안내' in evidence:
                evidence = '공식 장비 설치실로 명시됨; 일반 공강 이용 목적 근거 없음'
            evidence_sources = [{'id': sid, 'url': sources[sid]['url']} for sid in record['sourceIds']]
            rows.append({'source_record_id': record['id'], 'name': record['name'],
                         'evidence': evidence, 'source_file': filename,
                         'source_url': evidence_sources[0]['url'],
                         'evidence_sources': evidence_sources,
                         'checked_on': record['lastVerifiedAt'][:10]})
    return rows


def named_record(row):
    name, rid = row['name'], row['source_record_id']
    candidate = not ('장비 설치실' in name or rid.startswith('space-irf-'))
    category = 'study_space' if candidate else 'other'
    purposes = ['study', 'laptop'] if candidate else []
    if any(k in name for k in ('강당', '스튜디오', 'STUDIO', '창작소')):
        category, purposes = 'cultural', ['laptop', 'rest']
    # Direct source identities link to known buildings; no indoor coordinates invented.
    parent = 'snapshot:snu-44-1' if rid.startswith('space-sinyang-') else (
        'snapshot:snu-310' if rid.startswith('space-engineer-') else (
            'snapshot:snu-38' if rid.startswith('space-gece-') else None))
    return {'id': 'candidate:' + rid, 'name': name, 'candidate': candidate,
            'category': category, 'purposes': purposes, 'scope': 'named_space',
            'activity_tags': (['printing'] if '출력실' in name else ['media_creation']
                              if any(k in name for k in ('스튜디오', 'STUDIO', '창작소')) else
                              ['culture', 'event'] if '강당' in name else ['study', 'work']) if candidate else [],
            'location_known': False, 'parent_place_id': parent,
            'candidate_reason': ('공식 시설 안내에 명시된 학습·작업·문화 공간을 후보에 포함; 운영시간·예약·권한은 선정 조건에서 제외'
                                 if candidate else '연구장비 설치 호실로 명시되어 일반 공강 활동 목적 근거가 없음'),
            'source_url': row['source_url'], 'checked_on': row['checked_on'],
            'candidate_source': {'url': row['source_url'],
                'snapshot_url': f"https://github.com/sesepark/snu-ieum/blob/{SOURCE_COMMIT}/{row['source_file']}",
                'evidence': row['evidence'], 'source_record_id': rid,
                'evidence_sources': row['evidence_sources']}}


def load_student_room_sources(path=STUDENT_ROOMS):
    """Load curated room facts only after verifying the retained public source bytes."""
    path = Path(path)
    data = json.loads(path.read_text(encoding='utf-8'))
    verified = set()
    for source in data['source_files']:
        saved = (path.parent / source['saved_path']).resolve()
        if not saved.is_relative_to(path.parent.resolve()):
            raise ValueError('학생 공간 원본 경로가 자료 폴더 밖을 가리킵니다.')
        if hashlib.sha256(saved.read_bytes()).hexdigest() != source['sha256']:
            raise ValueError(f"학생 공간 원본 해시 불일치: {source['saved_path']}")
        verified.add(source['saved_path'])
    for row in data['records']:
        if row['category'] not in ('department_room', 'student_space'):
            raise ValueError('학생 공간의 실제 용도를 명시해야 합니다.')
        if not row.get('building_number') or not row.get('room') or not row.get('source_date'):
            raise ValueError('학생 공간의 건물·호실·자료 시점이 필요합니다.')
        if not row.get('evidence_sources') or any(e['saved_path'] not in verified or not e.get('quote')
                                               for e in row['evidence_sources']):
            raise ValueError('검증한 원본과 위치 인용이 필요합니다.')
    return data['records']


def student_room_record(row):
    return {**row, 'candidate': True, 'scope': 'named_space', 'location_known': False,
            'purposes': ['study', 'laptop', 'rest'], 'activity_tags': ['study', 'work', 'social'],
            'checked_on': row['source_date'],
            'candidate_source': {'url': row['source_url'], 'snapshot_url': row['source_url'],
                                 'source_record_id': row['id'],
                                 'evidence': ' / '.join(e['quote'] for e in row['evidence_sources']),
                                 'evidence_sources': row['evidence_sources']}}


def build_catalog(raw, named_sources=(), student_rooms=None):
    student_rooms = load_student_room_sources() if student_rooms is None else student_rooms
    snapshot = convert(raw)
    original = json.loads(raw)
    records = []
    for building, place in zip(original['buildings'], snapshot['places']):
        included, category, purposes, reason = classify_building(place['name'])
        records.append({**{k: place[k] for k in ('id', 'name', 'lat', 'lng', 'source_url', 'checked_on', 'geometry_source')},
                        **({'building_number': place['building_number']} if 'building_number' in place else {}),
                        'candidate': included, 'category': category, 'candidate_reason': reason,
                        'scope': 'building', 'location_known': True, 'purposes': purposes,
                        'activity_tags': ((['art_practice'] if '야외조각실습장' in place['name'] else
                                          {'restaurant': ['meal'], 'cultural': ['culture'],
                                           'sports': ['exercise'], 'outdoor': ['rest'],
                                           'student_space': ['rest', 'social']}.get(category, ['study', 'work']))
                                          if included else []),
                        'candidate_source': {'url': place['source_url'], 'snapshot_url': SOURCE_PAGE,
                            'source_record_id': building['id'], 'evidence': f"원본 건물 명칭: {building['name']}",
                            'identity_status': building['matchStatus']}})
    records.extend(named_record(row) for row in named_sources)
    by_id = {r['id']: r for r in records}
    for room in student_rooms:
        parent = by_id.get(room.get('parent_place_id'))
        if parent is None or parent.get('building_number') != room['building_number']:
            raise ValueError(f"학생 공간의 소속 건물 연결을 확인하세요: {room['name']}")
        records.append(student_room_record(room))
    if len({r['id'] for r in records}) != len(records):
        raise ValueError('시설 ID가 중복되었습니다.')
    included = [r for r in records if r['candidate']]
    return {'schema_version': 1, 'records': records, 'metadata': {
        'source_url': SOURCE_PAGE, 'source_commit': SOURCE_COMMIT, 'raw_sha256': SOURCE_SHA256,
        'additional_source_sha256': SOURCE_FILES, 'named_source_records': list(named_sources),
        'category_labels': CATEGORIES, 'availability_policy': 'ignore_hours_and_access',
        'scope': f'공개 스냅샷의 건물 284개 및 공식시설 사실 {len(named_sources)}개, 학생 공간 문서 기록 {len(student_rooms)}개 검토; 학교 전체 시설 전수조사 아님',
        'counts': {'reviewed': len(records), 'reviewed_buildings': len(original['buildings']),
                   'reviewed_named_spaces': len(named_sources) + len(student_rooms),
                   'reviewed_student_rooms': len(student_rooms), 'included': len(included),
                   'excluded': len(records) - len(included),
                   'located_candidates': sum(r['location_known'] for r in included),
                   'unlocated_candidates': sum(not r['location_known'] for r in included)},
        'category_counts': dict(sorted(Counter(r['category'] for r in included).items())),
        'missing_categories': ['음료 카페 명칭', '대부분 학과의 과방 위치', '동아리별 동아리방'],
        'department_room_coverage': {'documented': sum(r['category'] == 'department_room' for r in student_rooms),
                                     'all_departments_covered': False, 'current_locations_verified': False},
        'notice': '후보 목록은 추천 순위가 아닙니다. 운영 시간·권한으로 후보를 제외하지 않았습니다. '
                  '건물 단위 후보는 실제 세부 휴게실이나 빈 강의실을 확정하지 않습니다. '
                  '좌표 없는 실내 시설은 건물 평균점을 복사하지 않았습니다. '
                  '인터넷카페는 음료 카페로 분류하지 않습니다. '
                  '과방은 자료 시점을 표시하며 과거 문서의 기재 위치를 현재 위치 확인으로 간주하지 않습니다. '
                  '학생자치공간의 학과별 배정이 미확인인 경우 특정 학과 과방으로 분류하지 않습니다.'}}


def write_outputs(catalog, output=OUTPUT):
    output = Path(output)
    atomic_write(output, json.dumps(catalog, ensure_ascii=False, indent=2).encode())
    text = io.StringIO(newline='')
    fields = ['id', 'name', 'candidate', 'category', 'scope', 'location_known', 'parent_place_id',
              'building_number', 'department', 'room', 'location_status', 'source_date',
              'lat', 'lng', 'geometry_source', 'purposes', 'activity_tags',
              'candidate_reason', 'source_url', 'snapshot_url', 'evidence']
    writer = csv.DictWriter(text, fieldnames=fields)
    writer.writeheader()
    selected_text = io.StringIO(newline='')
    selected_writer = csv.DictWriter(selected_text, fieldnames=fields)
    selected_writer.writeheader()
    for row in catalog['records']:
        csv_row = {key: row.get(key, '') for key in fields}
        csv_row['purposes'] = ', '.join(row['purposes'])
        csv_row['activity_tags'] = ', '.join(row.get('activity_tags', []))
        csv_row['snapshot_url'] = row['candidate_source']['snapshot_url']
        csv_row['evidence'] = row['candidate_source']['evidence']
        writer.writerow(csv_row)
        if row['candidate']:
            selected_writer.writerow(csv_row)
    atomic_write(output.with_suffix('.csv'), text.getvalue().encode('utf-8-sig'))
    atomic_write(output.with_name(output.stem + '_selected.csv'), selected_text.getvalue().encode('utf-8-sig'))
    counts = catalog['metadata']['counts']
    md = ['# 관악캠퍼스 공강 후보 추출 기록', '',
          f"검토 {counts['reviewed']}건 중 후보 {counts['included']}건, 제외·보류 {counts['excluded']}건.", '',
          catalog['metadata']['scope'], '', catalog['metadata']['notice'], '',
          '모든 검토 기록을 JSON/CSV에 남겼으며, 제외된 항목에도 이유와 출처가 있습니다.', '',
          '| 종류 | 후보 수 |', '|---|---:|']
    md.extend(f"| {CATEGORIES[k]} | {v} |" for k, v in catalog['metadata']['category_counts'].items())
    md.extend(['', '재생성: `python campus_candidates.py` (저장된 최소 시설 사실과 고정 원본 사용).',
               '원본 저장소 재대조: `python campus_candidates.py --source-root /path/to/snu-ieum`.', '',
               '실제 세부 공간에는 신양학술정보관 정보화 열람실·PC실습실·자유열람실·그룹스터디실, '
               '엔지니어하우스 강의실, 글로벌공학교육센터의 세미나실·스튜디오 등이 포함됩니다. '
               '건물과 세부 공간은 계층적으로 겹치므로 후보 수는 서로 독립적인 시설 총수가 아닙니다.', '',
               '© OpenStreetMap contributors · ODbL-1.0 (건물 지리정보). '
               '서울대학교 공식 시설 최소 사실과 SNU Ieum 공개 스냅샷 출처는 항목별로 보존했습니다.'])
    md.extend(['', '## 포함 후보 전체 목록', '',
               f"아래 {counts['included']}건이 현재 후보입니다. 이름을 누르면 해당 시설 사실의 출처를 확인할 수 있습니다. "
               '건물번호가 원본에서 확인되지 않은 경우 빈 번호를 추정해 채우지 않았습니다. '
               '세부 공간의 모건물 번호는 부모 건물과의 연결이며 실내 좌표를 의미하지 않습니다.', '',
               f"후보만 담은 CSV: [{output.stem}_selected.csv]({output.stem}_selected.csv). "
               f"제외·보류 사유를 포함한 전체 감사 CSV: [{output.stem}.csv]({output.stem}.csv)."])
    by_id = {row['id']: row for row in catalog['records']}
    purpose_labels = {'study': '집중 공부', 'laptop': '노트북 작업', 'rest': '휴식'}
    activity_labels = {'printing': '출력 작업', 'media_creation': '미디어 제작',
                       'art_practice': '야외 조각 활동', 'meal': '식사',
                       'culture': '문화·전시', 'exercise': '신체활동', 'event': '행사',
                       'social': '교류'}
    def md_cell(value):
        return str(value).replace('|', '\\|').replace('\n', ' ')
    for category in CATEGORIES:
        group = sorted((row for row in catalog['records']
                        if row['candidate'] and row['category'] == category), key=lambda row: row['name'])
        if not group:
            continue
        md.extend(['', f"### {CATEGORIES[category]} ({len(group)}건)", '',
                   '| 시설 이름 | 건물·호실 | 범위 | 후보 이용 목적·자료 시점 |', '|---|---|---|---|'])
        for row in group:
            parent = by_id.get(row.get('parent_place_id'), {})
            number = row.get('building_number')
            if not number and parent.get('building_number'):
                number = parent['building_number'] + ' (모건물)'
            number = number or '미확인'
            if row.get('room'):
                number += f"동 {row['room']}호"
            purposes = ' · '.join(purpose_labels[p] for p in row['purposes'])
            activities = ' · '.join(activity_labels[tag] for tag in row.get('activity_tags', []) if tag in activity_labels)
            if activities:
                purposes += f' ({activities})'
            if row.get('source_date'):
                purposes += f" · 자료 {row['source_date']} · 현재 위치/배정 미검증"
            name_link = f"[{md_cell(row['name'])}]({row['source_url']})"
            scope = '건물' if row['scope'] == 'building' else '세부 공간'
            md.append(f'| {name_link} | {md_cell(number)} | {scope} | {md_cell(purposes)} |')
    atomic_write(output.with_suffix('.md'), ('\n'.join(md) + '\n').encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    if args.source_root:
        named = load_named_sources(args.source_root)
    else:
        named = load_named_sources()
    catalog = build_catalog(DEFAULT_INPUT.read_bytes(), named)
    write_outputs(catalog, args.output)
    print(json.dumps(catalog['metadata']['counts'], ensure_ascii=False))


if __name__ == '__main__':
    main()
