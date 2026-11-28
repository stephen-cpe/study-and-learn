"""Mascot registry: ids, manifests and behaviour parameters.

This is the one server-side place to tune *when* each mascot moves
(docs/MASCOTS.md sections 5-7). The client reads the rendered config and
holds no mascot ids or timings of its own, so per-user mascot choice only
has to flow through :func:`active_mascot_id`.
"""
import json
from functools import lru_cache
from pathlib import Path

MASCOT_IDS = ('raster', 'pip', 'trace')
DEFAULT_MASCOT = 'raster'

# Display names and picker one-liners (docs/MASCOTS.md section 2).
DISPLAY = {
    'raster': {
        'name': 'Raster',
        'tagline': 'Talkative co-pilot. Explains everything.',
    },
    'pip': {
        'name': 'Pip',
        'tagline': 'Tiny T. rex. Huge feelings.',
    },
    'trace': {
        'name': 'Trace',
        'tagline': 'Quiet paperclip. Notices everything.',
    },
}

# Bubble skin per mascot (docs/MASCOTS.md section 4): the CRT is the
# default box; the skins only change what is inside it.
BUBBLE_SKIN = {
    'raster': 'crt',
    'pip': 'lcd',
    'trace': 'printout',
}

_GLANCE_ANIMS = ['look-up', 'look-left', 'look-right', 'look-down', 'notice']

# ── Event map (docs/MASCOTS.md section 7) ──────────────────────────────
# One row per event key: the animation each mascot plays (with an
# optional follow-up), and where its line comes from — 'none' (silent),
# 'pool' (scripted, spoken with no request), 'llm' (GET /mascot/line)
# or 'functional' (the app's own message). 'talk' and 'glance' are
# tokens: the mascot's talk animation, and a random later-page glance.
# A row with no entry for a mascot never involves that mascot. The
# 'recover' flag marks the done moments of section 7: when this tab has
# seen an error, `recovered` plays first and this reaction follows
# through the behaviour engine's pending slot. Call sites name event
# keys only; animation names never leave this map and its stage table.

_TOKENS = ('talk', 'glance')


def _row(anim, line, follow=None, recover=False, idle_ms=None):
    row = {'anim': anim, 'follow': follow, 'line': line}
    if recover:
        row['recover'] = True
    if idle_ms:
        row['idle_ms'] = idle_ms
    return row


def _all(anim, line, follow=None, recover=False, idle_ms=None):
    """The same row for all three mascots."""
    return {mid: _row(anim, line, follow, recover, idle_ms)
            for mid in MASCOT_IDS}


EVENT_MAP = {
    'session_hello': {
        'raster': _row('hello', 'llm'),
        'pip': _row('hello', 'pool'),
        'trace': _row('hello', 'none'),
    },
    'signup_hello': {'raster': _row('hello', 'pool')},
    'page_enter': _all('glance', 'none'),
    'click': {
        'raster': _row('talk', 'llm'),
        'pip': _row('talk', 'pool'),
        'trace': _row('talk', 'pool'),
    },
    'chatter': {'raster': _row('talk', 'llm')},
    'hover': _all('curious', 'none'),
    'typing': _all('listening', 'none', idle_ms=3000),
    'files_selected': _all('notice', 'none'),
    'files_waiting': _all('waiting', 'none'),
    'upload_submitted': {
        'raster': _row('acknowledge', 'none'),
        'pip': _row('acknowledge', 'pool'),
        'trace': _row('acknowledge', 'pool'),
    },
    # The stage row resolves its animation per stage key (section 8).
    'stage': _all(None, 'functional'),
    'job_complete': {
        'raster': _row('success', 'llm', recover=True),
        'pip': _row('celebrate', 'pool', recover=True),
        'trace': _row('success', 'pool', recover=True),
    },
    'error_message': _all('error', 'functional'),
    'error': _all('error', 'pool'),
    'soft_warning': _all('warning', 'functional'),
    'recovered': {
        'raster': _row('success', 'pool'),
        'pip': _row('relieved', 'pool'),
        'trace': _row('relieved', 'pool'),
    },
    'relevance_strong': {
        'raster': _row('success', 'llm', recover=True),
        'pip': _row('celebrate', 'pool', recover=True),
        'trace': _row('success', 'pool', recover=True),
    },
    'relevance_partial': {
        'raster': _row('unsure', 'llm', recover=True),
        'pip': _row('unsure', 'pool', recover=True),
        'trace': _row('curious', 'pool', recover=True),
    },
    'relevance_weak': {
        'raster': _row('warning', 'llm', follow='encourage', recover=True),
        'pip': _row('warning', 'pool', recover=True),
        'trace': _row('warning', 'pool', recover=True),
    },
    'lessons_ready': {
        'raster': _row('success', 'llm', recover=True),
        'pip': _row('celebrate', 'none', recover=True),
        'trace': _row('success', 'none', recover=True),
    },
    'weak_signals': {
        'raster': _row('encourage', 'llm'),
        'pip': _row('unsure', 'none'),
        'trace': _row('curious', 'none'),
    },
    'suggestions_searching': _all('searching', 'none'),
    'suggestions_found': {
        'raster': _row('idea', 'llm'),
        'pip': _row('idea', 'pool'),
        'trace': _row('idea', 'pool'),
    },
    'suggestions_none': {
        'raster': _row('acknowledge', 'none'),
        'pip': _row('acknowledge', 'pool'),
        'trace': _row('acknowledge', 'pool'),
    },
    'suggestion_accepted': {
        'raster': _row('success', 'none'),
        'pip': _row('celebrate', 'none'),
        'trace': _row('success', 'none'),
    },
    'suggestion_dismissed': _all('acknowledge', 'none'),
    'bell_ready': {
        'raster': _row('notice', 'none', follow='look-up'),
        'pip': _row('notice', 'none', follow='idle-tail-sway'),
        'trace': _row('notice', 'none', follow='look-up'),
    },
    'bell_failed': {
        'raster': _row('warning', 'none'),
        'pip': _row('unsure', 'none'),
        'trace': _row('warning', 'none'),
    },
    'flash_success': _all('acknowledge', 'none'),
    'flash_danger': _all('error', 'none'),
    'flash_warning': _all('warning', 'none'),
    'path_completed': {
        'raster': _row('celebrate', 'llm', recover=True),
        'pip': _row('celebrate', 'pool', recover=True),
        'trace': _row('celebrate', 'pool', recover=True),
    },
    'logout': _all('goodbye', 'pool'),
    'http_400': _all('unsure', 'pool'),
    'http_403': _all('warning', 'pool'),
    'http_404': _all('confused', 'pool'),
    'http_500': _all('error', 'pool'),
    'sleepy': _all('sleepy', 'none'),
    'power_down': {
        'raster': _row('power-down', 'none'),
        'pip': _row('power-down', 'pool'),
        'trace': _row('power-down', 'none'),
    },
    'wake_up': {
        'raster': _row('wake-up', 'llm'),
        'pip': _row('wake-up', 'pool'),
        'trace': _row('wake-up', 'pool'),
    },
}

# ── Stage table (docs/MASCOTS.md section 8) ────────────────────────────
# The animation each long-job stage key plays. Trace differs where the
# doc says so; Raster and Pip share the base animation.


def _stages(anim, trace=None):
    return {'raster': anim, 'pip': anim, 'trace': trace or anim}


STAGE_ANIMS = {
    'upload': _stages('processing'),
    'parse': _stages('reading'),
    'ocr': _stages('reading'),
    'figures': _stages('searching'),
    'index': _stages('processing'),
    'read_all': _stages('reading'),
    'relevance': _stages('thinking'),
    'path': _stages('typing'),
    'complete': _stages('success'),
    'embed': _stages('processing'),
    'retrieve': _stages('searching'),
    'generate': _stages('typing', trace='writing'),
    'finalize': _stages('success'),
    'tts_prepare': _stages('processing'),
    'tts_record': _stages('speaking', trace='writing'),
    'tts_encode': _stages('processing'),
    'tts_complete': _stages('success'),
}

# Progress payload keys that are soft warnings, not errors: the bubble
# shows the message with the `warning` reaction and the sticky-error
# window never opens (docs/MASCOTS.md section 7, `soft_warning`).
SOFT_WARNING_KEYS = ('rag_fallback',)

# Flash category → event key (docs/MASCOTS.md section 7, flash rows).
# Categories with no row (info) get no reaction.
FLASH_EVENTS = {
    'success': 'flash_success',
    'danger': 'flash_danger',
    'error': 'flash_danger',
    'warning': 'flash_warning',
}

# Behaviour parameters per mascot (docs/MASCOTS.md sections 5-7). Gaps and
# sleep timings are milliseconds; "cursor-glance" in an idle pool resolves
# to the look-* pointing at the pointer when the pick is drawn.
BEHAVIOUR = {
    'raster': {
        'idle_gap_ms': [10000, 20000],
        'idle_pool': [
            {'anim': 'idle-double-blink', 'weight': 3},
            {'anim': 'idle-look-around', 'weight': 3},
            {'anim': 'idle-antenna-settle', 'weight': 3},
            {'anim': 'cursor-glance', 'weight': 2},
            {'anim': 'curious', 'weight': 1},
            {'anim': 'look-up', 'weight': 1},
            {'anim': 'look-left', 'weight': 1},
            {'anim': 'look-right', 'weight': 1},
            {'anim': 'look-down', 'weight': 1},
        ],
        'hover_anims': ['curious'],
        'hover_delay_ms': 500,
        'sleepy_after_ms': 5 * 60 * 1000,
        'power_down_after_ms': 15 * 60 * 1000,
        'error_hold_ms': 8000,
        'click_talk_every': 4,
        'click_reactions': ['acknowledge', 'curious',
                            'idle-antenna-settle', 'look-up'],
        'chatter_enabled': True,
        'chatter_gap_ms': 180000,
        'chatter_jitter_ms': 30000,
        'talk_anim': 'speaking',
        'work_typing_anim': 'typing',
        'greeting_line': True,
        'page_glance_anims': list(_GLANCE_ANIMS),
    },
    'pip': {
        'idle_gap_ms': [5000, 10000],
        'idle_pool': [
            {'anim': 'idle-tail-sway', 'weight': 4},
            {'anim': 'idle-look-around', 'weight': 3},
            {'anim': 'idle-double-blink', 'weight': 2},
            {'anim': 'curious', 'weight': 2},
            {'anim': 'cursor-glance', 'weight': 2},
            {'anim': 'notice', 'weight': 1},
            {'anim': 'look-up', 'weight': 1},
            {'anim': 'look-left', 'weight': 1},
            {'anim': 'look-right', 'weight': 1},
            {'anim': 'look-down', 'weight': 1},
        ],
        'hover_anims': ['curious', 'idle-tail-sway'],
        'hover_delay_ms': 500,
        'sleepy_after_ms': 3 * 60 * 1000,
        'power_down_after_ms': 10 * 60 * 1000,
        'error_hold_ms': 8000,
        'click_talk_every': 6,
        'click_reactions': ['celebrate', 'curious',
                            'idle-tail-sway', 'acknowledge'],
        'chatter_enabled': False,
        'chatter_gap_ms': 180000,
        'chatter_jitter_ms': 30000,
        'talk_anim': 'speaking',
        'work_typing_anim': 'typing',
        'greeting_line': True,
        'page_glance_anims': list(_GLANCE_ANIMS),
    },
    'trace': {
        'idle_gap_ms': [20000, 40000],
        'idle_pool': [
            {'anim': 'cursor-glance', 'weight': 3},
            {'anim': 'idle-look-around', 'weight': 3},
            {'anim': 'idle-sway', 'weight': 3},
            {'anim': 'idle-double-blink', 'weight': 2},
            {'anim': 'curious', 'weight': 2},
            {'anim': 'look-up', 'weight': 1},
            {'anim': 'look-left', 'weight': 1},
            {'anim': 'look-right', 'weight': 1},
            {'anim': 'look-down', 'weight': 1},
        ],
        'hover_anims': ['curious'],
        'hover_delay_ms': 500,
        'sleepy_after_ms': 5 * 60 * 1000,
        'power_down_after_ms': 15 * 60 * 1000,
        'error_hold_ms': 8000,
        'click_talk_every': 6,
        'click_reactions': ['curious', 'unsure', 'acknowledge', 'notice'],
        'chatter_enabled': False,
        'chatter_gap_ms': 180000,
        'chatter_jitter_ms': 30000,
        'talk_anim': 'writing',
        'work_typing_anim': 'writing',
        'greeting_line': False,
        'page_glance_anims': list(_GLANCE_ANIMS),
    },
}

_MASCOTS_DIR = (Path(__file__).resolve().parent.parent
                / 'static' / 'images' / 'mascots')


@lru_cache(maxsize=4)
def load_manifest(mascot_id: str) -> dict:
    """Read one mascot's manifest.json once and cache it.

    The manifest carries the frame size and every animation (sheet,
    per-frame durations, loop flag); it is regenerated by
    tools/mascots/build_web_assets.py and never changes at runtime.
    """
    with (_MASCOTS_DIR / mascot_id / 'manifest.json').open(encoding='utf-8') as fh:
        return json.load(fh)


def get_mascot(mascot_id: str | None) -> dict:
    """Return the mascot record for *mascot_id*; unknown ids get the default."""
    if mascot_id not in MASCOT_IDS:
        mascot_id = DEFAULT_MASCOT
    return {
        'id': mascot_id,
        'name': DISPLAY[mascot_id]['name'],
        'tagline': DISPLAY[mascot_id]['tagline'],
        'manifest': load_manifest(mascot_id),
    }


def active_mascot_id() -> str:
    """The mascot chosen by the current learner, or the default.

    Anonymous visitors and calls outside a request always get Raster. The
    lookup is deliberately fail-safe: this runs in the context processor on
    every page, including error pages, where a database outage could
    otherwise break the error response itself. A route may pin the mascot
    for its page with ``g.mascot_force_id`` (signup is always Raster,
    docs/MASCOTS.md section 2).
    """
    from flask import g, has_request_context
    from flask_login import current_user

    try:
        if not has_request_context():
            return DEFAULT_MASCOT
        forced = getattr(g, 'mascot_force_id', None)
        if forced in MASCOT_IDS:
            return forced
        if not current_user.is_authenticated:
            return DEFAULT_MASCOT
        mascot_id = current_user.mascot
    except Exception:
        return DEFAULT_MASCOT
    return mascot_id if mascot_id in MASCOT_IDS else DEFAULT_MASCOT


def hello_event_key() -> str:
    """The event key whose line greets the first page of the session.

    The signup page greets with ``signup_hello`` instead of
    ``session_hello`` (docs/MASCOTS.md section 7); routes can pin it with
    ``g.mascot_hello_event``. Fails safe like :func:`active_mascot_id`.
    """
    from flask import g, has_request_context

    try:
        if not has_request_context():
            return 'session_hello'
        key = getattr(g, 'mascot_hello_event', None)
    except Exception:
        return 'session_hello'
    return key if isinstance(key, str) and key else 'session_hello'


def scripted_lines_only() -> bool:
    """True when this page must speak from rendered pools with no request.

    Anonymous visitors cannot call /mascot/line (it requires login), and
    error pages must work when the server itself is failing — both get
    every line they need from the pools rendered in the page config
    (docs/MASCOTS.md sections 2 and 7). Routes can force it with
    ``g.mascot_scripted_only = True``.
    """
    from flask import g, has_request_context
    from flask_login import current_user

    if not has_request_context():
        return True
    if getattr(g, 'mascot_scripted_only', False):
        return True
    try:
        return not current_user.is_authenticated
    except Exception:
        return True


def picker_options() -> list[dict]:
    """Settings picker entries: display data plus the hello preview length."""
    options = []
    for mascot_id in MASCOT_IDS:
        display = DISPLAY[mascot_id]
        options.append({
            'id': mascot_id,
            'name': display['name'],
            'tagline': display['tagline'],
            'hello_ms': load_manifest(mascot_id)['animations']['hello'][
                'total_ms'],
        })
    return options


def build_mascot_config(mascot_id: str | None = None,
                        asset_base: str | None = None) -> dict:
    """Build the config the sprite player reads from inline JSON."""
    from src.services.mascot_voices import client_payload

    mascot = get_mascot(mascot_id or active_mascot_id())
    mid = mascot['id']
    manifest = mascot['manifest']
    return {
        'id': mid,
        'name': mascot['name'],
        'tagline': mascot['tagline'],
        'asset_base': asset_base or f'/static/images/mascots/{mid}/',
        'still': 'still.png',
        'frame_width': manifest['frame_width'],
        'frame_height': manifest['frame_height'],
        'body_height': manifest['body_height'],
        # Empty rows under the feet: CSS subtracts this from the floor
        # offset so the feet, not the frame edge, land on the floor line.
        'ground_offset': manifest['ground_offset'],
        'animations': manifest['animations'],
        'behaviour': BEHAVIOUR[mid],
        'bubble_skin': BUBBLE_SKIN[mid],
        'scripted_only': scripted_lines_only(),
        # The event map and stage table flattened to this mascot
        # (docs/MASCOTS.md sections 7-8). Call sites name event keys;
        # this file is the only place animation names are chosen.
        'events': {key: dict(row[mid]) for key, row in EVENT_MAP.items()
                   if mid in row},
        'stage_anims': {key: anims[mid]
                        for key, anims in STAGE_ANIMS.items()},
        'soft_keys': list(SOFT_WARNING_KEYS),
        'flash_events': dict(FLASH_EVENTS),
        'hello_event': hello_event_key(),
        # The scripted pools the browser speaks from when it cannot (or
        # must not) ask /mascot/line (docs/MASCOTS.md sections 2, 7, 8).
        'voices': client_payload(mid),
    }
