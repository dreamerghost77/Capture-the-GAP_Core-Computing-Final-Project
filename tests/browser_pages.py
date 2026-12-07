"""A real GitHub-project-path static server; no Python APIs and no external services."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from build_pages import build
from playwright.sync_api import sync_playwright, expect
from personal_flow import check_map, check_personal_events, check_split_gap, check_visit_history


def main():
    fixture=json.loads((ROOT/'tests/campus_auto_fixture.json').read_text())
    with tempfile.TemporaryDirectory() as directory:
        project='Capture-the-GAP_Core-Computing-Final-Project'
        site=Path(directory)/project;build(site)
        class StaticHandler(SimpleHTTPRequestHandler):
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(StaticHandler,directory=directory))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True,executable_path=shutil.which('chromium'),args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1280,'height':900})
                base=f'http://127.0.0.1:{server.server_port}/{project}/'
                errors,requests,bad=[],[],[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
                page.on('request',lambda r:requests.append((r.method,r.url)))
                page.on('response',lambda r:bad.append((r.status,r.url)) if r.status>=400 else None)
                def route(r):
                    if r.request.url.startswith(base):r.continue_()
                    else:errors.append('External/root request: '+r.request.url);r.abort()
                page.route('**/*',route)
                page.goto(base)
                for code,cid in zip(fixture['search_codes'],fixture['course_ids']):
                    page.locator('#courseQuery').fill(code)
                    page.locator(f'[data-add-course="{cid}"]').click()
                    expect(page.locator('#myCourses')).to_contain_text(code)
                expect(page.locator('.week-class')).to_have_count(6)
                expect(page.locator('#gaps article')).to_have_count(4)
                page.locator('[data-recommend="0"]').click()
                expect(page.locator('#placesPanel')).to_be_visible()
                assert page.url==base+'?view=settings'
                for name in ['중앙도서관','관정도서관']:
                    page.locator('#buildingQuery').fill(name)
                    page.locator('#buildingList input[type="checkbox"]').check()
                for item in page.locator('.rating-item').all():
                    item.locator('summary').click()
                    name=item.locator('summary').inner_text()
                    item.locator('[data-rating="quiet"]').fill('5' if '관정' in name else '0')
                    item.locator('[data-rating="facility"]').fill('0' if '관정' in name else '5')
                def weight(key,value):
                    page.locator(f'[data-weight="{key}"]').evaluate('(el,value)=>{el.value=value;el.dispatchEvent(new Event("input",{bubbles:true}));}',str(value))
                for key in ['quiet','uncrowded','facility','preference','travel']:weight(key,5 if key=='quiet' else 0)
                page.locator('#usePlaces').click()
                page.locator('[data-recommend="0"]').click()
                expect(page.locator('.best-result')).to_contain_text('관정도서관')
                page.locator('#placesTab').click();weight('quiet',0);weight('facility',5)
                page.reload()
                expect(page.locator('#placesPanel')).to_be_visible()
                expect(page.locator('[data-weight="facility"]')).to_have_value('5')
                expect(page.locator('.rating-item')).to_have_count(2)
                page.locator('#usePlaces').click()
                expect(page.locator('#gaps article')).to_have_count(4)
                for i in range(4):
                    page.locator(f'[data-recommend="{i}"]').click()
                    expect(page.locator('.best-result')).to_contain_text('중앙도서관')
                page.locator('.result-details summary').click()
                expect(page.locator('.route-svg')).to_be_visible()
                check_map(page)
                page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                check_visit_history(page)
                check_split_gap(page)
                check_personal_events(page)
                # Settings URLs are query-based so refreshes never require rewrites.
                page.goto(base+'?view=settings')
                expect(page.locator('.rating-item')).to_have_count(2)
                assert not errors,errors
                assert not bad,bad
                assert requests and all(method=='GET' for method,_ in requests),requests
                assert all('/api/' not in url for _,url in requests),requests
                browser.close()
                print('PASS GitHub Pages: project subpath, static GETs only, real timetable/grid, personal rank changes, shared settings/reload, all gaps, route diagram, mobile; no backend, CDN, missing assets or browser errors.')
        finally:server.shutdown();server.server_close();thread.join()


if __name__=='__main__':main()
