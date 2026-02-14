from __future__ import annotations

import sqlite3
from datetime import datetime, timezone


class Storage:
    def __init__(self, db_path: str = "redditwatcher.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._migrate()

    def _migrate(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reddit_id TEXT NOT NULL,
                type TEXT NOT NULL,
                subreddit TEXT NOT NULL,
                title TEXT,
                body TEXT,
                author TEXT,
                score INTEGER DEFAULT 0,
                num_comments INTEGER,
                url TEXT NOT NULL,
                permalink TEXT NOT NULL,
                created_utc REAL NOT NULL,
                discovered_at TEXT NOT NULL,
                relevance_score REAL DEFAULT 0.0,
                keyword_matched TEXT,
                product_name TEXT,
                ai_reply TEXT,
                status TEXT DEFAULT 'new',
                UNIQUE(reddit_id, type, product_name)
            );

            CREATE INDEX IF NOT EXISTS idx_posts_product ON posts(product_name);
            CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status);
            CREATE INDEX IF NOT EXISTS idx_posts_discovered ON posts(discovered_at DESC);
        """)
        self.conn.commit()

    def is_seen(self, reddit_id: str, item_type: str, product_name: str) -> bool:
        cursor = self.conn.execute(
            "SELECT 1 FROM posts WHERE reddit_id = ? AND type = ? AND product_name = ?",
            (reddit_id, item_type, product_name),
        )
        return cursor.fetchone() is not None

    def save_post(self, post: dict) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute(
            """
            INSERT INTO posts (
                reddit_id, type, subreddit, title, body, author,
                score, num_comments, url, permalink, created_utc,
                discovered_at, relevance_score, keyword_matched,
                product_name, ai_reply, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(reddit_id, type, product_name) DO UPDATE SET
                relevance_score = excluded.relevance_score,
                ai_reply = COALESCE(excluded.ai_reply, posts.ai_reply),
                score = excluded.score,
                num_comments = excluded.num_comments
            """,
            (
                post["reddit_id"],
                post["type"],
                post["subreddit"],
                post.get("title"),
                post.get("body"),
                post.get("author"),
                post.get("score", 0),
                post.get("num_comments"),
                post["url"],
                post["permalink"],
                post["created_utc"],
                now,
                post.get("relevance_score", 0.0),
                post.get("keyword_matched"),
                post.get("product_name"),
                post.get("ai_reply"),
                post.get("status", "new"),
            ),
        )
        self.conn.commit()

    def get_history(
        self,
        limit: int = 50,
        status: str | None = None,
        subreddit: str | None = None,
        product: str | None = None,
    ) -> list[dict]:
        query = "SELECT * FROM posts WHERE 1=1"
        params: list = []

        if status:
            query += " AND status = ?"
            params.append(status)
        if subreddit:
            query += " AND subreddit = ?"
            params.append(subreddit)
        if product:
            query += " AND product_name = ?"
            params.append(product)

        query += " ORDER BY discovered_at DESC LIMIT ?"
        params.append(limit)

        cursor = self.conn.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]

    def get_stats(self) -> dict:
        cursor = self.conn.execute(
            "SELECT status, COUNT(*) as count FROM posts GROUP BY status"
        )
        by_status = {row["status"]: row["count"] for row in cursor.fetchall()}

        cursor = self.conn.execute("SELECT COUNT(*) as total FROM posts")
        total = cursor.fetchone()["total"]

        cursor = self.conn.execute(
            "SELECT product_name, COUNT(*) as count FROM posts "
            "GROUP BY product_name ORDER BY count DESC"
        )
        by_product = {row["product_name"]: row["count"] for row in cursor.fetchall()}

        return {"total": total, "by_status": by_status, "by_product": by_product}

    def close(self) -> None:
        self.conn.close()
