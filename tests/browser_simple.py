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
                # No building is silently selected for the user.
                page.locator('[data-recommend="0"]').click()
                expect(page.locator('#placesPanel')).to_be_visible()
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
                    assert all(x['activity_minutes']>=20 and x['arrival_next']<=745.00001 for x in data['ranked_plans'])
                    expect(page.locator('#recommendations')).to_be_visible()
                    return data
                focused=recommend(page.locator('#usePlaces'))
                assert focused['ranked_plans'][0]['place_id']==gwanjeong,focused
                expect(page.locator('.best-result')).to_contain_text('관정도서관')
                page.locator('#placesTab').click()
                weight('quiet',0);weight('facility',5)
                equipped=recommend(page.locator('#usePlaces'))
                assert equipped['ranked_plans'][0]['place_id']==central,equipped
                expect(page.locator('.best-result')).to_contain_text('중앙도서관')
                # Results become stale immediately when a goal or rating changes.
                page.locator('#gaps article').first.locator('[data-gap-setting="task"]').select_option('rest')
                expect(page.locator('#recommendations')).to_be_hidden()
                page.reload()
                expect(page.locator('#gaps article')).to_have_count(4)
                expect(page.locator('#gaps article').first.locator('[data-gap-setting="task"]')).to_have_value('rest')
                page.locator('#placesTab').click()
                expect(page.locator('[data-weight="facility"]')).to_have_value('5')
                item=page.locator(f'[data-rating-id="{central}"]');item.locator('summary').click()
                expect(item.locator('[data-rating="quiet"]')).to_have_value('0')
                expect(item.locator('[data-rating="facility"]')).to_have_value('5')
                page.locator('#appSettings summary').click()
                with page.expect_download() as download:page.locator('#exportSettings').click()
                file=Path(directory)/'settings.json';download.value.save_as(file)
                saved=json.loads(file.read_text())
                assert saved['selected']==[central,gwanjeong]
                assert set(saved)=={'version','timetable','selected','ratings','weights','gaps'}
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
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                if screenshot_dir:
                    page.screenshot(path=str(folder/'simple-result-mobile.png'),full_page=True)
                    page.set_viewport_size({'width':1280,'height':900})
                    page.screenshot(path=str(folder/'simple-desktop.png'),full_page=True)
                # A currently invalid rating must not silently use a previous score.
                page.locator('#placesTab').click()
                item=page.locator(f'[data-rating-id="{central}"]');item.locator('summary').click()
                item.locator('[data-rating="quiet"]').fill('9')
                page.locator('#usePlaces').click()
                expect(page.locator('#placesPanel')).to_be_visible()
                expect(page.locator('#recommendations')).to_be_hidden()
                assert not errors,errors
                assert not external,external
                assert before==store.export_snapshot(),'Browser ratings mutated shared campus observations'
                browser.close()
                print('PASS compact UI: two menus, actual courses/gaps, chosen buildings only, personal rating and weight rank reversal, stale results, reload/export/import, invalid ratings, mobile, offline and DB unchanged.')
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__=='__main__':main()
