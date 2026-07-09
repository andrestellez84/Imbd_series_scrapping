import time
import pandas as pd
from playwright.sync_api import sync_playwright
from tabulate import tabulate

import re

def parse_vote_count(vote_str):
    """Parses a vote count string like (2.6M) or (174K) into an integer."""
    if not vote_str:
        return 0
    cleaned = vote_str.strip('() \xa0\n\t').replace(',', '')
    if not cleaned:
        return 0
    cleaned = cleaned.upper()
    try:
        if cleaned.endswith('M'):
            val = float(cleaned[:-1]) * 1000000
            return int(val)
        elif cleaned.endswith('K'):
            val = float(cleaned[:-1]) * 1000
            return int(val)
        else:
            return int(float(cleaned))
    except ValueError:
        return 0

def get_series_links(page, url, max_items=None):
    """Fetches the top TV series URLs, Titles, Ratings, and Vote counts from IMDb."""
    print(f"Fetching list from {url}")
    for attempt in range(3):
        # Increased timeout to 60s for main page
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            
            # Check for WAF
            if page.locator('#challenge-container').count() > 0:
                print("Hit WAF captcha on list page. Reloading...")
                page.wait_for_timeout(3000)
                page.reload(wait_until="domcontentloaded")
            
            # Wait for the first elements to load
            page.wait_for_selector('ul.ipc-metadata-list', timeout=15000)
            break
        except Exception as e:
            print(f"Error loading list page (attempt {attempt+1}): {e}")
    
    # Extract links and titles
    items_locator = page.locator('ul.ipc-metadata-list li.ipc-metadata-list-summary-item')
    
    # Try to load all 250 by clicking "50 more" button
    import time
    while items_locator.count() < (max_items or 250):
        try:
            # Scroll down slowly to trigger lazy loading of "50 more" button
            for _ in range(3):
                page.keyboard.press('PageDown')
                time.sleep(0.5)
                
            btn = page.locator('button.ipc-see-more__button')
            # Wait for button to be visible but don't crash if it isn't
            if btn.is_visible():
                btn.click()
                print(f"  Loaded {items_locator.count()} items. Clicking for more...")
                # Wait for loading spinner to disappear
                page.wait_for_selector('.ipc-spinner', state='hidden', timeout=10000)
            else:
                # If we're at the bottom and no button, maybe we hit the WAF block
                # Break to return what we have
                break
        except Exception as e:
            print(f"  Pagination error: {e}")
            break
            
    items = items_locator.all()
    results = []
    for item in items:
        link_el = item.locator('a.ipc-title-link-wrapper')
        title_text = link_el.text_content().strip() if link_el.count() else ""
        if not title_text:
            continue
            
        href = link_el.get_attribute('href')
        if not href:
            continue
            
        # Clean title (e.g., "1. Breaking Bad" -> "Breaking Bad")
        if '. ' in title_text:
            title_text = title_text.split('. ', 1)[1]
            
        full_url = f"https://www.imdb.com{href.split('?')[0]}"
        
        # Extract Rating and Vote Count
        rating_el = item.locator('span.ipc-rating-star--rating')
        rating_val = float(rating_el.text_content().strip()) if rating_el.count() else 0.0
        
        votes_el = item.locator('span.ipc-rating-star--voteCount')
        votes_text = votes_el.text_content().strip() if votes_el.count() else ""
        votes_val = parse_vote_count(votes_text)
        
        results.append({
            "title": title_text,
            "url": full_url,
            "rating": rating_val,
            "votes": votes_val
        })
        
        if max_items and len(results) >= max_items:
            break
            
    return results

def get_series_details(page, url):
    """Visits a series page and extracts the number of episodes and episode duration."""
    
    for attempt in range(3):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=15000)
            # check if WAF page
            if page.locator('#challenge-container').count() > 0:
                print("Hit WAF captcha. Waiting and reloading...")
                page.wait_for_timeout(2000)
                page.reload(wait_until="domcontentloaded", timeout=15000)
            break # Success
        except Exception as e:
            pass
    
    episodes = 0
    duration_min = 0.0
    release_year = 0
    original_title = None
    
    try:
        nd = page.locator('script#__NEXT_DATA__').text_content()
        if nd:
            import json
            d = json.loads(nd)
            try:
                # Main title original text
                orig = d.get('props', {}).get('pageProps', {}).get('aboveTheFoldData', {}).get('originalTitleText', {})
                if orig and isinstance(orig, dict) and 'text' in orig:
                    original_title = orig['text']
            except: pass
            
            try:
                # Episodes
                if episodes == 0:
                    eps_obj = d.get('props', {}).get('pageProps', {}).get('mainColumnData', {}).get('episodes', {}).get('episodes', {})
                    if eps_obj and isinstance(eps_obj, dict) and 'total' in eps_obj:
                        episodes = int(eps_obj['total'])
            except: pass
            
            try:
                # Duration
                if duration_min == 0.0:
                    runtime_obj = d.get('props', {}).get('pageProps', {}).get('aboveTheFoldData', {}).get('runtime', {})
                    if runtime_obj and isinstance(runtime_obj, dict) and 'seconds' in runtime_obj:
                        duration_min = float(runtime_obj['seconds']) / 60.0
            except: pass
            
            try:
                # Release Year
                if release_year == 0:
                    ry_obj = d.get('props', {}).get('pageProps', {}).get('aboveTheFoldData', {}).get('releaseYear', {})
                    if ry_obj and isinstance(ry_obj, dict) and 'year' in ry_obj:
                        release_year = int(ry_obj['year'])
            except: pass
    except Exception as e:
        pass
        
    # Fallback to calculating from individual episodes if missing duration
    if duration_min == 0.0 and episodes > 0:
        print(f"Duration missing for {url}. Attempting fallback calculation...")
        duration_min = get_fallback_duration(page, url)
        
    return episodes, duration_min, original_title, release_year

def get_fallback_duration(page, series_url):
    """Visits individual episode pages to calculate the average duration of the first 5 episodes."""
    import json
    episodes_url = series_url.rstrip('/') + '/episodes/'
    
    # Step 1: Get episode IDs from the episodes list page JSON
    episode_ids = []
    try:
        page.goto(episodes_url, wait_until="domcontentloaded", timeout=15000)
        nd = page.locator('script#__NEXT_DATA__').text_content()
        if nd:
            d = json.loads(nd)
            section = d.get('props', {}).get('pageProps', {}).get('contentData', {}).get('section', {})
            items = section.get('episodes', {}).get('items', [])
            for item in items[:5]:
                ep_id = item.get('id', '')
                if ep_id:
                    episode_ids.append(ep_id)
    except Exception:
        pass
    
    if not episode_ids:
        return 0.0
    
    # Step 2: Visit each episode page and extract runtime from its JSON
    durations = []
    for ep_id in episode_ids:
        try:
            ep_url = f"https://www.imdb.com/title/{ep_id}/"
            page.goto(ep_url, wait_until="domcontentloaded", timeout=15000)
            nd = page.locator('script#__NEXT_DATA__').text_content()
            if nd:
                d = json.loads(nd)
                runtime_obj = d.get('props', {}).get('pageProps', {}).get('aboveTheFoldData', {}).get('runtime', {})
                if runtime_obj and isinstance(runtime_obj, dict) and 'seconds' in runtime_obj:
                    durations.append(float(runtime_obj['seconds']) / 60.0)
        except Exception:
            pass
    
    if durations:
        avg = sum(durations) / len(durations)
        print(f"  Avg duration: {avg:.1f} min from {len(durations)} eps")
        return round(avg, 1)
    return 0.0

def scrape_imdb(limit=250):
    url = "https://www.imdb.com/chart/toptv/?ref_=chttvtp_nv_menu"
    
    data = []
    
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
        series_list = get_series_links(page, url, max_items=limit)
        
        total_items = len(series_list)
        print(f"\nIniciando recolección de {total_items} series...")
        
        import sys
        
        for i, s in enumerate(series_list):
            title = s['title']
            
            # Progress bar
            progress = (i + 1) / total_items
            bar_len = 30
            filled_len = int(bar_len * progress)
            bar = '#' * filled_len + '-' * (bar_len - filled_len)
            
            msg = f"\r[{bar}] {i+1}/{total_items} Procesando: {title[:35]:<35}"
            try:
                sys.stdout.write(msg)
            except UnicodeEncodeError:
                # Fallback to safe encoding replacement on Windows console
                sys.stdout.write(msg.encode('ascii', errors='replace').decode('ascii'))
            sys.stdout.flush()
            
            episodes, duration_min, orig_title, release_year = get_series_details(page, s['url'])
            
            # Safety net: if everything is zero, WAF likely blocked all attempts — retry once after pause
            if episodes == 0 and duration_min == 0.0 and release_year == 0:
                import time
                time.sleep(5)
                episodes, duration_min, orig_title, release_year = get_series_details(page, s['url'])
            
            final_title = orig_title if orig_title else s['title']
            # Clean semicolons to prevent CSV column shifts in regional Excel configurations
            final_title = final_title.replace(';', ':')
            
            total_duration = episodes * duration_min
            
            data.append({
                "Título": final_title,
                "Año de emisión": release_year,
                "Calificación": s['rating'],
                "Cantidad de Votos": s['votes'],
                "Cantidad de Episodios": episodes,
                "Duración de Episodio (min)": duration_min,
                "Duración Total (min)": total_duration
            })
            
        print("\n¡Completado!")
        browser.close()
        
    df = pd.DataFrame(data)
    
    # Excel-like math operations:
    # a. Calif_pond = SUMA.PRODUCTO(C:C, D:D)/SUMA(D:D)
    calif_pond = (df['Calificación'] * df['Cantidad de Votos']).sum() / df['Cantidad de Votos'].sum()
    
    # b. calif_max = MAX(C:C)
    calif_max = df['Calificación'].max()
    
    # c. norm_calif = 100 * (C - Calif_pond) / (calif_max - Calif_pond)
    df['norm_calif'] = 100 * (df['Calificación'] - calif_pond) / (calif_max - calif_pond)
    
    # d. Final_calif = norm_calif * D
    df['Final_calif'] = df['norm_calif'] * df['Cantidad de Votos']
    
    # e. Ranking Calificaciones (1 la mejor, 250 la peor)
    df['Ranking Calificaciones'] = df['Final_calif'].rank(ascending=False, method='min').astype(int)
    
    # f. Ranking Duraciones (1 la más corta, 250 la más larga)
    df['Ranking Duraciones'] = df['Duración Total (min)'].rank(ascending=True, method='min').astype(int)
    
    # g. Ranking Final (promedio de los dos anteriores)
    df['Ranking Final'] = (df['Ranking Calificaciones'] + df['Ranking Duraciones']) / 2
    
    # Organizar de forma ascendente por Ranking Final
    df = df.sort_values(by="Ranking Final", ascending=True)
    
    # h. Seleccionar y ordenar las columnas requeridas
    columns_to_keep = [
        "Ranking Final",
        "Título",
        "Año de emisión",
        "Calificación",
        "Ranking Calificaciones",
        "Duración Total (min)",
        "Ranking Duraciones"
    ]
    df = df[columns_to_keep]
    
    df.to_csv("imdb_top_tv_all.csv", index=False)
    print("\nResultados guardados en imdb_top_tv_all.csv")
    
    # Print a preview
    print("\nTop 5 (Mejor Ranking Final):")
    print(tabulate(df.head(5), headers='keys', tablefmt='psql', showindex=False))
    
    return df

if __name__ == "__main__":
    # Fetch all 250 items
    df = scrape_imdb(limit=250)
    print("\nRESULTADOS (Primeros 10 de la tabla completa):\n")
    print(tabulate(df.head(10), headers='keys', tablefmt='grid'))
    print(f"\nTotal exportado: {len(df)} elementos.")
    df.to_csv('imdb_top_tv_all.csv', index=False)
