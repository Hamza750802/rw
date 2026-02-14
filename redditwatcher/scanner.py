from __future__ import annotations

import time
from typing import Generator
from urllib.parse import quote

import requests

from .config import DefaultsConfig


class RedditScanner:
    """Scan Reddit using public JSON endpoints — no API keys needed."""

    BASE_URL = "https://www.reddit.com"
    HEADERS = {"User-Agent": "redditwatcher/0.1.0"}

    def __init__(self, defaults: DefaultsConfig):
        self.defaults = defaults
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)

    def scan_posts(
        self, keywords: list[str], subreddits: list[str] | None = None
    ) -> Generator[dict, None, None]:
        """Search Reddit for posts matching keywords.
        Empty/None subreddits = global search across all of Reddit.
        Paginates through multiple pages using Reddit's 'after' cursor."""
        seen_ids: set[str] = set()
        global_search = not subreddits
        limit = min(self.defaults.max_results_per_scan, 100)  # Reddit caps at 100
        time_filter = self.defaults.time_filter

        for keyword in keywords:
            after = None  # pagination cursor

            for page in range(self.defaults.max_pages):
                if global_search:
                    url = (
                        f"{self.BASE_URL}/search.json"
                        f"?q={quote(keyword)}&sort=new&t={time_filter}"
                        f"&limit={limit}"
                    )
                else:
                    combined = "+".join(subreddits)
                    url = (
                        f"{self.BASE_URL}/r/{combined}/search.json"
                        f"?q={quote(keyword)}&sort=new&t={time_filter}&restrict_sr=on"
                        f"&limit={limit}"
                    )

                if after:
                    url += f"&after={after}"

                try:
                    resp = self.session.get(url, timeout=15)
                    if resp.status_code == 429:
                        time.sleep(5)
                        resp = self.session.get(url, timeout=15)
                    resp.raise_for_status()
                    data = resp.json()
                except Exception:
                    break  # stop paging this keyword on error

                children = data.get("data", {}).get("children", [])
                if not children:
                    break  # no more results

                for child in children:
                    post_data = child.get("data", {})
                    post_id = post_data.get("id", "")
                    if post_id not in seen_ids:
                        seen_ids.add(post_id)
                        yield self._post_to_dict(post_data, keyword)

                # Get pagination cursor for next page
                after = data.get("data", {}).get("after")
                if not after:
                    break  # no more pages

                time.sleep(2)  # rate limit between pages

            time.sleep(2)  # rate limit between keywords

    def monitor_loop(
        self, keywords: list[str], subreddits: list[str] | None = None
    ) -> Generator[dict, None, None]:
        """Poll for new posts at regular intervals."""
        seen_ids: set[str] = set()
        interval = self.defaults.poll_interval_minutes * 60

        while True:
            for post in self.scan_posts(keywords, subreddits):
                if post["reddit_id"] not in seen_ids:
                    seen_ids.add(post["reddit_id"])
                    yield post
            time.sleep(interval)

    def _post_to_dict(self, data: dict, keyword: str) -> dict:
        permalink = data.get("permalink", "")
        return {
            "reddit_id": data.get("id", ""),
            "type": "submission",
            "subreddit": data.get("subreddit", ""),
            "title": data.get("title", ""),
            "body": (data.get("selftext", "") or "")[:2000],
            "author": data.get("author", "[deleted]"),
            "score": data.get("score", 0),
            "num_comments": data.get("num_comments", 0),
            "url": f"https://reddit.com{permalink}",
            "permalink": permalink,
            "created_utc": data.get("created_utc", 0),
            "keyword_matched": keyword,
        }
