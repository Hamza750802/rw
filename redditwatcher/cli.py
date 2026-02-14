from __future__ import annotations

import sys
from pathlib import Path

import click

from .config import AppConfig, load_config, save_config, validate_config, get_products
from .display import console, display_history, display_post_detail, display_scan_results, display_stats
from .generator import ReplyGenerator
from .scanner import RedditScanner
from .scorer import score_post_keywords
from .storage import Storage


def _load_and_validate(require_ai: bool = True) -> AppConfig:
    try:
        config = load_config()
    except Exception as e:
        console.print(f"[red]Config error:[/red] {e}")
        console.print("Run [bold]redditwatcher config[/bold] or edit config.yaml")
        sys.exit(1)

    errors = validate_config(config, require_ai=require_ai)
    if errors:
        console.print("[red]Config errors:[/red]")
        for err in errors:
            console.print(f"  - {err}")
        sys.exit(1)

    return config


@click.group()
@click.version_option(version="0.1.0", prog_name="redditwatcher")
def cli():
    """RedditWatcher - Find Reddit marketing opportunities."""
    pass


@cli.command()
@click.option("--product", "-p", multiple=True, help="Product name(s) to scan (default: all)")
@click.option("--threshold", "-t", type=float, help="Min relevance score")
@click.option("--no-ai", is_flag=True, help="Skip AI reply generation")
@click.option("--limit", "-l", type=int, default=15, help="Max results per product")
@click.option("--detail", "-d", type=int, default=3, help="Show detail for top N posts")
@click.option("--time", "time_filter", type=click.Choice(["hour", "day", "week", "month", "year", "all"]), help="Time window (default: from config)")
def scan(product, threshold, no_ai, limit, detail, time_filter):
    """Scan Reddit for matching posts."""
    config = _load_and_validate(require_ai=not no_ai)
    if time_filter:
        config.defaults.time_filter = time_filter

    try:
        products = get_products(config, product if product else None)
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        sys.exit(1)

    scanner = RedditScanner(config.defaults)
    generator = ReplyGenerator(config.ai) if not no_ai else None
    storage = Storage()
    thresh = threshold if threshold is not None else config.defaults.relevance_threshold

    # Delete old DB if schema changed (product_name column)
    try:
        storage.is_seen("test", "test", "test")
    except Exception:
        import os
        storage.close()
        os.remove("redditwatcher.db")
        storage = Storage()

    try:
        for prod in products:
            console.print(f"\n[bold magenta][ {prod.name} ][/bold magenta]")

            results = []
            with console.status(f"[green]Scanning for {prod.name}...") as status:
                for post in scanner.scan_posts(prod.keywords, prod.subreddits or None):
                    if storage.is_seen(post["reddit_id"], post["type"], prod.name):
                        continue

                    post["relevance_score"] = score_post_keywords(post, prod.keywords)
                    if post["relevance_score"] < thresh:
                        continue

                    post["product_name"] = prod.name

                    if generator:
                        title_preview = _trunc(post.get("title") or "comment", 35)
                        status.update(f"[green]AI reply: {title_preview}...")
                        try:
                            post["ai_reply"] = generator.generate_reply(post, prod.description)
                        except Exception as e:
                            console.print(f"[yellow]AI error: {e}[/yellow]")
                            post["ai_reply"] = None

                    storage.save_post(post)
                    results.append(post)
                    if len(results) >= limit:
                        break

            results.sort(key=lambda p: p.get("relevance_score", 0), reverse=True)
            display_scan_results(results, prod.name)

            for i, post in enumerate(results[:detail], 1):
                display_post_detail(post, index=i)

    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
    finally:
        storage.close()


@cli.command()
@click.option("--product", "-p", multiple=True, help="Product name(s)")
@click.option("--no-ai", is_flag=True, help="Skip AI replies")
def monitor(product, no_ai):
    """Continuously monitor Reddit for new posts."""
    config = _load_and_validate(require_ai=not no_ai)

    try:
        products = get_products(config, product if product else None)
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        sys.exit(1)

    scanner = RedditScanner(config.defaults)
    generator = ReplyGenerator(config.ai) if not no_ai else None
    storage = Storage()
    thresh = config.defaults.relevance_threshold

    console.print("[bold green]Monitoring Reddit...[/bold green]")
    for prod in products:
        console.print(f"  [{prod.name}] {len(prod.keywords)} keywords")
    console.print("[dim]Ctrl+C to stop.\n[/dim]")

    # Monitor first product's keywords (merged for multi-product)
    all_keywords = []
    for prod in products:
        all_keywords.extend(prod.keywords)
    all_keywords = list(dict.fromkeys(all_keywords))  # dedupe, preserve order

    count = 0
    try:
        for post in scanner.monitor_loop(all_keywords):
            for prod in products:
                if storage.is_seen(post["reddit_id"], post["type"], prod.name):
                    continue
                # Check if this post matches this product's keywords
                text = f"{post.get('title', '')} {post.get('body', '')}".lower()
                if not any(kw.lower() in text for kw in prod.keywords):
                    continue

                post_copy = {**post, "product_name": prod.name}
                post_copy["relevance_score"] = score_post_keywords(post_copy, prod.keywords)
                if post_copy["relevance_score"] < thresh:
                    continue

                if generator:
                    try:
                        post_copy["ai_reply"] = generator.generate_reply(post_copy, prod.description)
                    except Exception:
                        post_copy["ai_reply"] = None

                storage.save_post(post_copy)
                count += 1
                display_post_detail(post_copy, index=count)

    except KeyboardInterrupt:
        console.print(f"\n[yellow]Stopped. Found {count} posts.[/yellow]")
    finally:
        storage.close()


@cli.command("config")
def config_cmd():
    """Interactive config setup."""
    console.print("[bold]RedditWatcher Setup[/bold]\n")

    try:
        existing = load_config()
    except Exception:
        existing = AppConfig()

    # AI
    console.print("[bold cyan]OpenAI[/bold cyan]")
    existing.ai.api_key = click.prompt("  API Key", default=existing.ai.api_key or "")
    existing.ai.model = click.prompt("  Model", default=existing.ai.model or "gpt-5.2-mini")

    # Products
    console.print("\n[bold cyan]Products[/bold cyan]")
    if existing.products:
        console.print(f"  [dim]Existing: {', '.join(p.name for p in existing.products)}[/dim]")
        if click.confirm("  Keep existing products?", default=True):
            pass
        else:
            existing.products = []

    if click.confirm("  Add a new product?", default=not existing.products):
        from .config import ProductConfig
        name = click.prompt("  Product name (short, no spaces)")
        desc = click.prompt("  Description (1-2 sentences)")
        kw_str = click.prompt("  Keywords (comma-separated)")
        keywords = [k.strip() for k in kw_str.split(",") if k.strip()]
        sub_str = click.prompt("  Subreddits (comma-separated, or leave empty for global)", default="")
        subreddits = [s.strip() for s in sub_str.split(",") if s.strip()]
        existing.products.append(ProductConfig(name=name, description=desc, keywords=keywords, subreddits=subreddits))

    # Defaults
    console.print("\n[bold cyan]Defaults[/bold cyan]")
    existing.defaults.relevance_threshold = click.prompt(
        "  Relevance threshold (0.0-1.0)", default=existing.defaults.relevance_threshold, type=float
    )

    save_config(existing, Path("config.yaml"))
    console.print(f"\n[green]Saved to config.yaml[/green]")


@cli.command()
@click.option("--limit", "-l", type=int, default=50)
@click.option("--product", "-p", type=str, help="Filter by product")
@click.option("--subreddit", "-s", type=str, help="Filter by subreddit")
def history(limit, product, subreddit):
    """Show past results."""
    storage = Storage()
    posts = storage.get_history(limit=limit, product=product, subreddit=subreddit)
    display_history(posts)
    display_stats(storage.get_stats())
    storage.close()


def _trunc(text: str | None, length: int = 50) -> str:
    if not text:
        return ""
    text = text.replace("\n", " ").strip()
    return text[:length - 3] + "..." if len(text) > length else text
