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
