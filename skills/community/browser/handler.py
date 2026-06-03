import sys
import os
import random
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright
from playwright_stealth import stealth_async
import re

root_dir = Path(__file__).resolve().parent.parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

UAS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Edge/114.0.1823.58",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/115.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:109.0) Gecko/20100101 Firefox/115.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/113.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.5 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/112.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36"
]

async def random_delay():
    await asyncio.sleep(random.uniform(0.5, 2.0))

async def setup_page(browser):
    context = await browser.new_context(
        user_agent=random.choice(UAS),
        viewport={'width': random.randint(1200, 1920), 'height': random.randint(700, 1080)},
        locale="en-US,en;q=0.9",
        extra_http_headers={"Accept-Language": "en-US,en;q=0.9"}
    )
    page = await context.new_page()
    await stealth_async(page)
    return context, page

async def fetch_url(url: str) -> str:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context, page = await setup_page(browser)
        try:
            await random_delay()
            await page.goto(url, wait_until="networkidle")
            
            # Remove scripts, styles, navs
            await page.evaluate("""
                document.querySelectorAll('script, style, nav, footer, header, noscript').forEach(el => el.remove());
            """)
            
            text = await page.evaluate("document.body.innerText")
            text = re.sub(r'\n+', '\n', text).strip()
            return text[:8000]
        except Exception as e:
            return f"Error fetching {url}: {e}"
        finally:
            await browser.close()

async def summarize_url(url: str) -> str:
    # helm.py will automatically summarize the raw text if presented
    return await fetch_url(url)

async def search_web(query: str, num_results: int = 5) -> list[dict]:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context, page = await setup_page(browser)
        try:
            await random_delay()
            search_url = f"https://duckduckgo.com/html/?q={query}"
            await page.goto(search_url, wait_until="networkidle")
            
            results = []
            elements = await page.query_selector_all('.result')
            for el in elements[:num_results]:
                title_el = await el.query_selector('.result__title .result__a')
                snippet_el = await el.query_selector('.result__snippet')
                if title_el and snippet_el:
                    title = await title_el.inner_text()
                    url = await title_el.get_attribute('href')
                    snippet = await snippet_el.inner_text()
                    results.append({
                        "title": title.strip(),
                        "url": url,
                        "snippet": snippet.strip()
                    })
            return results
        except Exception as e:
            return [{"title": "Error", "url": "", "snippet": str(e)}]
        finally:
            await browser.close()

async def screenshot_url(url: str, save_path: str) -> str:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context, page = await setup_page(browser)
        try:
            await random_delay()
            await page.goto(url, wait_until="networkidle")
            
            screenshots_dir = root_dir / "storage" / "screenshots"
            screenshots_dir.mkdir(parents=True, exist_ok=True)
            
            safe_name = os.path.basename(save_path)
            if not safe_name.endswith('.png'):
                safe_name += '.png'
                
            full_path = screenshots_dir / safe_name
            await page.screenshot(path=str(full_path), full_page=True)
            return str(full_path)
        except Exception as e:
            return f"Error capturing screenshot: {e}"
        finally:
            await browser.close()
