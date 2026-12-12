"""
core/WebAgent.py — J.A.R.V.I.S Autonomous Web Action Agent
Performs browser-driven tasks via Playwright and HTTP engines:
- Flight route and pricing lookups
- E-commerce searches (Amazon, electronics, etc.)
- Autonomous URL browsing, article extraction, and page summarization
"""

import os
import sys
import re
import urllib.parse
import webbrowser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.services.model import generate_sync


def _llm_extract(prompt: str, content: str) -> str:
    """Uses LLM to summarize or extract key web information."""
    sys_prompt = (
        "You are JARVIS, an autonomous web intelligence agent. "
        "Summarize the requested information in 2 to 3 concise, complete plain-English sentences. "
        "Do NOT use markdown tables, asterisks, bullet points, or headings. "
        "Always address the user as Sir."
    )
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": f"Task: {prompt}\n\nWeb Data:\n{content[:3000]}"}
    ]
    try:
        ans, _, _ = generate_sync(messages, temperature=0.1)
        return ans.strip()
    except Exception as e:
        return f"[WebAgent LLM]: {e}"


def search_amazon(query: str, max_price: int = None, max_results: int = 3, open_browser: bool = True) -> str:
    """
    Search Amazon India / Global for products matching query.
    Extracts top product links and opens them if requested.
    """
    clean_q = re.sub(r"^(search amazon for|search amazon|amazon search|find on amazon)\s*", "", query, flags=re.IGNORECASE).strip()
    encoded = urllib.parse.quote(clean_q)
    url = f"https://www.amazon.in/s?k={encoded}"
    if max_price:
        url += f"&high-price={max_price}"

    opened_msg = ""
    if open_browser:
        webbrowser.open(url)
        opened_msg = f"Opened live results in your browser, Sir: {url}\n"

    # Try headless fetch with Playwright if available
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page.goto(url, timeout=15000, wait_until="domcontentloaded")
            items = page.locator("div[data-component-type='s-search-result']").all()[:max_results]
            results = []
            for idx, item in enumerate(items, 1):
                try:
                    title = item.locator("h2 span").inner_text(timeout=2000)
                    price = item.locator(".a-price-whole").inner_text(timeout=1000)
                    rating = item.locator(".a-icon-alt").inner_text(timeout=1000)
                    results.append(f"{idx}. {title[:80]}... — ₹{price} ({rating})")
                except Exception:
                    continue
            browser.close()

            if results:
                return (
                    f"Found top matching products on Amazon for '{clean_q}', Sir:\n"
                    + "\n".join(results)
                    + f"\n\n{opened_msg}"
                )
    except Exception:
        # Fallback to requests + BeautifulSoup if Playwright is not installed
        try:
            import requests
            from bs4 import BeautifulSoup
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept-Language": "en-IN,en;q=0.9",
            }
            resp = requests.get(url, headers=headers, timeout=10)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                items = soup.select("div[data-component-type='s-search-result']")[:max_results]
                results = []
                for idx, item in enumerate(items, 1):
                    t_el = item.select_one("h2 span")
                    p_el = item.select_one(".a-price-whole")
                    if t_el:
                        price_txt = f" — ₹{p_el.get_text(strip=True)}" if p_el else ""
                        results.append(f"{idx}. {t_el.get_text(strip=True)[:80]}{price_txt}")
                if results:
                    return (
                        f"Found top matching products on Amazon for '{clean_q}', Sir:\n"
                        + "\n".join(results)
                        + f"\n\n{opened_msg}"
                    )
        except Exception:
            pass

    return f"Amazon search dispatched for '{clean_q}', Sir.\n{opened_msg}"


def search_flights(origin: str, destination: str, date: str = None) -> str:
    """
    Searches Google Flights for routes between origin and destination.
    """
    orig_clean = origin.strip().title()
    dest_clean = destination.strip().title()
    query_str = f"flights from {orig_clean} to {dest_clean}"
    if date:
        query_str += f" on {date}"

    encoded = urllib.parse.quote(query_str)
    url = f"https://www.google.com/travel/flights?q={encoded}"
    webbrowser.open(url)

    # Use search engine fallback to get estimated fares
    try:
        from core.RealtimeSearchEngine import RealtimeSearchEngine
        fare_info = RealtimeSearchEngine(f"cheapest flight fare {orig_clean} to {dest_clean}")
    except Exception:
        fare_info = "Live route comparison portal opened."

    return (
        f"Sir, I have initialized Google Flights for {orig_clean} to {dest_clean}.\n"
        f"Live booking portal: {url}\n\n"
        f"Quick intelligence:\n{fare_info}"
    )


def _fetch_clean_page_text(url: str, timeout: int = 12) -> str:
    """Fetches a webpage and extracts clean readable text using Playwright or requests+BeautifulSoup."""
    # 1. Try Playwright if installed
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            )
            page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
            text = page.inner_text("body")
            browser.close()
            if text and text.strip():
                return re.sub(r"\s+", " ", text).strip()
    except Exception:
        pass

    # 2. Fallback to requests + BeautifulSoup (installed in .venv)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        import requests
        from bs4 import BeautifulSoup
        resp = requests.get(url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "header"]):
            tag.decompose()
        blocks = [
            el.get_text(" ", strip=True)
            for el in soup.find_all(["h1", "h2", "h3", "p", "li"])
            if el.get_text(strip=True)
        ]
        text = " ".join(blocks) if blocks else soup.get_text(" ", strip=True)
        return re.sub(r"\s+", " ", text).strip()
    except Exception:
        import urllib.request
        req = urllib.request.Request(url, headers=headers)
        html = urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", errors="ignore")
        clean_text = re.sub(r"<script[^>]*>.*?</script>|<style[^>]*>.*?</style>", " ", html, flags=re.S | re.I)
        clean_text = re.sub(r"<[^>]+>", " ", clean_text)
        return re.sub(r"\s+", " ", clean_text).strip()


def browse_and_extract(url: str, goal: str = "summarize") -> str:
    """
    Loads a webpage and extracts or summarizes key details based on goal.
    """
    if not url.startswith("http"):
        url = "https://" + url

    try:
        text = _fetch_clean_page_text(url)
        if not text:
            return f"The webpage at {url} returned no readable text, Sir."
        summary = _llm_extract(f"Analyze this page with goal: {goal}", text)
        return f"Web Extraction Report for {url}, Sir:\n\n{summary}"
    except Exception as e:
        return f"Unable to retrieve webpage at {url}, Sir. Error: {e}"


def gather_data(topic: str, max_pages: int = 3) -> str:
    """
    Gathers real-time data on a topic by searching the web, scraping top sources,
    and synthesizing a concise intelligence report with source URLs.
    """
    clean_topic = re.sub(
        r"^(?:please\s+)?(?:gather|collect|fetch|extract|scrape|research|find|get)\s+(?:data|info|information|details|facts)?\s*(?:on|about|for|from)?\s*",
        "",
        topic,
        flags=re.IGNORECASE,
    ).strip(" ?.!")
    if not clean_topic:
        return "Please specify the topic or URL you would like me to gather data on, Sir."

    url_match = re.search(r"https?://[^\s]+", topic)
    if url_match:
        return browse_and_extract(url_match.group(0), goal=topic)

    try:
        from core.RealtimeSearchEngine import _search_web_results
        results = _search_web_results(clean_topic, max_results=max_pages + 2)
    except Exception as e:
        return f"Could not search the web for '{clean_topic}', Sir: {e}"

    if not results:
        return f"Sir, I could not gather live web data for '{clean_topic}'. Please check your internet connection."

    gathered_chunks = []
    sources = []
    for idx, item in enumerate(results[:max_pages], 1):
        title = item.get("title", "Source")
        url = item.get("url", "")
        snippet = item.get("body", "")
        page_text = ""
        if url:
            sources.append(f"[{idx}] {title} - {url}")
            try:
                page_text = _fetch_clean_page_text(url, timeout=8)[:1800]
            except Exception:
                page_text = ""
        combined = page_text or snippet
        if combined:
            gathered_chunks.append(f"[{idx}] {title}\n{combined}")

    if not gathered_chunks:
        return f"No readable data could be extracted for '{clean_topic}', Sir."

    corpus = "\n\n".join(gathered_chunks)
    summary = _llm_extract(f"Gather and synthesize key facts and data about: {clean_topic}", corpus)
    if summary.startswith("[WebAgent LLM]:"):
        # Offline/LLM fallback: return clean snippets directly
        summary = " ".join(item.get("body", "") for item in results[:max_pages] if item.get("body"))

    src_block = "\n".join(sources) if sources else ""
    return f"Data gathered on '{clean_topic}', Sir:\n\n{summary}" + (f"\n\nSources:\n{src_block}" if src_block else "")


def handle_web_query(query: str) -> str:
    """
    Intent parser and dispatcher for autonomous web action commands.
    """
    q = query.lower()

    # 1. Flights query: "flights from Kolkata to Delhi next Monday"
    flight_pattern = re.search(r"flights?\s+(?:from\s+)?([a-zA-Z\s]+?)\s+to\s+([a-zA-Z\s]+?)(?:\s+(?:for|on)\s+(.+))?$", query, re.IGNORECASE)
    if "flight" in q and flight_pattern:
        orig = flight_pattern.group(1).strip()
        dest = flight_pattern.group(2).strip()
        dt = flight_pattern.group(3).strip() if flight_pattern.group(3) else None
        return search_flights(orig, dest, dt)

    # 2. Amazon shopping query: "search Amazon for mechanical keyboards under 3000"
    if "amazon" in q:
        max_price = None
        price_match = re.search(r"(?:under|below|less than)\s*(?:₹|rs\.?|inr)?\s*(\d[\d,]*)", q)
        if price_match:
            try:
                max_price = int(price_match.group(1).replace(",", ""))
            except ValueError:
                pass
        return search_amazon(query, max_price=max_price, open_browser=True)

    # 3. Direct URL browsing: "summarize https://..."
    url_match = re.search(r"https?://[^\s]+", query)
    if url_match:
        url = url_match.group(0)
        goal = query.replace(url, "").strip() or "summarize"
        return browse_and_extract(url, goal)

    # Fallback to Amazon search for generic buying intent
    if any(w in q for w in ["buy ", "shop for ", "price of "]):
        return search_amazon(query, open_browser=True)

    # 4. General data gathering / web research
    if any(w in q for w in ["gather data", "collect data", "fetch data", "extract data", "scrape", "research ", "find data", "get data"]):
        return gather_data(query)

    return gather_data(query)


if __name__ == "__main__":
    print(handle_web_query("search amazon for mechanical keyboard under 3000"))
