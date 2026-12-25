import html
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx
from langchain_core.tools import BaseTool, tool

from gamefactory.core.events import emit

TAVILY_URL = "https://api.tavily.com"
MAX_PAGE_CHARS = 6000
HEADERS = {"User-Agent": "gamefactory/0.1"}


def search_available() -> bool:
    return bool(os.environ.get("TAVILY_API_KEY"))


def web_search_raw(query: str, max_results: int = 5, client: Optional[httpx.Client] = None) -> List[Dict[str, Any]]:
    key = os.environ.get("TAVILY_API_KEY")
    if not key:
        raise RuntimeError("TAVILY_API_KEY is not set")
    http = client or httpx.Client(timeout=30)
    response = http.post(
        f"{TAVILY_URL}/search",
        headers={"Authorization": f"Bearer {key}"},
        json={"query": query, "max_results": max_results, "search_depth": "basic"},
    )
    response.raise_for_status()
    return [{"title": r.get("title", ""), "url": r.get("url", ""), "content": r.get("content", "")[:600]} for r in response.json().get("results", [])]


def html_to_text(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", markup)
    text = html.unescape(re.sub(r"<[^>]+>", " ", markup))
    return re.sub(r"\s+", " ", text).strip()


def fetch_page_raw(url: str, client: Optional[httpx.Client] = None) -> str:
    if not url.startswith(("http://", "https://")):
        raise ValueError("only http(s) URLs can be fetched")
    http = client or httpx.Client(timeout=30, follow_redirects=True, headers=HEADERS)
    key = os.environ.get("TAVILY_API_KEY")
    if key:
        response = http.post(f"{TAVILY_URL}/extract", headers={"Authorization": f"Bearer {key}"}, json={"urls": [url]})
        if response.status_code == 200 and response.json().get("results"):
            return response.json()["results"][0].get("raw_content", "")[:MAX_PAGE_CHARS]
    response = http.get(url)
    response.raise_for_status()
    return html_to_text(response.text)[:MAX_PAGE_CHARS]


def _note_tool(name: str, target: str, ok: bool, summary: str) -> None:
    emit("tool.started", {"id": f"{name}:{target[:40]}", "name": name, "target": target[:120]}, key=f"ts:{name}:{target[:40]}")
    emit("tool.finished", {"id": f"{name}:{target[:40]}", "name": name, "ok": ok, "summary": summary[:200]}, key=f"tf:{name}:{target[:40]}")


def research_queries(title: str, genre: str, setting: str, prompt: str) -> List[str]:
    """Concrete searches. The model is not trusted to decide that a crawl is needed."""
    genre = genre or "android game"
    setting = setting or "stylized"
    queries = [
        f"{genre} mobile game touch controls mechanics",
        f"{setting} low poly game art direction color palette",
    ]
    if title:
        queries.append(f"{title} similar {genre} games")
    if prompt:
        queries.append(prompt[:120])
    unique: List[str] = []
    for query in queries:
        cleaned = " ".join(query.split())
        if cleaned and cleaned not in unique:
            unique.append(cleaned)
    return unique[:3]


def collect_references(title: str, genre: str, setting: str, prompt: str, client: Optional[httpx.Client] = None) -> Tuple[List[Dict[str, Any]], str]:
    """Search, then read the top pages. Returns hits and a dossier the brief must be written from."""
    hits: List[Dict[str, Any]] = []
    seen: set = set()
    lines: List[str] = []
    for query in research_queries(title, genre, setting, prompt):
        try:
            results = web_search_raw(query, max_results=4, client=client)
            summary = f"{len(results)} results"
            ok = True
        except Exception as error:
            results = []
            summary = str(error)[:200]
            ok = False
        _note_tool("web_search", query, ok, summary)
        lines.append(f"Search: {query}\n{summary}")
        for item in results:
            url = item.get("url") or ""
            if not url or url in seen:
                continue
            seen.add(url)
            hits.append(item)
            lines.append(f"{item.get('title', '')}\n{url}\n{item.get('content', '')}")
    pages = 0
    for item in hits:
        if pages >= 2:
            break
        url = item["url"]
        try:
            text = fetch_page_raw(url, client=client)
            summary = text[:180] or "empty page"
            ok = True
            pages += 1
        except Exception as error:
            text = ""
            summary = str(error)[:200]
            ok = False
        _note_tool("fetch_page", url, ok, summary)
        if text:
            lines.append(f"Page: {url}\n{text[:1500]}")
    return hits, "\n\n".join(lines)


def make_research_tools() -> List[BaseTool]:
    @tool
    def web_search(query: str) -> str:
        """Search the web for game design references, art direction, mechanics breakdowns or asset sources. Returns titles, URLs and snippets."""
        try:
            results = web_search_raw(query)
        except Exception as error:
            return f"Search unavailable: {error}"
        return "\n\n".join(f"{r['title']}\n{r['url']}\n{r['content']}" for r in results) or "No results."

    @tool
    def fetch_page(url: str) -> str:
        """Read the text of a web page (design article, asset listing, license page)."""
        try:
            return fetch_page_raw(url)
        except Exception as error:
            return f"Could not fetch {url}: {error}"

    return [web_search, fetch_page]
