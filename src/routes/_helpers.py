"""
Shared helpers for routes — session-to-DB fallback resolution.

Extracts the repeated pattern of "prefer session, fall back to DB"
used by multiple route handlers.
"""
import json
from typing import Any, List, Optional

from flask import request, session
from flask_login import current_user

from src.repositories.lesson_repo import (
    get_extracted_texts as _db_get_texts,
)
from src.repositories.lesson_repo import (
    get_file_names as _db_get_filenames,
)
from src.repositories.lesson_repo import (
    get_most_recent_active_path,
)


def _resolve_path_id() -> Optional[str]:
    """Return the path_id from either the query string or the JSON body.

    The JS client historically sent path_id as a URL query-string parameter
    (e.g. ``?path_id=<uuid>``) on grade/save-position/audio routes, but the
    retake route originally sent it in the JSON body. To keep both contracts
    working, accept it from either location. Query string wins when both
    are present (it's the explicit URL-level selection).

    Returns:
        The path_id as a string, or None if neither location provides one.
    """
    from_query = request.args.get('path_id', None)
    if from_query:
        return from_query
    body = request.get_json(silent=True) or {}
    from_body = body.get('path_id', None)
    return from_body or None


def _resolve_goal() -> str:
    """Return the current learning goal, preferring session, falling back to DB."""
    from_session = session.get('learning_goal', '')
    if from_session:
        return from_session
    path = get_most_recent_active_path(current_user)
    return path.learning_goal if path else ''


def cue_mascot(event_key: str) -> None:
    """Hand the next page with a mascot a one-shot reaction.

    Like a flash message: the key is stored in the session and
    ``_mascot.html`` reads it exactly once, and the behaviour engine
    plays it on load (docs/MASCOTS.md section 7). Call it before
    redirecting so the arrival page owns the moment. Never raises — a
    broken session must not break the response.
    """
    try:
        session['mascot_cue'] = event_key
    except Exception:
        pass


def _resolve_texts() -> List[str]:
    """Return extracted texts, preferring session, falling back to DB.

    Returns [] when DB extracted_texts is None — this is the expected
    post-generation state after session cleanup nullifies the field.
    """
    texts = session.get('extracted_texts', [])
    if texts:
        return texts
    return _db_get_texts(current_user) or []


def _resolve_hashes() -> List[str]:
    """Return file hashes, preferring session, falling back to DB."""
    hashes = session.get('file_hashes', [])
    if hashes:
        return hashes
    path = get_most_recent_active_path(current_user)
    if path and path.file_hashes:
        try:
            return json.loads(path.file_hashes)
        except (json.JSONDecodeError, TypeError):
            pass
    return []


def _resolve_filenames() -> List[str]:
    """Return original filenames, preferring session, falling back to DB."""
    fnames = session.get('uploaded_filenames', [])
    if fnames:
        return fnames
    return _db_get_filenames(current_user) or []


def _resolve_content_digest(path_id: Optional[str] = None) -> str:
    """Return the full-coverage document digest, preferring session, then DB.

    The digest is produced at processing time by the map-reduce pipeline and
    stored on the StudyPath.  Lesson generation reuses it so the LLM is
    grounded in the entire document without re-running the map step.
    """
    from src.models import StudyPath
    digest = session.get('content_digest', '')
    if digest:
        return digest
    if path_id:
        path = StudyPath.query.filter_by(
            id=path_id, user_id=current_user.id
        ).first()
        if path and path.content_digest:
            return path.content_digest
    path = get_most_recent_active_path(current_user)
    return path.content_digest if path and path.content_digest else ''


def _build_retriever(
    goal: str,
    texts: List[str],
    hashes: List[str],
    file_names: List[str] = None,
    content_digest: str = "",
) -> Any:
    """Build the correct retriever (hashed or flat-text) for the current state.

    When both ``hashes`` and ``file_names`` are available, uses a
    sources-aware retriever that includes resolved filenames in the
    source citation metadata.  ``content_digest`` (if present) is prepended
    to every query result so the lesson generator is grounded in the full
    document, not only the retrieved chunks.

    Args:
        goal: The learning goal for context queries.
        texts: Extracted flat text content.
        hashes: SHA-256 file hashes for content-keyed ChromaDB lookups.
        file_names: Original filenames (one per hash) for display.
        content_digest: Full-coverage digest produced at processing time.

    Returns:
        A callable retriever that accepts a query string and returns a
        dict with ``context_text`` and ``sources``.
    """
    from src.services.lesson_orchestrator import (
        make_retriever,
        make_retriever_from_hashes,
        make_retriever_from_hashes_with_names,
    )
    if hashes and file_names:
        return make_retriever_from_hashes_with_names(
            goal, hashes, file_names, content_digest=content_digest
        )
    if hashes:
        return make_retriever_from_hashes(goal, hashes)
    return make_retriever(goal, texts)
