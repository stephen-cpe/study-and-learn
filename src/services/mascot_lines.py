"""
Mascot line generator — one short line for the speech bubble.

Only Raster talks through the LLM (via the existing ``ai_client``); his
reply is parsed as ``{"line": "<text>"}`` so JSON-mode output can never
leak into the bubble. Pip and Trace speak from the scripted pools in
:mod:`src.services.mascot_voices` and never call the LLM, so their facts
are always accurate (docs/MASCOTS.md sections 2 and 8).

On any failure — LLM down, timeout, unparseable JSON, AI_MOCK mode —
Raster falls back to his scripted pool for the event.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from src.services.ai_client import call_ollama
from src.services.llm_json import extract_json
from src.services.mascot_memory import get_memories
from src.services.mascot_persona import SYSTEM_PROMPT, build_context_block
from src.services.mascot_registry import DEFAULT_MASCOT, MASCOT_IDS
from src.services.mascot_voices import (
    DEFAULT_EVENT,
    EVENT_KEYS,
    MAX_LINE_LENGTH,
    USES_LLM,
    cap_line,
    pick_line,
)

logger = logging.getLogger(__name__)

__all__ = ['generate_line', 'MAX_LINE_LENGTH']

# In-memory cache: (user_id, mascot_id, event) → (line, timestamp).
# The mascot dimension means a mascot switch never serves the previous
# mascot's line. Prevents an LLM call on every idle tick.
_line_cache: dict[tuple[str, str, str], tuple[str, float]] = {}
_CACHE_TTL_S = 30.0

# Last line said to each user by each mascot, regardless of event, so
# click cannot repeat the line chatter just used.
_last_line: dict[tuple[str, str], str] = {}


def _is_cached(key: tuple[str, str, str]) -> str | None:
    """Return a cached line if fresh (< 30s), else None."""
    entry = _line_cache.get(key)
    if entry is None:
        return None
    line, ts = entry
    age = (datetime.now(timezone.utc).timestamp()) - ts
    if age < _CACHE_TTL_S:
        return line
    _line_cache.pop(key, None)
    return None


def _set_cache(key: tuple[str, str, str], line: str) -> None:
    _line_cache[key] = (line, datetime.now(timezone.utc).timestamp())


def _parse_line(raw: str | None) -> str | None:
    """Extract the ``line`` value from the LLM's JSON reply.

    Returns None when the reply is not JSON, lacks a usable ``line``, or
    caps to nothing — the caller then uses the scripted fallback, so raw
    JSON can never reach the bubble.
    """
    data = extract_json(raw or '')
    if isinstance(data, dict):
        line = data.get('line')
        if isinstance(line, str) and line.strip():
            return cap_line(line)
    return None


def _avoid_repeat(user_id: str, mascot_id: str, event: str, line: str,
                  **slots) -> str:
    """Record and return *line*, stepping to a pool line on a repeat."""
    scope = (user_id, mascot_id)
    if _last_line.get(scope) == line:
        alt = pick_line(mascot_id, event, avoid=line, **slots)
        if alt:
            line = alt
    _last_line[scope] = line
    return line


def _llm_line(user_id: str, display_name: str, event: str,
              path_title: str | None, progress_pct: int | None,
              page: str | None, **slots) -> str:
    """Raster's line from the LLM, or his scripted fallback for *event*."""
    memories = get_memories(user_id, limit=10)
    context = build_context_block(
        memories, display_name,
        path_title=path_title,
        progress_pct=progress_pct,
        event=event,
        page=page,
    )
    prompt = f"{SYSTEM_PROMPT}\n\n{context}\n\nGenerate ONE line as JSON:"
    try:
        line = _parse_line(call_ollama(prompt))
        if line:
            return line
        logger.warning("generate_line: no usable line in LLM reply; "
                       "using scripted fallback")
    except Exception:
        logger.warning("generate_line: LLM call failed, using fallback",
                       exc_info=True)
    return pick_line(DEFAULT_MASCOT, event, **slots) or ''


def generate_line(user_id: str,
                  display_name: str,
                  event: str | None = None,
                  path_title: str | None = None,
                  progress_pct: int | None = None,
                  page: str | None = None,
                  mascot_id: str = DEFAULT_MASCOT) -> str:
    """Generate one short, personalized mascot line.

    Args:
        user_id: The learner's user ID (for memory retrieval + caching).
        display_name: The learner's friendly name (nickname/full_name/username).
        event: An event key from docs/MASCOTS.md section 7 (for example
            ``session_hello``, ``chatter``, ``click``, ``job_complete``).
            Unknown keys fall back to the mascot's safe default.
        path_title: The title of the learner's current active study path.
        progress_pct: Progress percentage on the current path.
        page: The page the learner is on (e.g. 'dashboard', 'lessons').
        mascot_id: The active mascot, resolved server-side via
            :func:`src.services.mascot_registry.active_mascot_id` — never
            taken from a query parameter.

    Returns:
        A string of at most 70 characters, never raises. Empty only when
        the mascot is deliberately silent for the event (Trace's greeting).
    """
    mid = mascot_id if mascot_id in MASCOT_IDS else DEFAULT_MASCOT
    if event not in EVENT_KEYS:
        event = DEFAULT_EVENT[mid]
    slots = {'name': display_name, 'progress': progress_pct}

    cache_key = (user_id, mid, event)
    cached = _is_cached(cache_key)
    if cached is not None:
        return _avoid_repeat(user_id, mid, event, cached, **slots)

    if USES_LLM[mid]:
        line = _llm_line(user_id, display_name, event, path_title,
                         progress_pct, page, **slots)
    else:
        line = pick_line(mid, event, **slots) or ''
    if not line:
        # Deliberately silent (e.g. Trace's session greeting).
        return ''
    line = _avoid_repeat(user_id, mid, event, line, **slots)
    _set_cache(cache_key, line)
    logger.info("generate_line: %s/%s/%s → %r", user_id[:8], mid, event,
                line[:80])
    return line
