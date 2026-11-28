"""Mascot voices — every scripted bubble line in one place.

docs/MASCOTS.md sections 2 and 8 are the source of truth: the pools are
transcribed verbatim, keyed by the event keys of section 7 and the stage
keys of section 8, and keyed by the mascot ids owned by
:mod:`src.services.mascot_registry`. Raster speaks through the LLM and
uses these pools for logged-out pages, error pages and LLM failures; Pip
and Trace speak only from here and never call the LLM.

Slots such as ``{name}`` and ``{progress}`` are filled only where the
caller has the data (docs/MASCOTS.md section 2: Trace's facts must always
be accurate). No line exceeds :data:`MAX_LINE_LENGTH` and none contains
emoji (docs/MASCOTS.md section 1).
"""
from __future__ import annotations

import random

MAX_LINE_LENGTH = 70

# Event keys from docs/MASCOTS.md section 7 that carry a line. Animation-
# only events (hover, typing, bell, ...) have no entry here.
EVENT_KEYS = (
    'session_hello',
    'signup_hello',
    'chatter',
    'click',
    'upload_submitted',
    'job_complete',
    'lessons_ready',
    'weak_signals',
    'suggestions_found',
    'suggestions_none',
    'path_completed',
    'relevance_strong',
    'relevance_partial',
    'relevance_weak',
    'recovered',
    'error',
    'logout',
    'power_down',
    'wake_up',
    'http_400',
    'http_403',
    'http_404',
    'http_500',
)

# Stage keys from docs/MASCOTS.md section 8. The animation and the
# Pip/Trace text hang off these; Raster keeps the server's stage text.
STAGE_KEYS = (
    'upload',
    'parse',
    'ocr',
    'figures',
    'index',
    'read_all',
    'relevance',
    'path',
    'complete',
    'embed',
    'retrieve',
    'generate',
    'finalize',
    'tts_prepare',
    'tts_record',
    'tts_encode',
    'tts_complete',
)

# Only Raster talks through the LLM (docs/MASCOTS.md section 2).
USES_LLM = {'raster': True, 'pip': False, 'trace': False}

# Safe default event for an unknown key (the old "idle" fallback role).
DEFAULT_EVENT = {'raster': 'chatter', 'pip': 'click', 'trace': 'click'}

# Functional messages: the app's message always gets through, flavoured
# per mascot (docs/MASCOTS.md sections 1-2). Pip alone wears its feelings
# on the error path.
ERROR_PREFIX = {'raster': '', 'pip': 'uh oh! ', 'trace': ''}

# ── Event pools (docs/MASCOTS.md section 2, transcribed verbatim) ───────────

_RASTER_SUCCESS = ['Mission accomplished.', 'Nailed it. Logging that one.']
_RASTER_ENCOURAGE = ['Not every launch clears the pad. Again?',
                     "Rough one. You'll get it next pass."]

POOLS = {
    'raster': {
        'session_hello': ['Welcome aboard. Log in and we\'ll get started.',
                          'Systems up. Log in when you\'re ready.'],
        'signup_hello': ["New recruit! Fill this in and we're go.",
                         "Fresh profile incoming. I'm excited."],
        'chatter': ['Still here. Systems nominal.',
                    'Ready when you are, Player 1.',
                    'Take a breath. Then one more page.'],
        'click': ['Yes? Raster, reporting.', 'You rang?',
                  'Co-pilot standing by.'],
        'job_complete': _RASTER_SUCCESS,
        'lessons_ready': _RASTER_SUCCESS,
        'path_completed': _RASTER_SUCCESS,
        'relevance_strong': _RASTER_SUCCESS,
        'relevance_weak': _RASTER_ENCOURAGE,
        'weak_signals': _RASTER_ENCOURAGE,
        'suggestions_found': ['Found some routes worth exploring.',
                              'New coordinates. Take a look.'],
        'error': ['Hit some turbulence. Let\'s try that again.',
                  'Something glitched on my end. One more go?'],
        'recovered': ['Back on course. Nice recovery.',
                      'All systems green again.'],
        'wake_up': ['Back online. Welcome back.', 'Rebooted and ready.'],
        'logout': ['Signing off. See you next session.'],
        'http_400': ['That request got scrambled. One more try?'],
        'http_403': ['Access denied. Even my clearance can\'t open it.'],
        'http_404': ['404. That page drifted out of orbit.'],
        'http_500': ['System fault on our side. Try again shortly.'],
    },
    'pip': {
        'session_hello': ['hi hi!', 'rawr! hi!'],
        'wake_up': ["you're back!!", 'rawr?! hi!!'],
        'click': ['rawr!', 'hehe!', 'hi!', 'rawr?', 'ooh?'],
        'upload_submitted': ['nom nom!', 'nom nom nom!'],
        'job_complete': ['yay!!', 'rawr!!'],
        'path_completed': ['yay yay yay!!'],
        'relevance_strong': ['ooh! yay!'],
        'relevance_partial': ['hmm...'],
        'relevance_weak': ['uh oh...'],
        'error': ['uh oh!', 'oops!'],
        'recovered': ['phew!'],
        'suggestions_found': ['ooh!'],
        'suggestions_none': ['all done!'],
        'logout': ['bye bye!'],
        'power_down': ['zzz...'],
        'http_400': ['hmm?'],
        'http_403': ['uh oh!'],
        'http_404': ['huh?'],
        'http_500': ['uh oh!'],
    },
    'trace': {
        # Trace's hello animation does the talking (docs/MASCOTS.md §2).
        'session_hello': [],
        'wake_up': ['Oh, hi. Missed you a little.',
                    'There you are. Kept your place.'],
        'click': ['Hm?', 'Still here.', "I'm attached, you know.", 'Noted.'],
        'upload_submitted': ['Got it. Clipping these together.'],
        'job_complete': ['Done. Neatly clipped.', 'Ready when you are.'],
        'path_completed': ['Framing this one.', "Okay, I'm impressed!"],
        'relevance_strong': ['Good match. Nicely done.'],
        'relevance_partial': ['Close. A few gaps.'],
        'relevance_weak': ["These don't quite fit your goal."],
        'error': ["That didn't stick. Try again?"],
        'recovered': ["That's better."],
        'suggestions_found': ['Found a few threads to pull.'],
        'suggestions_none': ["Nothing new. You've covered it."],
        'logout': ["See you. I'll keep your place."],
        'http_400': ['That request got crumpled. Try again?'],
        'http_403': ["That one's not for us."],
        'http_404': ['This page came unclipped.'],
        'http_500': ['Something tore on our end. Sorry.'],
    },
}

# Rare lines kept out of the common pool: the Clippy callback lands about
# 1 in 20 click lines (docs/MASCOTS.md section 2). Value is (line, odds).
RARE_LINES = {
    ('trace', 'click'): ("It looks like you're studying. ...I'll be quiet.", 20),
}

# ── Stage notes (docs/MASCOTS.md section 8; Raster keeps server text) ───────

STAGE_LINES = {
    'pip': {
        'upload': 'nom nom!',
        'parse': 'hmm...',
        'ocr': 'squint...',
        'figures': 'ooh...',
        'index': 'chomp chomp...',
        'read_all': 'hmm hmm...',
        'relevance': 'hmm?',
        'path': 'busy busy!',
        'complete': 'yay!!',
        'embed': 'chomp chomp...',
        'retrieve': 'sniff sniff...',
        'generate': 'busy busy!',
        'finalize': 'almost!!',
        'tts_prepare': 'ahem...',
        'tts_record': 'la la la!',
        'tts_encode': 'hmm...',
        'tts_complete': 'yay!!',
    },
    'trace': {
        'upload': 'Receiving pages...',
        'parse': 'Reading the fine print...',
        'ocr': 'Squinting at scans...',
        'figures': 'Studying the figures...',
        'index': 'Filing everything...',
        'read_all': 'Reading every page...',
        'relevance': 'Checking it fits your goal...',
        'path': 'Drafting your path...',
        'complete': 'Done. Neatly clipped.',
        'embed': 'Filing everything...',
        'retrieve': 'Pulling the good bits...',
        'generate': 'Writing it up...',
        'finalize': 'Clipping it together...',
        'tts_prepare': 'Warming up the recorder...',
        'tts_record': 'Recording narration...',
        'tts_encode': 'Packing the audio...',
        'tts_complete': "Audio's ready.",
    },
}


def cap_line(text: str) -> str:
    """Trim *text* to :data:`MAX_LINE_LENGTH` on a word boundary.

    A single word longer than the budget is cut hard — the bubble's
    70-character limit is absolute (docs/MASCOTS.md section 4).
    """
    text = (text or '').strip()
    if len(text) <= MAX_LINE_LENGTH:
        return text
    head = text[:MAX_LINE_LENGTH]
    if ' ' in head:
        head = head.rsplit(' ', 1)[0]
    return head


def _fill(line: str, slots: dict) -> str:
    """Substitute ``{slot}`` placeholders where the data exists."""
    for key, value in slots.items():
        if value is not None:
            line = line.replace('{' + key + '}', str(value))
    return line


def pick_line(mascot_id: str, event: str, avoid: str | None = None,
              **slots) -> str | None:
    """Pick one scripted line for *event*, or None when deliberately silent.

    *avoid* is the line said last: a repeat steps to another pool entry.
    Unknown event keys fall back to the mascot's safe default pool.
    """
    pools = POOLS.get(mascot_id, {})
    if event in pools:
        pool = pools[event]
    else:
        pool = pools.get(DEFAULT_EVENT.get(mascot_id, 'chatter'), [])
    rare = RARE_LINES.get((mascot_id, event))
    if rare and random.randint(1, rare[1]) == 1 and rare[0] != avoid:
        return _fill(rare[0], slots)
    candidates = [line for line in pool if line != avoid] or pool
    if not candidates:
        return None
    return _fill(random.choice(candidates), slots)


def stage_line(mascot_id: str, key: str, server_text: str | None = None) -> str:
    """The bubble text for a long-job stage.

    Pip and Trace show their note for the stage key; Raster keeps the
    server's stage text, as does any unknown key (docs/MASCOTS.md §8).
    """
    note = STAGE_LINES.get(mascot_id, {}).get(key)
    return note if note else (server_text or '')


def functional_line(mascot_id: str, text: str, error: bool = False) -> str:
    """Flavour an app message without ever hiding it (section 1): Raster
    and Trace show it as written, Pip wears its feelings on errors."""
    prefix = ERROR_PREFIX.get(mascot_id, '') if error else ''
    return cap_line(prefix + (text or ''))


def client_payload(mascot_id: str) -> dict:
    """The scripted data the browser needs, for the active mascot.

    Logged-out greetings, signup lines and error-page lines must show
    without a /mascot/line request (and error pages must work when the
    server itself is failing), so the pools are rendered into the page
    config. The same pools back the JS fallback when a fetch fails, and
    back every 'pool'-source event row outright — scripted moments speak
    locally, so the rare lines travel with the pools to keep their odds.
    """
    return {
        'events': {key: list(pool)
                   for key, pool in POOLS.get(mascot_id, {}).items()},
        'stages': dict(STAGE_LINES.get(mascot_id, {})),
        'error_prefix': ERROR_PREFIX.get(mascot_id, ''),
        'default_event': DEFAULT_EVENT.get(mascot_id, 'chatter'),
        'rare_lines': {event: {'line': line, 'odds': odds}
                       for (mid, event), (line, odds) in RARE_LINES.items()
                       if mid == mascot_id},
    }
