"""공강을 잡아라! 로컬 웹 화면. 실행: python app.py (Python 3.10+, 추가 패키지 없음)."""
from __future__ import annotations
import argparse
import csv
import io
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sqlite3
from pathlib import Path
import threading
import webbrowser
import time
from urllib.parse import parse_qs, urlsplit
from urllib.error import URLError
from snu_catalog import load_catalog, search_courses, timetable, refresh_catalog
from planner import recommend, baselines, clock
from campus import CampusStore, campus_map
from campus_purposes import browser_purposes
from naver_places import (building_inventory, naver_available, search_naver,
                          verified_walk_edge, NaverSetupRequired, NaverUnavailable)

ROOT = Path(__file__).resolve().parent
MAX_BODY = 2 * 1024 * 1024
MAX_CAMPUS_IMPORT = 40 * 1024 * 1024
REFRESH_LOCK = threading.Lock()
LAST_REFRESH_ATTEMPT = 0.0
PUBLIC_CAMPUS_SNAPSHOT = ROOT/'data/campus_sources/gwanak_snapshot.json'
PUBLIC_CANDIDATE_CATALOG = ROOT/'data/campus_sources/gwanak_candidates.json'


def reject_json_constant(value):
    raise ValueError(f'JSON에는 {value} 대신 유한한 숫자를 입력하세요.')


def open_campus_store(path, seed=True):
    """Seed an empty local database from the retained snapshot, without network."""
    store = CampusStore(path)
    if seed and PUBLIC_CAMPUS_SNAPSHOT.exists() and not store.overview()['places']:
        bundle = json.loads(PUBLIC_CAMPUS_SNAPSHOT.read_text(encoding='utf-8'),
                            parse_constant=reject_json_constant)
        store.import_bundle(bundle)
    if seed and PUBLIC_CANDIDATE_CATALOG.exists():
        store.apply_candidate_catalog(json.loads(PUBLIC_CANDIDATE_CATALOG.read_text(encoding='utf-8'),
                                                parse_constant=reject_json_constant))
    return store


def candidates_csv(catalog):
    """Export every included candidate, including facilities without coordinates."""
    output = io.StringIO(newline='')
    fields = ['id', 'name', 'category', 'department', 'room', 'location_status', 'source_date',
              'purposes', 'scope', 'building_number', 'parent_place_id', 'location_known',
              'lat', 'lng', 'candidate_reason', 'source_url']
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for record in catalog['records']:
        if not record.get('candidate'):
            continue
        row = {key: record.get(key, '') for key in fields}
        row['purposes'] = ', '.join(record.get('purposes', []))
        for key, value in row.items():
            if isinstance(value, str) and value.startswith(('=', '+', '-', '@')):
                row[key] = "'" + value
        writer.writerow(row)
    return output.getvalue().encode('utf-8-sig')


def timeline(data, plan):
    """추천 결과의 시간 예산을 실제 시각 순서의 구간으로 변환한다."""
    q = data['request']
    cursor = clock(q['start_time'])
    segments = []
    def add(minutes, label, kind):
        nonlocal cursor
        if minutes < -1e-7:
            raise ValueError('시간 구간 계산이 일치하지 않습니다.')
        if minutes > 1e-7:
            segments.append({'start': cursor, 'end': cursor + minutes,
                             'minutes': minutes, 'label': label, 'kind': kind})
            cursor += minutes
    meal = plan['meal']
    if meal:
        walk_first = meal['start'] - clock(q['start_time']) - meal['wait']
        add(walk_first, '식당까지 이동', 'walk')
        add(meal['wait'], '식당 개장 대기', 'wait')
        add(meal['end'] - meal['start'], '식사', 'meal')
        add(plan['inbound_minutes'] - walk_first, '활동 장소로 이동', 'walk')
    else:
        add(plan['inbound_minutes'], '활동 장소로 이동', 'walk')
    add(plan['activity_start'] - cursor, '개장 대기', 'wait')
    add(plan['activity_minutes'], '활동', 'activity')
    add(plan['walk_minutes'] - plan['inbound_minutes'], '다음 강의실로 이동', 'walk')
    deadline = clock(q['end_time']) - q['buffer']
    add(deadline - cursor, '다음 강의실에서 대기', 'wait')
    add(q['buffer'], '수업 준비', 'buffer')
    return segments


def calculate(data):
    result = recommend(data)
    for plan in result['ranked_plans']:
        plan['timeline'] = timeline(data, plan)
    result['baselines'] = baselines(result)
    return result


class Handler(BaseHTTPRequestHandler):
    def campus_store(self):
        # Attach one store to the server; each operation owns its SQLite connection.
        if not hasattr(self.server, 'campus_store'):
            with REFRESH_LOCK:
                if not hasattr(self.server, 'campus_store'):
                    self.server.campus_store = open_campus_store(os.environ.get('GAP_CAMPUS_DB', str(ROOT/'data/campus_local.sqlite3')))
        return self.server.campus_store

    def log_message(self, fmt, *args):
        pass

    def send_bytes(self, status, content, mime):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, status, content):
        self.send_bytes(status, json.dumps(content, ensure_ascii=False, allow_nan=False).encode(), 'application/json; charset=utf-8')

    def do_GET(self):
        routes = {'/': ('web/index.html','text/html; charset=utf-8'),
                  '/settings': ('web/index.html','text/html; charset=utf-8'),
                  '/settings/': ('web/index.html','text/html; charset=utf-8'),
                  '/advanced': ('web/advanced.html','text/html; charset=utf-8'),
                  '/simple.css': ('web/simple.css','text/css; charset=utf-8'),
                  '/simple.js': ('web/simple.js','text/javascript; charset=utf-8'),
                  '/style.css': ('web/style.css','text/css; charset=utf-8'),
                  '/app.js': ('web/app.js','text/javascript; charset=utf-8'),
                  '/campus.js': ('web/campus.js','text/javascript; charset=utf-8'),
                  '/api/demo': ('demo.json','application/json; charset=utf-8')}
        key = self.path.split('?',1)[0]
        if key=='/purposes.js':
            return self.send_bytes(200,browser_purposes().encode(),'text/javascript; charset=utf-8')
        if key in ('/api/campus', '/api/campus/export', '/api/campus/candidates', '/api/campus/candidates.csv','/api/campus/map'):
            try:
                store = self.campus_store()
                if key=='/api/campus/map':
                    return self.send_json(200,campus_map(store.overview()))
                if key == '/api/campus/candidates.csv':
                    return self.send_bytes(200, candidates_csv(store.candidate_catalog()), 'text/csv; charset=utf-8')
                if key == '/api/campus/candidates':
                    return self.send_json(200, store.candidate_catalog())
                return self.send_json(200, store.export_snapshot() if key.endswith('/export') else store.overview())
            except (OSError, sqlite3.Error):
                return self.send_json(503, {'error': '캠퍼스 저장소를 열 수 없습니다. 저장 경로와 권한을 확인하세요.'})
        if key == '/api/maps/status':
            return self.send_json(200, {'search_configured': naver_available(),
                                       'walking_api': False})
        if key == '/api/catalog':
            params=parse_qs(urlsplit(self.path).query)
            get=lambda name,default='':params.get(name,[default])[0]
            try:
                result=search_courses(load_catalog(),get('q')[:120],limit=int(get('limit','30')),page=int(get('page','1')),
                                      status=get('status'),college=get('college'),degree=get('degree'),scheduled_only=get('scheduled')=='1')
                return self.send_json(200,result)
            except ValueError as e:return self.send_json(400,{'error':str(e)})
        if key == '/api/catalog/selected':
            ids=parse_qs(urlsplit(self.path).query).get('ids',[''])[0].split(',')
            ids=[cid for cid in ids if cid]
            if len(ids)>50:return self.send_json(400,{'error':'강좌는 최대 50개까지 선택하세요.'})
            catalog=load_catalog();known=catalog['_by_id']
            return self.send_json(200,{'courses':[known[cid] for cid in ids if cid in known],'missing':[cid for cid in ids if cid not in known]})
        if key not in routes:
            return self.send_json(404, {'error': '페이지를 찾을 수 없습니다.'})
        file, mime = routes[key]
        self.send_bytes(200, (ROOT/file).read_bytes(), mime)

    def do_POST(self):
        if self.path not in ('/api/recommend','/api/timetable','/api/catalog/refresh',
                             '/api/maps/search','/api/maps/walk', '/api/campus/places',
                             '/api/campus/edges', '/api/campus/bindings',
                             '/api/campus/recommend', '/api/campus/import'):
            return self.send_json(404, {'error': '요청 주소를 확인하세요.'})
        # Same-origin writes only; campus records are persisted locally.
        origin = self.headers.get('Origin')
        if origin and origin != 'http://' + self.headers.get('Host',''):
            return self.send_json(403, {'error': '현재 프로그램 화면에서 요청하세요.'})
        try:
            length = int(self.headers.get('Content-Length','0'))
            limit = MAX_CAMPUS_IMPORT if self.path == '/api/campus/import' else MAX_BODY
            if not 0 < length <= limit:
                return self.send_json(413, {'error': f'입력 파일 크기는 {limit // (1024 * 1024)}MB 이하여야 합니다.'})
            data = json.loads(self.rfile.read(length).decode('utf-8-sig'), parse_constant=reject_json_constant)
            if not isinstance(data, dict):
                raise ValueError('입력 파일의 최상위 구조는 JSON 객체여야 합니다.')
            if self.path.startswith('/api/campus/'):
                store = self.campus_store()
                action = self.path.rsplit('/', 1)[-1]
                if action == 'places': result = {'place': store.save_place(data)}
                elif action == 'edges': result = {'edge': store.save_edge(data)}
                elif action == 'bindings': result = {'binding': store.save_binding(data)}
                elif action == 'import': result = store.restore_snapshot(data)
                else: result = store.recommend_gap(data)
            elif self.path == '/api/timetable':
                result = timetable(load_catalog(), data.get('course_ids',[]),data.get('session_choices'),data.get('overrides'),data.get('personal_events'))
                result['buildings'] = building_inventory(result)
            elif self.path == '/api/maps/search':
                result = search_naver(data.get('query'), data.get('client_id'), data.get('client_secret'))
            elif self.path == '/api/maps/walk':
                result = {'edge': verified_walk_edge(data)}
            elif self.path == '/api/catalog/refresh':
                global LAST_REFRESH_ATTEMPT
                if not REFRESH_LOCK.acquire(blocking=False):
                    return self.send_json(409, {'error':'이미 공식 목록을 수집 중입니다.'})
                try:
                    now = time.monotonic()
                    if LAST_REFRESH_ATTEMPT and now-LAST_REFRESH_ATTEMPT < 60:
                        return self.send_json(429, {'error':'수집 요청은 1분 이상 간격을 두세요. 기존 목록은 계속 사용할 수 있습니다.'})
                    LAST_REFRESH_ATTEMPT = now
                    result = search_courses(refresh_catalog())
                finally:
                    REFRESH_LOCK.release()
            else:
                result = calculate(data)
            self.send_json(200, result)
        except NaverSetupRequired as e:
            self.send_json(428, {'error': str(e), 'needs_credentials': True})
        except NaverUnavailable as e:
            self.send_json(502, {'error': str(e)})
        except sqlite3.Error:
            self.send_json(503, {'error': '캠퍼스 데이터를 저장하지 못했습니다. 저장소 경로와 쓰기 권한을 확인하세요.'})
        except (URLError, TimeoutError, OSError) as e:
            self.send_json(502, {'error':f'공식 사이트에서 자료를 받지 못했습니다: {e}. 기존 목록을 유지합니다.'})
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            self.send_json(400, {'error': f'입력 정보를 확인하세요: {e}'})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--campus-db', type=Path,
                        default=Path(os.environ.get('GAP_CAMPUS_DB', ROOT/'data/campus_local.sqlite3')),
                        help='개인 캠퍼스 장소·보행로 저장 SQLite 파일')
    parser.add_argument('--no-campus-seed', action='store_true',
                        help='빈 캠퍼스 DB에 공개 지리 스냅샷을 자동 등록하지 않음')
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('포트는 1~65535 범위입니다.')
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
        server.campus_store = open_campus_store(args.campus_db, seed=not args.no_campus_seed)
    except OSError as e:
        parser.exit(1, f'실행할 수 없습니다: {e}\n다른 포트로 실행하세요: python app.py --port 8766\n')
    url = f'http://127.0.0.1:{args.port}'
    print(f'공강을 잡아라!  {url}\n브라우저가 열리지 않으면 위 주소로 접속하세요. 종료: Ctrl+C', flush=True)
    if not args.no_browser:
        timer = threading.Timer(.5, partial(webbrowser.open, url))
        timer.daemon = True
        timer.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n프로그램을 종료합니다.')
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
