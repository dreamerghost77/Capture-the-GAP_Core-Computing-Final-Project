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
    expect(row.locator('[data-segment-end]').last).to_have_attribute('readonly','')
    row.locator('[data-segment-end]').first.fill('11:25')
    row.locator('[data-segment-end]').first.dispatch_event('change')
    row.locator('[data-segment-task]').first.select_option('meal')
    row.locator('[data-segment-task]').last.select_option('study')
    row.locator('[data-add-segment]').click()
    expect(row.locator('[data-segment]')).to_have_count(3)
    row.locator('[data-segment-end]').nth(1).fill('11:55')
    row.locator('[data-segment-end]').nth(1).dispatch_event('change')
    row.locator('[data-segment-task]').last.select_option('group')
    page.reload()
    expect(row.locator('[data-segment]')).to_have_count(3)
    expect(row.locator('[data-segment-end]').first).to_have_value('11:25')
    expect(row.locator('[data-segment-task]').first).to_have_value('meal')
    # The browser backup contains all user time boundaries and purposes.
    stored=page.evaluate('JSON.parse(localStorage.getItem("gap-simple-v1"))')
    saved=next(v for v in stored['gaps'].values() if 'segments' in v)
    assert [s['end_time'] for s in saved['segments']]==['11:25','11:55','12:30']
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
    row.locator('[data-segment-end]').first.fill('10:51')
    row.locator('[data-segment-end]').first.dispatch_event('change')
    expect(page.locator('#recommendations')).to_be_hidden()
    row.locator('[data-recommend]').click()
    expect(page.locator('#recommendations')).to_contain_text('1번째 구간',timeout=30000)
    expect(page.locator('.segment-results li')).to_have_count(0)
    row.locator('[data-segment-end]').first.fill('12:00')
    row.locator('[data-segment-end]').first.dispatch_event('change')
    expect(row.locator('.segment-error')).to_be_visible()
    row.locator('[data-remove-segment]').first.click()
    expect(row.locator('[data-segment]')).to_have_count(2)
    row.locator('[data-unsplit-gap]').click()
    expect(row.locator('[data-segment]')).to_have_count(0)
    expect(row.locator('[data-gap-setting="task"]')).to_have_value(original)
