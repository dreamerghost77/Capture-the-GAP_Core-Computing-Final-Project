"""Compact UI E2E with actual courses and deliberately contrasting personal ratings."""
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
from playwright.sync_api import sync_playwright, expect
from personal_flow import check_map, check_personal_events, check_split_gap, check_visit_history


def main():
    fixture = json.loads((ROOT/'tests/campus_auto_fixture.json').read_text())
    with tempfile.TemporaryDirectory() as directory:
        store = open_campus_store(Path(directory)/'campus.sqlite3')
        before = store.export_snapshot()
        ids = {p['name']: p['id'] for p in store.overview()['candidates']}
        central, gwanjeong = ids['중앙도서관'], ids['관정도서관']
        server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
        server.campus_store = store
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, executable_path=shutil.which('chromium'),args=['--no-sandbox'])
                page = browser.new_page(viewport={'width':1280,'height':900})
                base = f'http://127.0.0.1:{server.server_port}'
                errors, external = [], []
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
                def offline(route):
                    if route.request.url.startswith(base+'/'):route.continue_()
                    else:external.append(route.request.url);route.abort()
                page.route('**/*',offline)
                page.goto(base)
                expect(page.locator('nav[aria-label="주 메뉴"] button')).to_have_count(2)
                for code,cid in zip(fixture['search_codes'],fixture['course_ids']):
                    page.locator('#courseQuery').fill(code)
                    page.locator(f'[data-add-course="{cid}"]').click()
                    expect(page.locator('#myCourses')).to_contain_text(code)
                expect(page.locator('#gaps article')).to_have_count(4)
                expect(page.locator('#weekSchedule')).to_be_visible()
                expect(page.locator('.week-class')).to_have_count(6)
                expect(page.locator('.week-gap')).to_have_count(4)
                expect(page.locator('.grid-day-label')).to_have_count(5)
                expect(page.locator('.grid-axis')).to_contain_text('09')
                page.locator('.week-class').first.click()
                expect(page.locator('#myCourses .course-options[open]')).to_have_count(1)
                page.locator('#myCourses .course-options[open] summary').click()
                page.locator('.week-gap').first.click()
                expect(page.locator('#gaps .gap-row.selected')).to_have_count(1)
                # No building is silently selected for the user.
                page.locator('[data-recommend="0"]').click()
                expect(page.locator('#placesPanel')).to_be_visible()
                assert page.url==base+'/settings'
                expect(page.locator('#notice')).to_contain_text('건물을 골라')
                for name,ident in [('중앙도서관',central),('관정도서관',gwanjeong)]:
                    page.locator('#buildingQuery').fill(name)
                    page.locator(f'[data-building="{ident}"]').check()
                expect(page.locator('#placeRatings .rating-item')).to_have_count(2)
                for ident,quiet,facility in [(central,'0','5'),(gwanjeong,'5','0')]:
                    item=page.locator(f'[data-rating-id="{ident}"]')
                    item.locator('summary').click()
                    item.locator('[data-rating="quiet"]').fill(quiet)
                    item.locator('[data-rating="facility"]').fill(facility)
                def weight(key,value):
                    page.locator(f'[data-weight="{key}"]').evaluate(
                        '(el,value)=>{el.value=value;el.dispatchEvent(new Event("input",{bubbles:true}));}',str(value))
                for key in ['quiet','uncrowded','facility','preference','travel']:weight(key,5 if key=='quiet' else 0)
                def recommend(button):
                    with page.expect_response(lambda r:r.url==base+'/api/campus/recommend' and r.request.method=='POST',timeout=30000) as pending:
                        button.click()
                    response=pending.value;data=response.json()
                    assert response.ok,data
                    assert {x['place_id'] for x in data['ranked_plans']}=={central,gwanjeong},data
                    deadline=sum(int(v)*m for v,m in zip(data['request']['end_time'].split(':'),[60,1]))-data['request']['buffer']
                    assert all(x['activity_minutes']>=20 and x['arrival_next']<=deadline+.00001 for x in data['ranked_plans'])
                    body=json.loads(response.request.post_data)
                    assert body['place_ids']==[central,gwanjeong]
                    assert body['place_ratings']=={central:{'quiet':0,'facility':1},gwanjeong:{'quiet':1,'facility':0}}
                    expect(page.locator('#recommendations')).to_be_visible()
                    return data
                page.locator('#usePlaces').click()
                expect(page.locator('#schedulePanel')).to_be_visible()
                focused=recommend(page.locator('[data-recommend="0"]'))
                assert focused['ranked_plans'][0]['place_id']==gwanjeong,focused
                expect(page.locator('.best-result')).to_contain_text('관정도서관')
                page.locator('#placesTab').click()
                weight('quiet',0);weight('facility',5)
                page.locator('#usePlaces').click()
                equipped=recommend(page.locator('[data-recommend="0"]'))
                assert equipped['ranked_plans'][0]['place_id']==central,equipped
                expect(page.locator('.best-result')).to_contain_text('중앙도서관')
                # Every gap reuses the saved building ratings and weights without setup.
                for index in range(1,4):
                    common=recommend(page.locator(f'[data-recommend="{index}"]'))
                    assert common['ranking_weights']==equipped['ranking_weights']
                    assert common['ranked_plans'][0]['place_id']==central
                page.locator(f'[data-remove-course="{fixture["course_ids"][2]}"]').click()
                expect(page.locator('#gaps article')).to_have_count(2)
                expect(page.locator('#selectedCount')).to_have_text('2')
                page.locator('#courseQuery').fill(fixture['search_codes'][2])
                page.locator(f'[data-add-course="{fixture["course_ids"][2]}"]').click()
                expect(page.locator('#gaps article')).to_have_count(4)
                reused=recommend(page.locator('[data-recommend="1"]'))
                assert reused['ranking_weights']==equipped['ranking_weights']
                # Results become stale immediately when a goal or rating changes.
                page.locator('#gaps article').first.locator('[data-gap-setting="task"]').select_option('rest')
                expect(page.locator('#recommendations')).to_be_hidden()
                page.reload()
                expect(page.locator('#gaps article')).to_have_count(4)
                expect(page.locator('#gaps article').first.locator('[data-gap-setting="task"]')).to_have_value('rest')
                page.goto(base+'/settings')
                expect(page.locator('#placesPanel')).to_be_visible()
                expect(page.locator('.rating-item')).to_have_count(2)
                expect(page.locator('[data-weight="facility"]')).to_have_value('5')
                item=page.locator(f'[data-rating-id="{central}"]');item.locator('summary').click()
                expect(item.locator('[data-rating="quiet"]')).to_have_value('0')
                expect(item.locator('[data-rating="facility"]')).to_have_value('5')
                page.locator('#appSettings summary').click()
                with page.expect_download() as download:page.locator('#exportSettings').click()
                file=Path(directory)/'settings.json';download.value.save_as(file)
                saved=json.loads(file.read_text())
                assert saved['selected']==[central,gwanjeong]
                assert set(saved)=={'version','timetable','selected','ratings','weights','gaps','visits','useHistory'}
                page.locator('#buildingQuery').fill('관정도서관');page.locator(f'[data-building="{gwanjeong}"]').uncheck()
                weight('facility',1)
                page.locator('#settingsFile').set_input_files(file)
                expect(page.locator('#selectionBadge')).to_have_text('2')
                expect(page.locator('[data-weight="facility"]')).to_have_value('5')
                page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                screenshot_dir=os.environ.get('GAP_SCREENSHOT_DIR')
                if screenshot_dir:
                    folder=Path(screenshot_dir);folder.mkdir(parents=True,exist_ok=True)
                    page.screenshot(path=str(folder/'simple-places-mobile.png'),full_page=True)
                page.locator('#scheduleTab').click()
                recommend(page.locator('[data-recommend="0"]'))
                page.locator('.result-details summary').click()
                expect(page.locator('.route-svg')).to_be_visible()
                check_map(page)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                if screenshot_dir:
                    page.screenshot(path=str(folder/'simple-result-mobile.png'),full_page=True)
                    page.set_viewport_size({'width':1280,'height':900})
                    page.evaluate('window.scrollTo(0,0)')
                    page.screenshot(path=str(folder/'simple-desktop.png'),full_page=True)
                check_visit_history(page)
                check_split_gap(page)
                check_personal_events(page)
                # A currently invalid rating must not silently use a previous score.
                page.locator('#placesTab').click()
                item=page.locator(f'[data-rating-id="{central}"]');item.locator('summary').click()
                item.locator('[data-rating="quiet"]').fill('9')
                page.locator('#usePlaces').click()
                expect(page.locator('#placesPanel')).to_be_visible()
                expect(page.locator('#recommendations')).to_be_hidden()
                # Exact 20-minute boundaries are excluded in both the grid and gap list.
                import copy
                boundary=copy.deepcopy(saved)
                ids=fixture['course_ids']
                boundary['timetable']['overrides']={
                    ids[0]:{'mode':'custom','meetings':[{'weekday':0,'start':'09:00','end':'10:00','room':'25-101'}]},
                    ids[1]:{'mode':'custom','meetings':[{'weekday':0,'start':'10:20','end':'11:20','room':'24-207'}]},
                    ids[2]:{'mode':'custom','meetings':[{'weekday':0,'start':'11:41','end':'12:40','room':'28-101'}]}}
                file.write_text(json.dumps(boundary));page.locator('#settingsFile').set_input_files(file)
                page.locator('#scheduleTab').click()
                expect(page.locator('#gaps article')).to_have_count(1)
                expect(page.locator('.week-gap')).to_have_count(1)
                expect(page.locator('.week-gap')).to_contain_text('공강')
                expect(page.locator('#gaps')).to_contain_text('21분')
                assert page.locator('.week-gap').get_attribute('aria-label').endswith('21분 공강 선택')
                expect(page.locator('.week-class')).to_have_count(3)
                # Weekends, early/late classes and overlapping lectures stay in bounds.
                boundary['timetable']['overrides'][ids[1]]['meetings'][0].update(start='09:30',end='10:30')
                boundary['timetable']['overrides'][ids[2]]['meetings']=[{'weekday':6,'start':'08:00','end':'09:00','room':'28-101'},{'weekday':6,'start':'23:00','end':'23:59','room':'28-101'}]
                file.write_text(json.dumps(boundary));page.locator('#settingsFile').set_input_files(file)
                expect(page.locator('.grid-day-label')).to_have_count(7)
                expect(page.locator('.grid-axis')).to_contain_text('08')
                expect(page.locator('.grid-axis')).to_contain_text('23')
                expect(page.locator('.week-class')).to_have_count(4)
                monday=page.locator('.grid-day-column').first.locator('.week-class')
                left,right=monday.nth(0).bounding_box(),monday.nth(1).bounding_box()
                assert left['x']+left['width']<=right['x']+1,(left,right)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                assert not errors,errors
                assert not external,external
                assert before==store.export_snapshot(),'Browser ratings mutated shared campus observations'
                browser.close()
                print('PASS visible weekly grid, >20-minute gaps, common settings on four gaps, settings route, weekends and overlaps; compact UI: two menus, actual courses/gaps, chosen buildings only, personal rating and weight rank reversal, stale results, reload/export/import, invalid ratings, mobile, offline and DB unchanged.')
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__=='__main__':main()
