from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class AIConfig:
    provider: str = "openai"
    api_key: str = ""
    model: str = "gpt-5.2-mini"


@dataclass
class DefaultsConfig:
    relevance_threshold: float = 0.3
    poll_interval_minutes: int = 5
    max_results_per_scan: int = 100  # per keyword per page (Reddit max is 100)
    max_pages: int = 3  # pages to fetch per keyword (3 pages = up to 300 posts/keyword)
    time_filter: str = "month"  # hour, day, week, month, year, all


@dataclass
class ProductConfig:
    name: str = ""
    description: str = ""
    keywords: list[str] = field(default_factory=list)
    subreddits: list[str] = field(default_factory=list)  # empty = global search


@dataclass
class AppConfig:
    ai: AIConfig = field(default_factory=AIConfig)
    defaults: DefaultsConfig = field(default_factory=DefaultsConfig)
    products: list[ProductConfig] = field(default_factory=list)


def find_config_path() -> Path:
    current = Path.cwd()
    for directory in [current, *current.parents]:
        candidate = directory / "config.yaml"
        if candidate.exists():
            return candidate
    return current / "config.yaml"


def load_config(path: Path | None = None) -> AppConfig:
    if path is None:
        path = find_config_path()

    config = AppConfig()

    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}

        ai_raw = raw.get("ai", {})
        config.ai = AIConfig(
            provider=ai_raw.get("provider", "openai"),
            api_key=ai_raw.get("api_key", ""),
            model=ai_raw.get("model", "gpt-5.2-mini"),
        )

        def_raw = raw.get("defaults", {})
        config.defaults = DefaultsConfig(
            relevance_threshold=float(def_raw.get("relevance_threshold", 0.3)),
            poll_interval_minutes=int(def_raw.get("poll_interval_minutes", 5)),
            max_results_per_scan=int(def_raw.get("max_results_per_scan", 100)),
            max_pages=int(def_raw.get("max_pages", 3)),
            time_filter=def_raw.get("time_filter", "month"),
        )

        for p in raw.get("products", []):
            config.products.append(
                ProductConfig(
                    name=p.get("name", ""),
                    description=p.get("description", ""),
                    keywords=p.get("keywords", []),
                    subreddits=p.get("subreddits", []),
                )
            )

    # Env var overrides
    config.ai.api_key = os.environ.get("REDDITWATCHER_AI_KEY", config.ai.api_key)

    return config


def save_config(config: AppConfig, path: Path | None = None) -> None:
    if path is None:
        path = find_config_path()

    data: dict = {
        "ai": {
            "provider": config.ai.provider,
            "api_key": config.ai.api_key,
            "model": config.ai.model,
        },
        "defaults": {
            "relevance_threshold": config.defaults.relevance_threshold,
            "poll_interval_minutes": config.defaults.poll_interval_minutes,
            "max_results_per_scan": config.defaults.max_results_per_scan,
            "max_pages": config.defaults.max_pages,
            "time_filter": config.defaults.time_filter,
        },
        "products": [
            {
                "name": p.name,
                "description": p.description,
                "keywords": p.keywords,
                "subreddits": p.subreddits,
            }
            for p in config.products
        ],
    }

    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, sort_keys=False)


def validate_config(config: AppConfig, require_ai: bool = True) -> list[str]:
    errors = []

    if require_ai and not config.ai.api_key:
        errors.append("ai.api_key is required (or set REDDITWATCHER_AI_KEY env var)")
    if not config.products:
        errors.append("At least one product must be configured")
    for i, p in enumerate(config.products):
        if not p.name:
            errors.append(f"products[{i}].name is required")
        if not p.description:
            errors.append(f"products[{i}].description is required")
        if not p.keywords:
            errors.append(f"products[{i}].keywords must have at least one keyword")

    return errors


def get_products(config: AppConfig, names: tuple[str, ...] | None = None) -> list[ProductConfig]:
    """Get products filtered by name. Returns all if names is empty/None."""
    if not names:
        return config.products
    selected = [p for p in config.products if p.name in names]
    missing = set(names) - {p.name for p in selected}
    if missing:
        available = [p.name for p in config.products]
        raise ValueError(
            f"Unknown product(s): {', '.join(missing)}. "
            f"Available: {', '.join(available)}"
        )
    return selected
