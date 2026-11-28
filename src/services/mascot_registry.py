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
        # The scripted pools the browser speaks from when it cannot (or
        # must not) ask /mascot/line (docs/MASCOTS.md sections 2, 7, 8).
        'voices': client_payload(mid),
    }
