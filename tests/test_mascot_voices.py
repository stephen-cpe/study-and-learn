"""Tests for the scripted voice pools (docs/MASCOTS.md sections 2 and 8).

The pools are transcribed verbatim from the character sheet, so these
tests pin the transcription rules: short plain lines, Pip's lowercase
sound words, Trace's sentence-case notes, and full stage-key coverage.
"""
import re

from src.services import mascot_voices as voices

# The stage keys of docs/MASCOTS.md section 8, pinned here so a change
# to the doc is a deliberate change to this test too.
STAGE_KEYS_FROM_DOC = [
    'upload', 'parse', 'ocr', 'figures', 'index', 'read_all', 'relevance',
    'path', 'complete', 'embed', 'retrieve', 'generate', 'finalize',
    'tts_prepare', 'tts_record', 'tts_encode', 'tts_complete',
]

EMOJI_RE = re.compile(
    '[\U0001F000-\U0001FAFF\U0001F1E6-\U0001F1FF\u2600-\u27BF\U0001FB00-\U0001FBFF]'
)


def _all_event_lines():
    for mid, pools in voices.POOLS.items():
        for event, pool in pools.items():
            for line in pool:
                yield mid, event, line
    for (mid, event), (line, _odds) in voices.RARE_LINES.items():
        yield mid, event, line


def _all_stage_lines():
    for mid, stages in voices.STAGE_LINES.items():
        for key, line in stages.items():
            yield mid, key, line


class TestPoolLines:
    def test_every_line_fits_the_bubble(self):
        for mid, event, line in _all_event_lines():
            assert len(line) <= voices.MAX_LINE_LENGTH, (
                f'{mid}/{event}: line too long: {line!r}'
            )
            assert line.strip() == line and line, f'{mid}/{event}: {line!r}'

    def test_no_line_has_emoji(self):
        for mid, event, line in _all_event_lines():
            assert not EMOJI_RE.search(line), f'{mid}/{event}: {line!r}'
        for mid, key, line in _all_stage_lines():
            assert not EMOJI_RE.search(line), f'{mid}/{key}: {line!r}'

    def test_pip_lines_are_lowercase(self):
        for mid, event, line in _all_event_lines():
            if mid == 'pip':
                assert line == line.lower(), f'pip/{event}: {line!r}'
        for mid, key, line in _all_stage_lines():
            if mid == 'pip':
                assert line == line.lower(), f'pip/{key}: {line!r}'

    def test_trace_lines_are_sentence_case_notes(self):
        def check(where, line):
            assert line[-1] in '.?!', f'{where}: no closing punctuation: {line!r}'
            first = line.lstrip('"\'(')[0]
            assert first.upper() == first, f'{where}: not sentence case: {line!r}'

        for mid, event, line in _all_event_lines():
            if mid == 'trace':
                check(f'trace/{event}', line)
        for mid, key, line in _all_stage_lines():
            if mid == 'trace':
                check(f'trace/{key}', line)

    def test_stage_keys_are_the_doc_list(self):
        assert list(voices.STAGE_KEYS) == STAGE_KEYS_FROM_DOC

    def test_every_stage_key_has_a_pip_and_a_trace_line(self):
        for key in STAGE_KEYS_FROM_DOC:
            assert voices.STAGE_LINES['pip'].get(key), f'pip missing {key}'
            assert voices.STAGE_LINES['trace'].get(key), f'trace missing {key}'

    def test_raster_has_no_stage_notes(self):
        """Raster keeps the server's stage text (docs/MASCOTS.md §8)."""
        assert 'raster' not in voices.STAGE_LINES


class TestPicking:
    def test_pick_line_returns_a_pool_line(self):
        for _ in range(20):
            line = voices.pick_line('pip', 'click')
            assert line in voices.POOLS['pip']['click']

    def test_pick_line_avoids_the_last_line(self):
        pool = voices.POOLS['raster']['chatter']
        for _ in range(20):
            line = voices.pick_line('raster', 'chatter', avoid=pool[0])
            assert line != pool[0]
            assert line in pool

    def test_unknown_event_uses_the_safe_default(self):
        assert voices.pick_line('pip', 'nonsense') in \
            voices.POOLS['pip']['click']
        assert voices.pick_line('raster', 'nonsense') in \
            voices.POOLS['raster']['chatter']

    def test_trace_greeting_is_silent(self):
        assert voices.pick_line('trace', 'session_hello') is None

    def test_trace_click_has_the_rare_clippy_line(self):
        line, odds = voices.RARE_LINES[('trace', 'click')]
        assert line == "It looks like you're studying. ...I'll be quiet."
        assert odds == 20

    def test_slots_are_filled_where_the_data_exists(self):
        pool = ['Progress at {progress}%, {name}.']
        voices.POOLS['_slot_probe'] = {'chatter': pool}
        try:
            line = voices.pick_line('_slot_probe', 'chatter',
                                    name='Ali', progress=60)
            assert line == 'Progress at 60%, Ali.'
        finally:
            del voices.POOLS['_slot_probe']


class TestStageAndFunctional:
    def test_stage_line_prefers_the_note(self):
        assert voices.stage_line('pip', 'generate', 'Building your lesson...') \
            == 'busy busy!'
        assert voices.stage_line('trace', 'generate', 'Building your lesson...') \
            == 'Writing it up...'

    def test_stage_line_falls_back_to_server_text(self):
        # Raster always keeps the server's text; so does an unknown key.
        assert voices.stage_line('raster', 'generate', 'Building...') \
            == 'Building...'
        assert voices.stage_line('pip', 'rag_fallback', 'Soft warning') \
            == 'Soft warning'

    def test_functional_messages_always_get_through(self):
        msg = 'Invalid file type: notes.exe'
        assert voices.functional_line('raster', msg, error=True) == msg
        assert voices.functional_line('trace', msg, error=True) == msg
        assert voices.functional_line('pip', msg, error=True) == 'uh oh! ' + msg
        # Status messages stay plain for everyone.
        assert voices.functional_line('pip', msg) == msg

    def test_functional_messages_are_capped(self):
        long_msg = 'x' * 90
        for mid in ('raster', 'pip', 'trace'):
            assert len(voices.functional_line(mid, long_msg, error=True)) \
                <= voices.MAX_LINE_LENGTH


class TestClientPayload:
    def test_payload_shape(self):
        payload = voices.client_payload('trace')
        assert payload['events']['http_404'] == ['This page came unclipped.']
        assert payload['events']['session_hello'] == []
        assert payload['stages']['read_all'] == 'Reading every page...'
        assert payload['error_prefix'] == ''
        assert payload['default_event'] == 'click'

    def test_pip_error_prefix(self):
        payload = voices.client_payload('pip')
        assert payload['error_prefix'] == 'uh oh! '

    def test_payload_covers_logged_out_and_error_pages(self):
        for mid in ('raster', 'pip', 'trace'):
            payload = voices.client_payload(mid)
            for key in ('session_hello', 'logout',
                        'http_400', 'http_403', 'http_404', 'http_500'):
                assert key in payload['events'], f'{mid} missing {key}'
        # Signup is always Raster's page (docs/MASCOTS.md sections 2, 7).
        assert 'signup_hello' in voices.client_payload('raster')['events']
