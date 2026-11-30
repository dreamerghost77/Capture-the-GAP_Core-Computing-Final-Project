"""Optional real-browser integration: python tests/browser_campus.py.

Requires Playwright and Chromium. Synthetic workflow fixtures and the retained
public campus snapshot are exercised in separate temporary databases.
Set GAP_CHROMIUM to a Chromium executable, or install Playwright's Chromium.
"""
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import Handler, open_campus_store
from campus import CampusStore
from playwright.sync_api import sync_playwright, expect


def main():
    candidate_catalog = json.loads((Path(__file__).resolve().parents[1] /
                                    'data/campus_sources/gwanak_candidates.json').read_text())
    candidate_metadata = candidate_catalog['metadata']
    candidate_counts = candidate_metadata['counts']
    expected_candidates = [record for record in candidate_catalog['records'] if record['candidate']]
    assert len(expected_candidates) == candidate_counts['included']
    with tempfile.TemporaryDirectory() as tmp:
        store = CampusStore(Path(tmp) / 'campus.sqlite3')
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.campus_store = store
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                executable = os.environ.get('GAP_CHROMIUM') or shutil.which('chromium')
                browser = playwright.chromium.launch(headless=True, executable_path=executable,
                                                       args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                base = f'http://127.0.0.1:{server.server_port}'
                page.goto(base + '/advanced')
                page.locator('[data-view="campus"]').click()
                expect(page.locator('#campusSummary')).to_contain_text('0개 장소')
                page.locator('[data-campus-pane="places"]').click()
                page.locator('[data-campus-template="관정도서관"]').click()
                for key, value in {
                    'campusPlaceName': '합성 검증 도서관 (실제 장소 아님)',
                    'campusLat': '37.46', 'campusLng': '126.95',
                    'campusPlaceSource': 'https://www.openstreetmap.org/node/1',
                    'campusPlaceDate': '2026-11-01',
                    'campusPlaceNote': '브라우저 자동검증용 합성 기록. 실측 아님.',
                }.items():
                    page.locator('#' + key).fill(value)
                for key in ('quiet', 'uncrowded', 'preference', 'study', 'laptop', 'rest'):
                    page.locator('#campusScore' + key).fill('80')
                page.locator('#campusPlaceForm button[type="submit"]').click()
                expect(page.locator('#campusSummary')).to_contain_text('1개 장소')
                page.locator('#campusPlaceNote').fill('합성 검증 기록 수정: 중복 없이 저장')
                page.locator('#campusPlaceForm button[type="submit"]').click()
                expect(page.locator('#campusStatus')).to_contain_text('저장했어요')
                assert len(store.overview()['places']) == 1
                library = store.overview()['places'][0]
                for ident, lat in [('start', 37.459), ('end', 37.461)]:
                    store.save_place(dict(library, id=ident, name='합성 ' + ident,
                                          category='classroom', lat=lat))
                    store.save_binding({'room': '합성 ' + ident + ' 호실',
                                        'place_id': ident, 'indoor_minutes': 2})
                for source, target, minutes in [('start', library['id'], 7), (library['id'], 'end', 8)]:
                    store.save_edge({'from': source, 'to': target, 'minutes': minutes,
                                     'walking_confirmed': True, 'bidirectional': False,
                                     'source_url': 'https://map.naver.com/p/directions/synthetic',
                                     'checked_on': '2026-11-01'})
                page.reload()
                page.locator('[data-view="campus"]').click()
                expect(page.locator('#campusSummary')).to_contain_text('3개 장소')
                page.locator('[data-campus-pane="recommend"]').click()
                page.locator('.campus-weight-details summary').click()
                page.locator('#campusMode').select_option('manual')
                page.locator('#campusCandidateScope').select_option('selected')
                for ident, value in [('campusStart', '합성 start 호실'), ('campusEnd', '합성 end 호실'),
                                     ('campusStartTime', '12:00'), ('campusEndTime', '13:00')]:
                    page.locator('#' + ident).fill(value)
                page.locator('#campusRecommendBtn').click()
                expect(page.locator('.campus-result-card')).to_have_count(1)
                expect(page.locator('.campus-result-card')).to_contain_text('36분')
                expect(page.locator('.campus-result-card')).to_contain_text('12:55')
                expect(page.locator('#campusMap polyline')).not_to_have_count(0)
                page.locator('[data-campus-pane="places"]').click()
                with page.expect_download() as download:
                    page.locator('#campusExportBtn').click()
                backup_path = Path(tmp) / 'backup.json'
                download.value.save_as(backup_path)
                restored = CampusStore(Path(tmp) / 'restored.sqlite3')
                restored.restore_snapshot(json.loads(backup_path.read_text()))
                assert len(restored.overview()['places']) == 3
                # Select real catalog courses and hand their gap to the new workspace.
                page.locator('[data-view="timetable"]').click()
                for code, cid in [('F31.105', '2026-2-F31.105-001'), ('F31.110', '2026-2-F31.110-002')]:
                    page.locator('#courseSearch').fill(code)
                    page.locator(f'[data-course-id="{cid}"]').click()
                    expect(page.locator('#selectedCourses')).to_contain_text(code)
                gap = page.locator('[data-campus-gap]').first
                expect(gap).to_be_enabled()
                gap.click()
                expect(page.locator('#view-campus')).to_have_class('view active')
                assert page.locator('#campusStart').input_value()
                assert page.locator('#campusEnd').input_value()
                assert page.locator('#campusStartTime').input_value()
                page.set_viewport_size({'width': 390, 'height': 844})
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
                # The retained real snapshot loads without any external service request.
                server.campus_store = open_campus_store(Path(tmp) / 'public-snapshot.sqlite3')
                page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base + '/') else route.abort())
                page.reload()
                page.locator('[data-view="campus"]').click()
                expect(page.locator('#campusSummary')).to_contain_text('284개 장소')
                # Availability, missing scores, and unlocated indoor facilities must
                # not suppress records from the extracted candidate inventory.
                page.locator('[data-campus-pane="places"]').click()
                expect(page.locator('#campusPlacesPane')).to_be_visible()
                expect(page.locator('.campus-place-card')).to_have_count(candidate_counts['included'])
                expect(page.locator('.campus-place-card').filter(has_text='세부 위치 미연결')).to_have_count(
                    candidate_counts['unlocated_candidates'])
                expect(page.locator('#campusCandidateOverview')).to_contain_text(candidate_metadata['scope'])
                expect(page.locator('#campusCandidateCount')).to_contain_text(
                    f"전체 후보 {candidate_counts['included']}곳")
                for category, count in candidate_metadata['category_counts'].items():
                    expect(page.locator(f'[data-campus-filter="{category}"]')).to_contain_text(str(count))

                # The documented department room is distinct from student spaces
                # whose current department/class/club assignments are unknown.
                department_rooms = [record for record in expected_candidates
                                    if record['category'] == 'department_room']
                assert len(department_rooms) == 1
                department_room = department_rooms[0]
                unassigned_rooms = [record for record in expected_candidates
                                    if record.get('location_status') == 'assignment_unverified']
                assert len(unassigned_rooms) == 24
                assert all(record['category'] == 'student_space' for record in unassigned_rooms)
                page.locator('[data-campus-filter="department_room"]').click()
                expect(page.locator('.campus-place-card')).to_have_count(1)
                expect(page.locator('.campus-place-card')).to_contain_text('컴퓨터공학부')
                expect(page.locator('.campus-place-card')).to_contain_text('301동 314호')
                expect(page.locator('.campus-place-card')).to_contain_text('2018-03-23')
                expect(page.locator('.campus-place-card')).to_contain_text('현재 위치 미검증')
                expect(page.locator('.campus-assignment-status')).to_have_count(0)
                page.locator('[data-campus-parent="snapshot:snu-301"]').click()
                expect(page.locator('#campusRecommendPane')).to_be_visible()
                expect(page.locator('#campusMapSearch')).to_have_value(
                    '301동 · ' + next(place['name'] for place in server.campus_store.overview()['places']
                                    if place['id'] == 'snapshot:snu-301'))
                expect(page.locator('#campusMap .campus-map-focus')).to_have_count(1)
                expect(page.locator('#campusMap .campus-map-focus')).to_contain_text('301동')
                page.locator('[data-campus-pane="places"]').click()
                page.locator('[data-campus-filter="student_space"]').click()
                expect(page.locator('.campus-place-card')).to_have_count(
                    candidate_metadata['category_counts']['student_space'])
                expect(page.locator('.campus-assignment-status')).to_have_count(len(unassigned_rooms))
                expect(page.locator('.campus-assignment-status').first).to_have_text('학과·반·동아리 배정 미확인')

                page.locator('[data-campus-filter="study_space"]').click()
                expect(page.locator('.campus-place-card')).to_have_count(
                    candidate_metadata['category_counts']['study_space'])
                page.locator('[data-campus-filter="candidates"]').click()
                page.locator('#campusPurposeFilter').select_option('rest')
                rest_candidates = [record for record in expected_candidates
                                   if not record.get('purposes') or 'rest' in record['purposes']]
                expect(page.locator('.campus-place-card')).to_have_count(len(rest_candidates))
                page.locator('#campusPurposeFilter').select_option('')
                page.locator('#campusClearSelection').click()
                expect(page.locator('[data-campus-candidate]:checked')).to_have_count(0)
                page.locator('#campusSelectAll').click()
                expect(page.locator('[data-campus-candidate]:checked')).to_have_count(candidate_counts['included'])
                expect(page.locator('#campusCandidateCount')).to_contain_text(
                    f"{candidate_counts['included']}곳 선택")

                with page.expect_download() as candidates_download:
                    page.locator('a[href="/api/campus/candidates.csv"]').click()
                candidates_path = Path(tmp) / 'actual_candidates.csv'
                candidates_download.value.save_as(candidates_path)
                with candidates_path.open(encoding='utf-8-sig', newline='') as stream:
                    downloaded_candidates = list(csv.DictReader(stream))
                assert len(downloaded_candidates) == candidate_counts['included']
                assert {row['id'] for row in downloaded_candidates} == {row['id'] for row in expected_candidates}
                assert sum(row['location_known'] == 'False' for row in downloaded_candidates) == \
                    candidate_counts['unlocated_candidates']
                assert all(row['candidate_reason'] and row['source_url'] for row in downloaded_candidates)
                department_csv = next(row for row in downloaded_candidates if row['id'] == department_room['id'])
                for field in ('department', 'building_number', 'room', 'source_date', 'location_status'):
                    assert department_csv[field] == department_room[field]
                assert department_csv['location_known'] == 'False'
                unassigned_csv = [row for row in downloaded_candidates
                                  if row['location_status'] == 'assignment_unverified']
                assert len(unassigned_csv) == len(unassigned_rooms)
                assert all(row['category'] == 'student_space' and not row['department']
                           for row in unassigned_csv)
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
                page.locator('[data-campus-pane="recommend"]').click()
                expect(page.locator('#campusMap .campus-reference-building')).to_have_count(259)
                expect(page.locator('#campusMap .campus-reference-path')).to_have_count(997)
                page.locator('#campusMapSearch').fill('관정도서관')
                expect(page.locator('#campusMap')).to_contain_text('검색한 건물 1곳')
                page.locator('[data-campus-pane="places"]').click()
                expect(page.locator('#campusPlaceCards')).to_contain_text('중앙도서관')
                expect(page.locator('#campusPlaceCards')).to_contain_text('관정도서관')
                page.locator('[data-campus-template="관정도서관"]').click()
                expect(page.locator('#campusPlaceId')).to_have_value('snapshot:osm-way-329398175')
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
                assert not errors, errors
                browser.close()
                print('PASS: real Chromium place save/edit/reload, recommendation/deadline/map, '
                      'backup restore, timetable gap handoff, mobile width, offline actual 284-building map, '
                      f"{candidate_counts['included']} candidates including {candidate_counts['unlocated_candidates']} "
                      'unlocated facilities, historical department-room evidence, unassigned student spaces, '
                      'category/purpose filters, all selection and CSV download; no page errors')
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    main()
