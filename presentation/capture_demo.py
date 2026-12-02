"""Capture the public, synthetic-preference presentation demo in a fresh DB."""
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app import Handler,open_campus_store
from playwright.sync_api import sync_playwright,expect


def main():
    assets=Path(__file__).parent/'assets'
    settings=json.loads((assets/'demo_settings.json').read_text())
    with tempfile.TemporaryDirectory() as directory:
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        server.campus_store=open_campus_store(Path(directory)/'demo.sqlite3')
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1440,'height':1000},device_scale_factor=2,locale='ko-KR')
                errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                base=f'http://127.0.0.1:{server.server_port}'
                page.goto(base)
                page.evaluate('(state)=>localStorage.setItem("gap-simple-v1",JSON.stringify(state))',settings)
                page.reload();expect(page.locator('#gaps article')).to_have_count(4)
                page.locator('.timetable-panel').screenshot(path=str(assets/'timetable.png'))
                page.locator('#gaps article').first.screenshot(path=str(assets/'duration_input.png'))
                page.locator('[data-recommend="0"]').click()
                expect(page.locator('.segment-results li')).to_have_count(2,timeout=30000)
                expect(page.locator('.segment-results')).to_contain_text('자하연식당')
                expect(page.locator('.segment-results')).to_contain_text('중앙도서관')
                page.locator('.segment-results').screenshot(path=str(assets/'result_cards.png'))
                page.locator('.best-result').screenshot(path=str(assets/'result_summary.png'))
                page.locator('.result-details summary').click()
                page.locator('.route-svg').screenshot(path=str(assets/'route_map.png'))
                assert not errors,errors
                browser.close()
        finally:server.shutdown();server.server_close();thread.join()
    print('Captured actual demo: duration input, weekly grid, result cards and retained map geometry.')


if __name__=='__main__':main()
