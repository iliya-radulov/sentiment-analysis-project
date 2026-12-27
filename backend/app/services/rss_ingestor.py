from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import feedparser
import httpx
import trafilatura


HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "application/rss+xml,application/atom+xml,application/xml,text/xml;q=0.9,"
        "text/html,application/xhtml+xml;q=0.8,*/*;q=0.7"
    ),
    "Accept-Language": "en-US,en;q=0.9,bg;q=0.8,de;q=0.7",
}

COMMON_RSS_PATHS = [
    "/rss",
    "/rss/",
    "/feed",
    "/feed/",
    "/rss/all",
    "/rss.xml",
    "/feed.xml",
    "/atom.xml",
    "/index.xml",
    "/bg/rss/free",
]


def normalize_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url:
        return url
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def strip_html(html_text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html_text or "")
    return re.sub(r"\s+", " ", text).strip()


def _looks_like_valid_feed(content: bytes) -> Tuple[bool, Optional[str]]:
    parsed = feedparser.parse(content)
    if parsed.entries or parsed.version:
        feed_title = (parsed.feed.get("title") or "").strip() or None
        return True, feed_title
    return False, None


def discover_rss_feed_url(raw_url: str, timeout: float = 10.0) -> Tuple[str, Optional[str]]:
    """
    Validates an RSS/Atom URL or auto-discovers the real RSS XML feed from a normal website homepage.
    Returns (resolved_feed_url, discovered_feed_title).
    Raises ValueError with a human-friendly explanation when no RSS feed can be found.
    """
    url = normalize_url(raw_url)
    parsed_url = urlparse(url)
    host = parsed_url.netloc.lower()

    if "feedspot.com" in host:
        raise ValueError(
            "Feedspot links are signup-walled directory pages, not direct RSS feeds. "
            "No registration is needed—paste the news site's own URL directly (e.g. dnevnik.bg, mediapool.bg, offnews.bg/rss/all, bta.bg/bg/rss/free)."
        )

    try:
        with httpx.Client(headers=HTTP_HEADERS, timeout=timeout, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()

            is_feed, title = _looks_like_valid_feed(resp.content)
            if is_feed:
                return str(resp.url), title

            # Not an XML feed yet — scan HTML <link rel="alternate" type="application/rss+xml|atom+xml">
            html = resp.text
            candidates: List[str] = []
            for tag_match in re.finditer(r"<link\b[^>]*>", html, flags=re.IGNORECASE):
                tag = tag_match.group(0)
                if re.search(r'type=["\']application/(?:rss|atom)\+xml["\']', tag, flags=re.IGNORECASE):
                    href_m = re.search(r'href=["\']([^"\']+)["\']', tag, flags=re.IGNORECASE)
                    if href_m:
                        candidates.append(urljoin(str(resp.url), href_m.group(1).strip()))

            # Also probe common RSS paths on the site root
            origin = f"{parsed_url.scheme}://{parsed_url.netloc}"
            for suffix in COMMON_RSS_PATHS:
                cand = origin + suffix
                if cand not in candidates and cand != url:
                    candidates.append(cand)

            for cand in candidates[:10]:
                try:
                    c_resp = client.get(cand)
                    if c_resp.status_code >= 400:
                        continue
                    ok, c_title = _looks_like_valid_feed(c_resp.content)
                    if ok:
                        return str(c_resp.url), c_title
                except Exception:
                    continue
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Could not connect to {url}: {exc}")

    raise ValueError(
        f"No public RSS/Atom XML feed was found on {host}. "
        "Some sites disable RSS—you can still fetch individual articles from it anytime using the URL tab."
    )


def extract_full_text_from_url(url: str, timeout: float = 12.0) -> Tuple[Optional[str], Optional[str]]:
    """Fetch a webpage and extract clean full article text + title using trafilatura."""
    url = normalize_url(url)
    try:
        with httpx.Client(headers=HTTP_HEADERS, timeout=timeout, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            # Let trafilatura handle raw bytes or decoded HTML safely
            extracted = trafilatura.extract(
                resp.content,
                include_comments=False,
                include_tables=True,
                favor_precision=False,
                favor_recall=True,
            )
            meta = trafilatura.extract_metadata(resp.content)
            title = meta.title if meta and meta.title else None
            return title, extracted
    except Exception:
        return None, None


def fetch_rss_entries(feed_url: str, limit: int = 8) -> List[Dict[str, Optional[str]]]:
    """Fetch an RSS/Atom feed (handling UTF-8 and Windows-1251 Cyrillic bytes) and pull full text."""
    feed_url = normalize_url(feed_url)
    try:
        with httpx.Client(headers=HTTP_HEADERS, timeout=15.0, follow_redirects=True) as client:
            resp = client.get(feed_url)
            resp.raise_for_status()
            # Pass raw bytes so feedparser honors XML encoding headers (e.g. windows-1251 / utf-8)
            parsed = feedparser.parse(resp.content)
    except Exception:
        parsed = feedparser.parse(feed_url)

    entries: List[Dict[str, Optional[str]]] = []
    for entry in parsed.entries[:limit]:
        url = entry.get("link")
        title = (entry.get("title") or "Untitled").strip()
        published = entry.get("published") or entry.get("updated")

        # Prefer full feed content if embedded (common on Substacks/blogs)
        feed_body = ""
        if entry.get("content"):
            feed_body = strip_html(entry["content"][0].get("value", ""))
        elif entry.get("summary"):
            feed_body = strip_html(entry.get("summary", ""))

        # If feed only gave a short snippet, fetch full article body from the URL
        raw_text = feed_body
        if url and len(feed_body) < 600:
            _, extracted = extract_full_text_from_url(url, timeout=10.0)
            if extracted and len(extracted) > len(feed_body):
                raw_text = extracted

        if len(raw_text.strip()) < 40:
            raw_text = title

        entries.append(
            {
                "url": url,
                "original_title": title,
                "raw_text": raw_text.strip(),
                "published_at": published,
            }
        )
    return entries


def infer_source_name(url: str) -> str:
    parsed = urlparse(normalize_url(url))
    host = parsed.netloc.replace("www.", "").strip()
    return host or "Web Article"
