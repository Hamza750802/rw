from __future__ import annotations

import math
import time

def keyword_score(post: dict, keywords: list[str]) -> float:
    """Score 0.0-1.0 based on keyword matches, engagement, and freshness."""
    title = (post.get("title") or "").lower()
    body = (post.get("body") or "").lower()

    # Keyword relevance (50% weight)
    title_matches = sum(1 for kw in keywords if kw.lower() in title)
    body_matches = sum(1 for kw in keywords if kw.lower() in body)
    max_possible = len(keywords) * 3  # title counts 2x + body 1x
    keyword_hits = (title_matches * 2 + body_matches) / max_possible if max_possible > 0 else 0

    # Engagement signal (30% weight) — log-scaled upvotes
    upvotes = post.get("score", 0)
    engagement = min(1.0, math.log1p(max(0, upvotes)) / 7.0)

    # Freshness (20% weight) — exponential decay over 1 week
    created = post.get("created_utc", time.time())
    hours_old = (time.time() - created) / 3600
    freshness = max(0.0, 1.0 - (hours_old / 168.0))

    raw_score = (keyword_hits * 0.5) + (engagement * 0.3) + (freshness * 0.2)
    return min(1.0, raw_score)


def score_post_keywords(post: dict, keywords: list[str]) -> float:
    """Score a post using keyword-based relevance."""
    return keyword_score(post, keywords)
