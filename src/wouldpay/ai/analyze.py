"""AI actions used by the web app and CLI: idea cards and validation kits."""

from __future__ import annotations

import json
import re

from ..config import Settings
from ..models import Idea
from ..store import Store
from . import prompts, runner


def idea_card(idea: Idea, settings: Settings, store: Store, provider: str | None = None, refresh: bool = False) -> dict:
    if not refresh:
        cached = store.get_analysis(idea.id, "card")
        if cached:
            return json.loads(cached["content"])
    provider = provider or settings.ai_provider
    reply = runner.run(provider, prompts.idea_card_prompt(idea, settings.profile), settings.ai_timeout,
                       settings.ai_commands)
    card = runner.parse_json(reply)
    if isinstance(card, dict):
        verify_money_quote(card, idea)
    store.save_analysis(idea.id, "card", provider, json.dumps(card, ensure_ascii=False))
    return card


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9$]+", " ", text.lower()).strip()


def verify_money_quote(result: dict, idea: Idea) -> None:
    """The AI must quote a real sentence for its Money rating; an invented or missing quote means Money = 1."""
    quote = _norm(str(result.get("money_quote") or ""))
    ratings = result.get("ratings")
    if not isinstance(ratings, dict):
        return
    source = _norm(" ".join(p.title + " " + p.text + " " + (p.comments_text or "") for p in idea.posts))
    if len(quote) < 8 or quote not in source:
        if (ratings.get("money") or 1) not in (1, "1"):
            result["money_note"] = "Money set to 1: no matching quote found in the posts"
        ratings["money"] = 1
        result["money_quote"] = ""


def ai_check(ideas: list[Idea], settings: Settings, store: Store, provider: str | None = None,
             batch: int = 10) -> list[dict]:
    """Re-check ideas with the AI in batches (one request per `batch` ideas). Saves each result."""
    provider = provider or settings.ai_provider
    by_id = {i.id: i for i in ideas}
    results: list[dict] = []
    for start in range(0, len(ideas), batch):
        chunk = ideas[start:start + batch]
        reply = runner.run(provider, prompts.check_prompt(chunk, settings.profile), settings.ai_timeout,
                           settings.ai_commands)
        data = runner.parse_json(reply)
        if isinstance(data, dict):
            data = data.get("ideas") or data.get("results") or [data]
        for n, item in enumerate(data if isinstance(data, list) else []):
            if not isinstance(item, dict):
                continue
            idea = by_id.get(str(item.get("id"))) or (chunk[n] if n < len(chunk) else None)
            if idea is None:
                continue
            item["id"] = idea.id
            verify_money_quote(item, idea)
            store.save_analysis(idea.id, "check", provider, json.dumps(item, ensure_ascii=False))
            results.append(item)
    return results


def validation_kit(idea: Idea, settings: Settings, store: Store, provider: str | None = None,
                   refresh: bool = False) -> str:
    if not refresh:
        cached = store.get_analysis(idea.id, "kit")
        if cached:
            return cached["content"]
    provider = provider or settings.ai_provider
    card_row = store.get_analysis(idea.id, "card")
    card = json.loads(card_row["content"]) if card_row else None
    kit = runner.run(provider, prompts.validation_kit_prompt(idea, settings.profile, card), settings.ai_timeout,
                     settings.ai_commands)
    store.save_analysis(idea.id, "kit", provider, kit)
    return kit
