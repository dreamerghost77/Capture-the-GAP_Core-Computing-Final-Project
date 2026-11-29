"""네이버 지역 검색과 출처를 남기는 도보 경로 입력. 자동차 경로 API는 사용하지 않는다."""
from __future__ import annotations

from datetime import date, datetime, timezone, timedelta
import html
import json
import math
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen


class NaverSetupRequired(ValueError):
    pass


class NaverUnavailable(ValueError):
    pass


def search_url(query):
    return 'https://map.naver.com/p/search/' + quote(query, safe='')


def building_descriptor(meeting):
    """XLS의 건물과 호실을 분리한다. 기본 표기를 관악 캠퍼스로 단정하지 않는다."""
    if not meeting.get('room') or meeting.get('location_known') is False:
        return None
    campus = meeting.get('campus') or '기본 표기'
    label = meeting.get('node_label', '')
    match = re.match(r'^(?:연건\s*|평창\s*)?([A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)동', label)
    if not match:
        return None
    number = match.group(1)
    code = {'연건': 'yeongeon', '평창': 'pyeongchang'}.get(campus, 'default')
    query = f"서울대학교 {campus + '캠퍼스 ' if code != 'default' else ''}{number}동"
    return {'id': f'{code}:{number}', 'building': number + '동', 'campus': campus,
            'label': f"{number}동 · {campus if code != 'default' else '캠퍼스 확인 필요'}",
            'query': query, 'search_url': search_url(query)}


def building_inventory(schedule):
    inventory = {}
    for course in schedule.get('selected_courses', []):
        for meeting in course.get('effective_meetings', []):
            item = building_descriptor(meeting)
            if not item:
                continue
            entry = inventory.setdefault(item['id'], dict(item, rooms=[], course_ids=[]))
            room = {'room': meeting['room'], 'node_label': meeting['node_label']}
            if room not in entry['rooms']:
                entry['rooms'].append(room)
            if course['id'] not in entry['course_ids']:
                entry['course_ids'].append(course['id'])
    return list(inventory.values())


def naver_available():
    return bool(os.environ.get('NAVER_CLIENT_ID') and os.environ.get('NAVER_CLIENT_SECRET'))


def coordinates(mapx, mapy):
    try:
        lng, lat = float(mapx), float(mapy)
        if abs(lng) > 180 or abs(lat) > 90:
            lng, lat = lng / 10_000_000, lat / 10_000_000
        if not (math.isfinite(lat) and math.isfinite(lng) and 31.43 <= lat <= 44.35 and 122.37 <= lng <= 132):
            raise ValueError
        return round(lng, 7), round(lat, 7)
    except (TypeError, ValueError):
        raise ValueError('WGS84 좌표를 확인할 수 없습니다.') from None


def clean_text(value):
    return html.unescape(re.sub(r'<[^>]*>', '', str(value or '')))[:400]


def search_naver(query, client_id='', client_secret=''):
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 120:
        raise ValueError('검색어를 2~120자로 입력하세요.')
    query = query.strip()
    client_id = client_id or os.environ.get('NAVER_CLIENT_ID', '')
    client_secret = client_secret or os.environ.get('NAVER_CLIENT_SECRET', '')
    if not client_id or not client_secret:
        raise NaverSetupRequired('네이버 검색 Client ID와 Client Secret을 입력하거나 지도에서 직접 확인하세요.')
    if any(not isinstance(s, str) or len(s) > 300 or re.search(r'[\r\n]', s) for s in (client_id, client_secret)):
        raise ValueError('네이버 검색 연결 정보를 확인하세요.')
    request = Request('https://openapi.naver.com/v1/search/local.json?' + urlencode(
        {'query': query, 'display': 5, 'sort': 'random'}), headers={
            'X-Naver-Client-Id': client_id, 'X-Naver-Client-Secret': client_secret,
            'Accept': 'application/json'})
    try:
        with urlopen(request, timeout=10) as response:
            content = response.read(1_000_001)
        if len(content) > 1_000_000:
            raise NaverUnavailable('검색 응답이 너무 큽니다. 지도에서 직접 확인하세요.')
        payload = json.loads(content)
        if not isinstance(payload, dict) or not isinstance(payload.get('items'), list):
            raise NaverUnavailable('검색 결과 형식을 확인할 수 없습니다.')
    except HTTPError as exc:
        message = '네이버 검색 연결 정보와 검색 API 권한을 확인하세요.' if exc.code in (401, 403) else '네이버 검색 요청을 처리하지 못했습니다. 잠시 후 다시 시도하세요.'
        raise NaverUnavailable(message) from None
    except (URLError, TimeoutError, OSError, json.JSONDecodeError, UnicodeError):
        raise NaverUnavailable('네이버 검색에 연결하지 못했습니다. 지도 바로가기로 직접 확인할 수 있어요.') from None
    checked_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
    items = []
    skipped = 0
    for row in payload['items'][:5]:
        try:
            lng, lat = coordinates(row.get('mapx'), row.get('mapy'))
        except (ValueError, AttributeError):
            skipped += 1
            continue
        items.append({'name': clean_text(row.get('title')), 'address': clean_text(row.get('roadAddress') or row.get('address')),
                      'category': clean_text(row.get('category')), 'lat': lat, 'lng': lng,
                      'query': query, 'source': 'naver_local_search', 'source_url': search_url(query),
                      'checked_at': checked_at})
    return {'query': query, 'items': items, 'search_url': search_url(query), 'skipped': skipped,
            'notice': '건물명·주소·캠퍼스를 대조하고 위치를 선택하세요. 좌표는 건물 위치이며 호실 입구나 실내 동선은 아닙니다.'}


def naver_source_url(value):
    if not isinstance(value, str) or len(value) > 3000:
        raise ValueError('네이버 지도 결과의 공유 링크를 입력하세요.')
    parsed = urlsplit(value.strip())
    if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port not in (None, 443) or parsed.hostname not in (
            'map.naver.com', 'm.map.naver.com', 'naver.me', 'm.place.naver.com', 'pcmap.place.naver.com'):
        raise ValueError('https://map.naver.com 또는 https://naver.me 형식의 네이버 지도 링크를 입력하세요.')
    return value.strip()


def verified_walk_edge(payload):
    """사용자가 확인한 도보 결과만 간선으로 만든다. 역방향은 명시적인 확인이 필요하다."""
    source, target = payload.get('from'), payload.get('to')
    if any(not isinstance(n, str) or not n.strip() or len(n) > 160 for n in (source, target)) or source == target:
        raise ValueError('서로 다른 출발 장소와 도착 장소를 선택하세요.')
    def positive(value, label):
        if isinstance(value, bool):
            raise ValueError(f'{label}을 숫자로 입력하세요.')
        try:
            number = float(value)
        except (ValueError, TypeError):
            raise ValueError(f'{label}을 입력하세요.') from None
        if not math.isfinite(number) or not 0 < number <= 100_000:
            raise ValueError(f'{label}은 0보다 큰 유한한 값이어야 합니다.')
        return number
    minutes = positive(payload.get('minutes'), '도보 시간')
    distance = payload.get('distance_m')
    distance = None if distance in ('', None) else positive(distance, '도보 거리')
    try:
        checked_on = date.fromisoformat(payload.get('checked_on', ''))
    except (TypeError, ValueError):
        raise ValueError('지도를 확인한 날짜를 입력하세요.') from None
    if checked_on > datetime.now(timezone(timedelta(hours=9))).date():
        raise ValueError('확인 날짜는 미래일 수 없습니다.')
    if payload.get('walking_confirmed') is not True:
        raise ValueError('네이버 지도의 도보 경로 결과인지 확인해 주세요.')
    if type(payload.get('bidirectional', False)) is not bool:
        raise ValueError('양방향 여부를 확인하세요.')
    return {'from': source.strip(), 'to': target.strip(), 'minutes': minutes,
            'bidirectional': payload.get('bidirectional', False), 'distance_m': distance,
            'source': 'naver_maps_user_verified', 'mode': 'walk',
            'source_url': naver_source_url(payload.get('source_url')),
            'checked_on': checked_on.isoformat()}
