import pytest
from playwright.sync_api import sync_playwright
import pandas as pd
from scraper import get_series_links, get_series_details

@pytest.fixture(scope="module")
def browser_page():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--disable-infobars',
                '--window-size=1920,1080',
            ]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
            locale="en-US",
            viewport={'width': 1920, 'height': 1080}
        )
        page = context.new_page()
        yield page
        browser.close()

def test_get_series_links(browser_page):
    url = "https://www.imdb.com/chart/toptv/?ref_=chttvtp_nv_menu"
    # test getting just top 2 items
    links = get_series_links(browser_page, url, max_items=2)
    
    assert len(links) == 2
    assert "title" in links[0]
    assert "url" in links[0]
    assert "rating" in links[0]
    assert "votes" in links[0]
    assert "imdb.com/title/" in links[0]["url"]

def test_get_series_details_planeta_tierra(browser_page):
    # Planeta Tierra II / Planet Earth II (tt5491994)
    url = "https://www.imdb.com/title/tt5491994/"
    episodes, duration, title, year = get_series_details(browser_page, url)
    
    assert episodes == 6
    assert type(duration) == float
    assert duration > 0

def test_get_series_details_chernobyl(browser_page):
    # Chernobyl (tt7366338) - 5 episodes
    url = "https://www.imdb.com/title/tt7366338/"
    episodes, duration, title, year = get_series_details(browser_page, url)
    
    assert episodes == 5
    assert type(duration) == float
    assert duration > 0

def test_get_series_details_breaking_bad(browser_page):
    # Breaking Bad (tt0903747)
    url = "https://www.imdb.com/title/tt0903747/"
    episodes, duration, title, year = get_series_details(browser_page, url)
    
    assert episodes == 62
    assert type(duration) == float
    assert duration > 0
