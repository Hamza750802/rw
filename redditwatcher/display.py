from __future__ import annotations

import sys
from datetime import datetime, timezone

from rich.console import Console
from rich.table import Table

console = Console()

# Windows cp1252 can't display emojis/unicode — detect target encoding once
_ENCODING = sys.stdout.encoding or "utf-8"


def _safe(text: str) -> str:
    """Strip chars that can't be displayed in the current console encoding."""
    return text.encode(_ENCODING, errors="replace").decode(_ENCODING)


def _age(created_utc: float) -> str:
    diff = datetime.now(timezone.utc).timestamp() - created_utc
    if diff < 3600:
        return f"{int(diff / 60)}m"
    if diff < 86400:
        return f"{int(diff / 3600)}h"
    return f"{int(diff / 86400)}d"


def _trunc(text: str | None, length: int = 50) -> str:
    if not text:
        return ""
    text = _safe(text.replace("\n", " ").strip())
    return text[:length - 3] + "..." if len(text) > length else text


def _score_style(score: float) -> str:
    if score >= 0.7:
        return "green"
    if score >= 0.4:
        return "yellow"
    return "red"


def display_scan_results(results: list[dict], product_name: str | None = None) -> None:
    """Compact table of scan results."""
    if not results:
        label = f" for {product_name}" if product_name else ""
        console.print(f"[dim]No matches found{label}.[/dim]")
        return

    title = f"Results — {product_name}" if product_name else "Results"
    table = Table(title=title, show_lines=False, padding=(0, 1), expand=True)
    table.add_column("#", style="dim", width=3, justify="right")
    table.add_column("Rel", justify="center", width=4)
    table.add_column("Sub", style="cyan", width=15)
    table.add_column("Title", width=48)
    table.add_column("Up", justify="right", width=5)
    table.add_column("Cmt", justify="right", width=4)
    table.add_column("Age", justify="right", width=4)

    for i, post in enumerate(results, 1):
        rel = post.get("relevance_score", 0)
        c = _score_style(rel)
        table.add_row(
            str(i),
            f"[{c}]{rel:.1f}[/{c}]",
            _safe(post["subreddit"][:15]),
            _trunc(post.get("title") or post.get("body"), 48),
            str(post.get("score", 0)),
            str(post.get("num_comments", "")),
            _age(post["created_utc"]),
        )

    console.print(table)


def display_post_detail(post: dict, index: int | None = None) -> None:
    """Compact detail: title + link + short AI reply."""
    num = f"#{index} " if index else ""
    title = _trunc(post.get("title") or "Comment", 70)
    product = post.get("product_name", "")
    product_tag = f" [{product}]" if product else ""

    console.print(
        f"\n[bold]{num}{title}[/bold]{product_tag}\n"
        f"  [dim]r/{post['subreddit']} · up:{post.get('score', 0)} · "
        f"{_age(post['created_utc'])} · {post['url']}[/dim]"
    )

    if post.get("ai_reply"):
        reply = _trunc(post["ai_reply"], 200)
        console.print(f"  [green]> {reply}[/green]")


def display_history(posts: list[dict]) -> None:
    if not posts:
        console.print("[dim]No posts in history.[/dim]")
        return

    table = Table(title="History", show_lines=False, padding=(0, 1), expand=True)
    table.add_column("Product", style="magenta", width=12)
    table.add_column("Sub", style="cyan", width=14)
    table.add_column("Title", width=40)
    table.add_column("Rel", justify="center", width=4)
    table.add_column("Reply", width=6, justify="center")
    table.add_column("Found", width=11)

    for post in posts:
        rel = post.get("relevance_score", 0)
        has_reply = "[green]yes[/green]" if post.get("ai_reply") else "[dim]no[/dim]"
        table.add_row(
            (post.get("product_name") or "")[:12],
            post["subreddit"][:14],
            _trunc(post.get("title") or post.get("body"), 40),
            f"{rel:.1f}",
            has_reply,
            (post.get("discovered_at") or "")[:10],
        )

    console.print(table)


def display_stats(stats: dict) -> None:
    console.print(f"\n[bold]Total:[/bold] {stats['total']}")
    if stats.get("by_status"):
        console.print(
            "[bold]Status:[/bold] "
            + " | ".join(f"{s}: {c}" for s, c in stats["by_status"].items())
        )
    if stats.get("by_product"):
        console.print(
            "[bold]Products:[/bold] "
            + " | ".join(f"{p}: {c}" for p, c in stats["by_product"].items())
        )
