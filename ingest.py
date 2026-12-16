"""Fetch a complete batch before changing any application state."""
import http.client
import json
import os
import time
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit


class FeedError(Exception):
    pass


def fetch(base, path, key):
    url = urlsplit(base)
    trusted = {"localhost", "127.0.0.1", "::1", os.getenv("FEED_HOST", "localhost")}
    if url.scheme != "http" or url.hostname not in trusted or url.username is not None:
        raise ValueError("Use a configured HTTP feed host")
    for attempt in range(6):
        delay = min(2, 0.25 * 2**attempt)
        conn = http.client.HTTPConnection(url.hostname, url.port, timeout=3)
        try:
            conn.request("GET", url.path.rstrip("/") + path, headers={"X-Api-Key": "demo-key"})
            response = conn.getresponse()
            if response.status == 200:
                page = json.loads(response.read(8_000_000))
                if isinstance(page, dict) and isinstance(page.get(key), list):
                    if key == "companies" or "next_cursor" in page:
                        return page
            elif response.status == 429:
                retry = response.getheader("Retry-After", "")
                if retry.isdecimal():
                    delay = int(retry)
                    if delay > 60:
                        raise FeedError("Rate limit exceeds retry budget")
            elif response.status < 500:
                raise FeedError(f"Feed returned HTTP {response.status}")
        except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError):
            pass
        finally:
            conn.close()
        if attempt < 5:
            time.sleep(delay)
    raise FeedError("Feed retries exhausted")


def timestamp(row):
    dt = datetime.fromisoformat(row["published_at"])
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def valid(row):
    if not all(isinstance(row.get(k), str) and row[k].strip()
               for k in ("id", "headline", "body", "published_at")):
        return False
    try:
        timestamp(row)
    except (ValueError, OverflowError):
        return False
    return (type(row.get("version", 1)) is int
            and row.get("status", "published") in ("published", "withdrawn"))


def collect(base, previous):
    companies = fetch(base, "/v1/companies", "companies")["companies"]
    records = previous.copy()
    rejected = {}
    seen = set()
    path = "/v1/news"
    while True:
        page = fetch(base, path, "articles")
        for row in page["articles"]:
            if not isinstance(row, dict) or not valid(row):
                ident = row.get("id") if isinstance(row, dict) else None
                rejected[ident if isinstance(ident, str) else None] = None
                continue
            old = records.get(row["id"])
            if old is None or row.get("version", 1) > old.get("version", 1):
                records[row["id"]] = row
        cursor = page["next_cursor"]
        if cursor is None:
            return companies, records, list(rejected)
        if not isinstance(cursor, (str, int)) or cursor in seen or len(seen) >= 50000:
            raise FeedError("Invalid or repeated cursor")
        seen.add(cursor)
        path = "/v1/news?" + urlencode({"cursor": cursor})
