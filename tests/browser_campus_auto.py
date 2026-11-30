"""Optional actual-data E2E: python tests/browser_campus_auto.py.

Needs Playwright and Chromium (or GAP_CHROMIUM). All writes use a temporary
SQLite database and fresh browser profile; external requests are blocked.
Set GAP_SCREENSHOT_DIR to retain desktop and mobile screenshots.
"""
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import Handler, open_campus_store
from planner import clock
from playwright.sync_api import sync_playwright, expect

FIXTURE = json.loads((ROOT / 'tests/campus_auto_fixture.json').read_text())


def main():
    screenshots = Path(os.environ['GAP_SCREENSHOT_DIR']) if os.environ.get('GAP_SCREENSHOT_DIR') else None
    if screenshots:
        screenshots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        store = open_campus_store(Path(directory) / 'campus.sqlite3')
        before = store.export_snapshot()
        assert before['edges'] == [] and before['bindings'] == []
        assert all(place['quiet'] is None and place['preference'] is None
                   for place in before['places'])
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
                errors, external_requests = [], []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('console', lambda message: errors.append(message.text)
                        if message.type == 'error' else None)
                base = f'http://127.0.0.1:{server.server_port}'

                def offline(route):
                    if route.request.url.startswith(base + '/'):
                        route.continue_()
                    else:
                        external_requests.append(route.request.url)
                        route.abort()

                page.route('**/*', offline)
                page.goto(base + '/advanced')
                page.locator('[data-view="timetable"]').click()
                for code, course_id in zip(FIXTURE['search_codes'], FIXTURE['course_ids']):
                    page.locator('#courseSearch').fill(code)
                    page.locator(f'[data-course-id="{course_id}"]').click()
                    expect(page.locator('#selectedCourses')).to_contain_text(code)
                expect(page.locator('#gapList article.gap-card')).to_have_count(4)

                def setting(index, name):
                    return page.locator('#gapList article.gap-card').nth(index).locator(
                        f'[data-gap-setting="{name}"]')

                setting(0, 'task').select_option('study')
                setting(0, 'min_activity').fill('25')
                setting(0, 'min_activity').press('Tab')
                setting(0, 'buffer').fill('7')
                setting(0, 'buffer').press('Tab')
                setting(1, 'task').select_option('rest')
                setting(1, 'min_activity').fill('30')
                setting(1, 'min_activity').press('Tab')
                setting(1, 'buffer').fill('8')
                setting(1, 'buffer').press('Tab')

                def recommend(index, task, minimum, buffer, end_time):
                    with page.expect_response(lambda response:
                                              response.url == base + '/api/campus/recommend'
                                              and response.request.method == 'POST', timeout=45000) as response:
                        page.locator(f'#gapList [data-campus-gap="{index}"]').click()
                    result = response.value.json()
                    assert response.value.ok, result
                    assert result['ranked_plans'], result
                    assert not result['missing_bindings'], result
                    assert result['request']['task'] == task
                    assert result['request']['min_activity'] == minimum
                    assert result['request']['buffer'] == buffer
                    assert all(plan['activity_minutes'] >= minimum
                               and plan['arrival_next'] <= clock(end_time) - buffer + 1e-6
                               and plan['estimated'] and plan['route_sources']
                               for plan in result['ranked_plans'])
                    expect(page.locator('#view-campus')).to_have_class('view active')
                    expect(page.locator('#campusMode')).to_have_value('automatic')
                    expect(page.locator('.campus-result-card').first).to_be_visible()
                    expect(page.locator('#campusMap polyline')).not_to_have_count(0)
                    expect(page.locator('#campusResults')).to_contain_text('추정')
                    start_building, end_building = [('25', '24'), ('24', '28')][index % 2]
                    assert result['resolution']['start']['building_number'] == start_building
                    assert result['resolution']['end']['building_number'] == end_building
                    expect(page.locator('.campus-resolved-buildings')).to_have_text(
                        f'연결 건물: {start_building}동 → {end_building}동')
                    return result

                study = recommend(0, 'study', 25, 7, '12:30')
                # Both buttons must change the projected geometry, not just styling.
                def route_span():
                    return page.locator(
                        '#campusMap .campus-route-segment, #campusMap .campus-route-connector'
                    ).evaluate_all("""lines => {
                        const points = lines.flatMap(line => Array.from(line.points));
                        const xs = points.map(point => point.x), ys = points.map(point => point.y);
                        return [Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)];
                    }""")

                route_extent = page.locator('[data-campus-map-extent="route"]')
                campus_extent = page.locator('[data-campus-map-extent="campus"]')
                expect(route_extent).to_have_attribute('aria-pressed', 'true')
                enlarged = route_span()
                campus_extent.click()
                expect(campus_extent).to_have_attribute('aria-pressed', 'true')
                whole_campus = route_span()
                assert sum(enlarged) > 1.5 * sum(whole_campus), (enlarged, whole_campus)
                route_extent.click()
                expect(route_extent).to_have_attribute('aria-pressed', 'true')
                assert route_span() == enlarged
                if screenshots:
                    page.screenshot(path=str(screenshots / 'campus-auto-desktop.png'), full_page=True)
                page.locator('[data-view="timetable"]').click()
                expect(page.locator('.gap-recommendation-summary').first).to_be_visible()
                initial_summary = page.locator('.gap-recommendation-summary').first.inner_text()
                setting(0, 'task').select_option('rest')
                rest = recommend(0, 'rest', 25, 7, '12:30')
                signature = lambda result: [(plan['place_id'], round(plan['quality'], 6))
                                            for plan in result['ranked_plans']]
                assert signature(study) != signature(rest), 'Changing the goal did not change recommendations'
                page.locator('[data-view="timetable"]').click()
                expect(page.locator('.gap-recommendation-summary').first).not_to_have_text(initial_summary)
                recommend(1, 'rest', 30, 8, '15:30')

                # Download a real JSON backup, change every saved setting, then
                # import that file through the user-facing file chooser.
                page.locator('[data-view="timetable"]').click()
                with page.expect_download() as downloaded:
                    page.locator('#exportBtn').click()
                backup_path = Path(directory) / 'timetable-and-goals.json'
                downloaded.value.save_as(backup_path)
                backup = json.loads(backup_path.read_text())
                saved_before_backup = page.evaluate("JSON.parse(localStorage.getItem('gap-timetable-v1'))")
                assert backup['gap_preferences'] == saved_before_backup['gaps']
                assert set(backup['timetable']['course_ids']) == set(FIXTURE['course_ids'])
                for index, task, minimum, buffer in [(0, 'laptop', '55', '11'), (1, 'study', '40', '2')]:
                    setting(index, 'task').select_option(task)
                    setting(index, 'min_activity').fill(minimum)
                    setting(index, 'min_activity').press('Tab')
                    setting(index, 'buffer').fill(buffer)
                    setting(index, 'buffer').press('Tab')
                assert page.evaluate("JSON.parse(localStorage.getItem('gap-timetable-v1')).gaps") != backup['gap_preferences']
                with page.expect_file_chooser() as chooser:
                    page.locator('#importBtn').click()
                chooser.value.set_files(backup_path)
                for index, task, minimum, buffer in [(0, 'rest', '25', '7'), (1, 'rest', '30', '8')]:
                    expect(setting(index, 'task')).to_have_value(task)
                    expect(setting(index, 'min_activity')).to_have_value(minimum)
                    expect(setting(index, 'buffer')).to_have_value(buffer)
                assert page.evaluate("JSON.parse(localStorage.getItem('gap-timetable-v1')).gaps") == backup['gap_preferences']

                # Persist real course selections and independent goals, then reuse them.
                page.reload()
                page.locator('[data-view="timetable"]').click()
                expect(page.locator('#gapList article.gap-card')).to_have_count(4)
                for code in FIXTURE['search_codes']:
                    expect(page.locator('#selectedCourses')).to_contain_text(code)
                for index, task, minimum, buffer in [(0, 'rest', '25', '7'), (1, 'rest', '30', '8')]:
                    expect(setting(index, 'task')).to_have_value(task)
                    expect(setting(index, 'min_activity')).to_have_value(minimum)
                    expect(setting(index, 'buffer')).to_have_value(buffer)
                saved = page.evaluate("JSON.parse(localStorage.getItem('gap-timetable-v1'))")
                assert saved and set(saved['timetable']['course_ids']) == set(FIXTURE['course_ids'])
                assert len(saved['gaps']) >= 2

                page.set_viewport_size({'width': 390, 'height': 844})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                recommend(1, 'rest', 30, 8, '15:30')
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                if screenshots:
                    page.screenshot(path=str(screenshots / 'campus-auto-mobile.png'), full_page=True)
                # Reset must remove both the selected timetable and its saved goals.
                page.locator('[data-view="data"]').click()
                page.once('dialog', lambda dialog: dialog.accept())
                page.locator('#resetBtn').click()
                page.locator('[data-view="timetable"]').click()
                expect(page.locator('#gapList article.gap-card')).to_have_count(0)
                expect(page.locator('.gap-recommendation-summary')).to_have_count(0)
                cleared = page.evaluate("JSON.parse(localStorage.getItem('gap-timetable-v1'))")
                assert cleared['timetable']['course_ids'] == [] and cleared['gaps'] == {}
                page.reload()
                expect(page.locator('#gapList article.gap-card')).to_have_count(0)
                cleared = page.evaluate("JSON.parse(localStorage.getItem('gap-timetable-v1'))")
                assert cleared['timetable']['course_ids'] == [] and cleared['gaps'] == {}
                assert not external_requests, external_requests
                assert not errors, errors
                assert store.export_snapshot() == before
                browser.close()
                print('PASS: actual 3-course timetable → 4 gaps → independent goals → automatic '
                      'estimated routes without manual edges/scores; goal-specific results and summaries; '
                      'arrival deadlines; JSON backup/import and reload persistence; reset; '
                      'route/campus map zoom; resolved building labels; mobile 390px; offline; no browser errors; '
                      'observed campus data unchanged')
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    main()
