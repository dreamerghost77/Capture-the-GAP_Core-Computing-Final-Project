"""Shared UI assertions for the local server and the Pages worker."""
from playwright.sync_api import expect


def check_map(page):
    expect(page.locator('.route-map-building').first).to_be_attached()
    expect(page.locator('.route-map-road').first).to_be_attached()
    count=page.locator('.route-map-building').count()
    assert count>0
    assert 'NaN' not in page.locator('.route-svg').inner_html()
    page.locator('[data-map-extent="campus"]').click()
    expect(page.locator('[data-map-extent="campus"]')).to_have_attribute('aria-pressed','true')
    assert page.locator('.route-map-building').count()>=count
    page.locator('[data-map-extent="route"]').click()


def check_personal_events(page):
    # Run with the original three-course fixture, before any boundary overrides.
    page.locator('#scheduleTab').click()
    expect(page.locator('#gaps article')).to_have_count(4)
    expect(page.locator('[data-gap-setting="task"]').first.locator('option')).to_have_count(9)
    page.locator('[data-gap-setting="task"]').first.select_option('meal')
    page.reload()
    expect(page.locator('[data-gap-setting="task"]').first).to_have_value('meal')
    page.locator('[data-event-preset="lunch"]').click()
    page.locator('#eventStart').fill('11:20');page.locator('#eventEnd').fill('11:40')
    for day in [1,3,4]:page.locator(f'[data-event-day][value="{day}"]').uncheck()
    page.locator('#eventForm button[type="submit"]').click()
    expect(page.locator('.personal-block')).to_have_count(2)
    expect(page.locator('#gaps article')).to_have_count(6)
    expect(page.locator('#gaps')).to_contain_text('앞뒤 수업·일정의 장소')
    assert page.locator('[data-recommend][disabled]').count()==4
    # Editing the grid block preserves the event ID and makes adjacent gaps routable.
    page.locator('.personal-block').first.click()
    page.locator('#eventTitle').fill('친구와 점심')
    place=page.locator('#eventPlace option').nth(1).get_attribute('value')
    page.locator('#eventPlace').select_option(place)
    page.locator('#eventForm button[type="submit"]').click()
    expect(page.locator('#personalCount')).to_have_text('1개')
    expect(page.locator('.personal-block').first).to_contain_text('친구와 점심')
    expect(page.locator('[data-recommend][disabled]')).to_have_count(0)
    page.reload()
    expect(page.locator('.personal-block')).to_have_count(2)
    page.locator('[data-event-preset="dinner"]').click()
    expect(page.locator('#eventStart')).to_have_value('18:00')
    page.locator('#cancelEvent').click()
    page.locator('[data-delete-event]').click()
    expect(page.locator('.personal-block')).to_have_count(0)
    expect(page.locator('#gaps article')).to_have_count(4)


def check_split_gap(page):
    import json
    import os
    from pathlib import Path
    row=page.locator('#gaps article').first
    original=row.locator('[data-gap-setting="task"]').input_value()
    row.locator('[data-split-gap]').click()
    expect(row.locator('[data-segment]')).to_have_count(2)
    expect(row.locator('[data-segment-minutes]')).to_have_count(2)
    expect(row.locator('[data-segment-end]')).to_have_count(0)
    row.locator('[data-segment-minutes]').first.fill('35')
    row.locator('[data-segment-minutes]').first.dispatch_event('change')
    expect(row.locator('.segment-error')).to_contain_text('15분 남았습니다')
    row.locator('[data-fill-segment]').click()
    expect(row.locator('[data-segment-minutes]').last).to_have_value('65')
    row.locator('[data-segment-task]').first.select_option('meal')
    row.locator('[data-segment-task]').last.select_option('study')
    row.locator('[data-add-segment]').click()
    expect(row.locator('[data-segment]')).to_have_count(3)
    for index,value in [(1,'30'),(2,'35')]:
        row.locator('[data-segment-minutes]').nth(index).fill(value)
        row.locator('[data-segment-minutes]').nth(index).dispatch_event('change')
    row.locator('[data-segment-task]').last.select_option('group')
    expect(row.locator('.segment-total')).to_contain_text('총 100분 / 공강 100분 · 배분 완료')
    page.reload()
    expect(row.locator('[data-segment]')).to_have_count(3)
    expect(row.locator('[data-segment-minutes]').first).to_have_value('35')
    expect(row.locator('[data-segment-task]').first).to_have_value('meal')
    stored=page.evaluate('JSON.parse(localStorage.getItem("gap-simple-v1"))')
    saved=next(v for v in stored['gaps'].values() if 'segments' in v)
    assert [s['minutes'] for s in saved['segments']]==[35,30,35]
    # Import an older backup containing end times; valid selections migrate losslessly.
    import copy
    legacy=copy.deepcopy(stored);legacy['version']=1
    gap_id=row.get_attribute('data-gap-id')
    legacy['gaps'][gap_id]['segments']=[{'end_time':end,'task':task} for end,task in [('11:25','meal'),('11:55','study'),('12:30','group')]]
    page.locator('#settingsFile').set_input_files({'name':'legacy.json','mimeType':'application/json','buffer':json.dumps(legacy).encode()})
    expect(page.locator('#notice')).to_contain_text('설정을 불러왔어요.')
    expect(row.locator('[data-segment-minutes]').first).to_have_value('35')
    page.reload()
    expect(row.locator('[data-segment-minutes]').last).to_have_value('35')
    migrated=page.evaluate('JSON.parse(localStorage.getItem("gap-simple-v1"))')
    assert [s['minutes'] for s in migrated['gaps'][gap_id]['segments']]==[35,30,35]
    row.locator('[data-recommend]').click()
    expect(page.locator('.segment-results li')).to_have_count(3,timeout=30000)
    expect(page.locator('.segment-results li').first).to_contain_text('식사')
    expect(page.locator('.segment-results li').nth(1)).to_contain_text('집중 공부')
    expect(page.locator('.segment-results li').last).to_contain_text('팀플')
    page.locator('.result-details summary').click();check_map(page)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
    if os.environ.get('GAP_SCREENSHOT_DIR'):
        page.screenshot(path=str(Path(os.environ['GAP_SCREENSHOT_DIR'])/'split-result.png'),full_page=True)
    # Impossible intervals return a useful explanation and never partial results.
    row.locator('[data-segment-minutes]').first.fill('1')
    row.locator('[data-segment-minutes]').first.dispatch_event('change')
    expect(page.locator('#recommendations')).to_be_hidden()
    row.locator('[data-fill-segment]').click()
    row.locator('[data-recommend]').click()
    expect(page.locator('#recommendations')).to_contain_text('1번째 구간',timeout=30000)
    expect(page.locator('.segment-results li')).to_have_count(0)
    row.locator('[data-segment-minutes]').first.fill('50')
    row.locator('[data-segment-minutes]').first.dispatch_event('change')
    expect(row.locator('.segment-error')).to_contain_text('49분 초과')
    row.locator('[data-remove-segment]').first.click()
    expect(row.locator('[data-segment]')).to_have_count(2)
    row.locator('[data-unsplit-gap]').click()
    expect(row.locator('[data-segment]')).to_have_count(0)
    expect(row.locator('[data-gap-setting="task"]')).to_have_value(original)


def check_visit_history(page):
    """Real UI history persistence, purpose isolation, toggle and deletion."""
    original = page.evaluate('localStorage.getItem("gap-simple-v1")')
    page.locator('#placesTab').click()
    page.locator('#visitPlace').select_option(index=0)
    ident = page.locator('#visitPlace').input_value()
    page.locator('#visitTask').select_option('study')
    page.locator('#visitRating').fill('5')
    page.locator('#visitForm button').click()
    saved = page.evaluate('JSON.parse(localStorage.getItem("gap-simple-v1"))')
    assert saved['visits'][-1]['place_id'] == ident
    assert saved['visits'][-1]['rating'] == 5
    # A second building gets a low observation; preference-only ranking must favor the first.
    page.locator('#visitPlace').select_option(index=1)
    page.locator('#visitRating').fill('0')
    page.locator('#visitForm button').click()
    for key in ['quiet','uncrowded','facility','preference','travel']:
        page.locator(f'[data-weight="{key}"]').evaluate('(el,v)=>{el.value=v;el.dispatchEvent(new Event("input",{bubbles:true}));}', '5' if key=='preference' else '0')
    page.locator('#scheduleTab').click()
    page.locator('[data-gap-setting="task"]').first.select_option('study')
    page.locator('[data-recommend="0"]').click()
    expect(page.locator('.best-result')).to_be_visible()
    name = page.evaluate('(id)=>document.querySelector(`#visitPlace option[value="${id}"]`).textContent', ident)
    # The result uses a plain building name, whereas the selector also contains its number.
    expect(page.locator('.best-result h3')).to_contain_text(name.split(' · ')[-1])
    page.reload()
    page.locator('#placesTab').click()
    expect(page.locator('#visitList')).to_contain_text('만족도 5/5')
    page.locator('#useHistory').uncheck()
    assert page.evaluate('JSON.parse(localStorage.getItem("gap-simple-v1")).useHistory') is False
    page.locator('details').filter(has=page.locator('#visitList')).locator('summary').click()
    page.locator('#visitList [data-delete-visit]').first.click()
    page.locator('#visitList [data-delete-visit]').first.click()
    expect(page.locator('#visitList')).to_contain_text('아직 기록이 없어요')
    page.evaluate('(value)=>localStorage.setItem("gap-simple-v1",value)', original)
    page.reload()
    page.locator('#scheduleTab').click()
