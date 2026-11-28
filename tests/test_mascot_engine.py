"""Static contract tests for the mascot sprite player and behaviour engine.

mascot.js and retro.css run in the browser, so these tests read them as
text (the style of tests/test_crt_speech_bubble.py) and assert the
behaviours docs/MASCOTS.md sections 3, 5 and 6 require: per-frame timing,
reduced motion, tab-hidden pausing, session greeting and chatter state,
the six priority levels, and that the temporary legacy state adapter is
gone for good.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'src'
MASCOT_JS = ROOT / 'src' / 'static' / 'js' / 'mascot.js'
RETRO_CSS = ROOT / 'src' / 'static' / 'css' / 'retro.css'
MASCOT_TEMPLATE = ROOT / 'src' / 'templates' / '_mascot.html'
LESSON_DECK = ROOT / 'src' / 'templates' / 'lesson_deck.html'


def _read(path):
    return path.read_text(encoding='utf-8')


def _between(js, start_marker, end_marker):
    """The source from *start_marker* up to *end_marker* (exclusive)."""
    start = js.index(start_marker)
    return js[start:js.index(end_marker, start)]


def test_per_frame_durations_drive_the_player():
    """Every frame must hold its own manifest duration. The retired CSS
    keyframe player dropped each animation's final frame and held the
    second-to-last twice as long; the JS player fixes both."""
    js = _read(MASCOT_JS)
    css = _read(RETRO_CSS)
    assert 'steps(' not in js, 'mascot.js must not do CSS steps() timing'
    assert not re.search(r'@keyframes\s+mascot-', css), (
        'retro.css must not carry per-state mascot keyframes'
    )
    block = re.search(r'#mascot\s*\{[^}]*\}', css, re.S)
    assert block, '#mascot CSS block not found'
    assert 'steps(' not in block.group(0), (
        'the mascot box must not animate via CSS timing functions'
    )
    # Frames advance on timers fed by the manifest's per-frame durations.
    assert re.search(r'frames\s*\[', js), (
        'the player must step through the manifest duration list'
    )
    assert 'setTimeout' in js
    assert 'background-position' in js or 'backgroundPosition' in js


def test_reduced_motion_shows_the_still_frame():
    """prefers-reduced-motion: reduce shows still.png and never
    animates; bubble text appears instantly (docs/MASCOTS.md §3)."""
    js = _read(MASCOT_JS)
    assert 'prefers-reduced-motion' in js
    # The player and the typewriter both consult the shared check
    # (definition + two call sites).
    assert js.count('_prefersReducedMotion(') >= 3, (
        'both the sprite player and the typewriter must honour '
        'prefers-reduced-motion'
    )


def test_player_pauses_when_the_tab_is_hidden():
    """Animations pause on document.hidden and resume without catch-up."""
    js = _read(MASCOT_JS)
    assert 'document.hidden' in js
    assert 'visibilitychange' in js


def test_session_greeting_flag_and_chatter_timestamp():
    """hello plays once per browser session and the chatter gap carries
    across pages via sessionStorage (docs/MASCOTS.md sections 5-6)."""
    js = _read(MASCOT_JS)
    assert js.count('sessionStorage') >= 2
    keys = set(re.findall(r"'(mascot_[a-z_]+)'", js))
    assert 'mascot_greeted' in keys, 'once-per-session greeting flag missing'
    assert 'mascot_last_line_at' in keys, 'chatter timestamp missing'
    # Each backing key is written and read again (definition + 2 uses):
    # the timestamp when any line shows and when the gap is computed, the
    # flag before the greeting is played.
    assert js.count('LAST_LINE_KEY') >= 3
    assert js.count('GREETED_KEY') >= 3


def test_no_fifteen_second_chatter_interval():
    """The old 15 s setInterval chatter is gone; all timing is chained
    timers off the configured gap."""
    js = _read(MASCOT_JS)
    assert 'setInterval' not in js, 'chatter must not run on an interval'
    assert '15000' not in js


def test_chatter_and_click_talk_respect_progress():
    """While a long job runs, chatter and click-talk are suppressed but
    clicks still get a reaction (docs/MASCOTS.md section 5)."""
    js = _read(MASCOT_JS)
    chatter = js[js.index('Chatter (docs/MASCOTS.md section 5)'):]
    chatter = chatter[:chatter.index('Session greeting')]
    assert '_progressActive' in chatter
    clicks = js[js.index('Hover and clicks'):]
    clicks = clicks[:clicks.index('Sleep (docs')]
    assert '_progressActive' in clicks
    assert 'reaction' in clicks


def test_behaviour_priorities_match_mascots_doc():
    """The six priority levels of docs/MASCOTS.md section 6, in order."""
    js = _read(MASCOT_JS)
    levels = re.findall(r'PRIO_(ERROR|EVENT|CLICK|HOVER|IDLE|BASE)\s*=\s*(\d+)',
                        js)
    assert [name for name, _ in levels] == [
        'ERROR', 'EVENT', 'CLICK', 'HOVER', 'IDLE', 'BASE',
    ], 'all six priorities must exist in the spec order'
    assert [int(n) for _, n in levels] == [1, 2, 3, 4, 5, 6]


def test_legacy_state_adapter_is_gone():
    """The temporary adapter (and every old sprite state name it mapped)
    is removed: app events now go through the event map in
    window._mascotEvent (tests/test_mascot_events.py covers the map), and
    no caller sends old state names."""
    hits = []
    for path in (list((SRC / 'static' / 'js').glob('*.js'))
                 + list((SRC / 'templates').glob('*.html'))):
        text = _read(path)
        if 'LEGACY: removed in Task 5' in text:
            hits.append(path.name)
        assert 'setMascotState' not in text, (
            f'{path.name} still calls the removed setMascotState adapter'
        )
    assert hits == [], f'legacy state adapter must be gone, found in {hits}'
    js = _read(MASCOT_JS)
    for legacy in ('busy', 'busyB', 'busyC', 'happy', 'talk', 'wave'):
        assert f"'{legacy}'" not in js, (
            f'old state name {legacy!r} must not appear in mascot.js'
        )


def test_mascot_box_is_sized_from_the_manifest():
    """No fixed box size anywhere: the sprite box and the bubble
    placement derive from the active mascot's frame size (the three
    mascots have different frames; docs/MASCOTS.md section 3)."""
    tpl = _read(MASCOT_TEMPLATE)
    css = _read(RETRO_CSS)
    assert '--mascot-frame-w' in tpl and '--mascot-frame-h' in tpl
    assert 'var(--mascot-frame-w' in css
    bubble = re.search(r'#speech-bubble\s*\{[^}]*\}', css, re.S)
    assert bubble and 'var(--mascot-frame-h' in bubble.group(0), (
        'the bubble must sit relative to the mascot frame size so its '
        'tail keeps pointing at the mascot'
    )


def test_feet_stand_on_the_measured_floor():
    """The feet meet the footer's top border on every mascot page: both
    #mascot and #speech-bubble take their bottom from --mascot-floor
    (measured from .az-footer) minus the manifest ground offset, in the
    desktop rule and the phone rule alike. The bubble moves up by the
    same amount so its tail still points at the mascot."""
    css = _read(RETRO_CSS)
    tpl = _read(MASCOT_TEMPLATE)
    assert '--mascot-ground' in tpl, (
        'the manifest ground offset must reach CSS via _mascot.html'
    )
    mascot = re.search(r'#mascot\s*\{[^}]*\}', css).group(0)
    bubble = re.search(r'#speech-bubble\s*\{[^}]*\}', css).group(0)
    for block in (mascot, bubble):
        assert 'var(--mascot-floor' in block, (
            'desktop rule must position from the floor variable'
        )
        assert 'var(--mascot-ground' in block
    # The phone rules live in the media block that holds the second
    # #mascot rule.
    first = css.index('#mascot {')
    second = css.index('#mascot {', first + 1)
    phone = css[css.rindex('@media', 0, second):css.index('@media', second)]
    assert phone.count('var(--mascot-floor') >= 2, (
        'both phone rules must use the floor variable'
    )
    assert phone.count('var(--mascot-ground') >= 2


def test_mascot_js_measures_the_footer_floor():
    """mascot.js measures .az-footer's height and updates --mascot-floor
    at load and on resize, so no layout number is hard-coded."""
    js = _read(MASCOT_JS)
    assert 'az-footer' in js
    assert '--mascot-floor' in js
    assert "addEventListener('resize'" in js
    assert "addEventListener('load'" in js


def test_old_robot_is_gone():
    mascots = SRC / 'static' / 'images' / 'mascots'
    for state in ('busy', 'busyB', 'busyC', 'error', 'happy', 'idle',
                  'talk', 'wave'):
        assert not (mascots / state).exists(), (
            f'old robot state dir still present: {state}'
        )
    assert not (mascots / ('mascot-' + 'robot.png')).exists()
    assert not (mascots / ('mascot-' + 'robot-static.png')).exists()
    assert not (ROOT / ('generate_mascot' + '_anim.py')).exists()
    assert not (ROOT / 'tests' / ('test_mascot' + '_anim.py')).exists()


def test_nothing_references_the_old_robot():
    """No source or test file may reference the deleted robot. The
    needles are split so this file does not match itself."""
    needles = [
        'mascot-' + 'robot',
        'generate_mascot' + '_anim',
        'mascot-' + 'state-',
        'data-' + 'fallback-src',
        'robot-' + 'mascot',
    ]
    self_path = Path(__file__).resolve()
    scanned = 0
    for base in (SRC, ROOT / 'tests'):
        for path in base.rglob('*'):
            if not path.is_file() or path.resolve() == self_path:
                continue
            if path.suffix not in ('.py', '.js', '.css', '.html', '.md',
                                   '.json', '.yml'):
                continue
            text = path.read_text(encoding='utf-8', errors='ignore')
            scanned += 1
            for needle in needles:
                assert needle not in text, f'{path}: still references {needle}'
    assert scanned > 10, 'sanity: the scan must actually cover the tree'


def test_lesson_deck_mascot_is_a_quiet_no_op():
    """lesson_deck.html loads mascot.js without the mascot markup; the
    script must exit quietly there."""
    deck = _read(LESSON_DECK)
    assert 'js/mascot.js' in deck
    assert '_mascot.html' not in deck
    js = _read(MASCOT_JS)
    assert "getElementById('mascot')" in js
    assert "getElementById('mascot-config')" in js


# ── Task 6 coverage gaps ─────────────────────────────────────────────

def test_click_shuffle_bag_holds_exactly_one_talk_per_group():
    """docs/MASCOTS.md section 5: every group of N clicks contains one
    talk at a random position (4 for Raster, 6 for Pip/Trace). The bag
    is built once per group, so the ratio can never drift."""
    body = _between(_read(MASCOT_JS), 'function drawClickBag()',
                    'function onMascotClick()')
    assert 'var n = beh.click_talk_every;' in body, (
        'the bag size must come from the registry, not a literal'
    )
    assert 'for (var i = 0; i < n; i++)' in body
    assert "_clickBag.push(i === talkSlot ? 'line' : 'reaction');" in body, (
        'each group must hold exactly one talk and N-1 reactions'
    )
    assert 'return _clickBag.pop();' in body
    assert body.count("'line'") == 1, (
        'exactly one slot per group may be the talking one'
    )


def test_sleep_timers_pause_while_a_long_job_runs():
    """docs/MASCOTS.md section 6: the sleep timers pause during a long
    job because the mascot is working, not being ignored."""
    body = _between(_read(MASCOT_JS), 'function sleepTick()',
                    '// ── Chatter')
    assert ('if (!window._progressActive) state.sleepAccum += '
            'now - _sleepLastTick;') in body, (
        'sleepTick must not accumulate time while _progressActive is true'
    )


def test_greeting_plays_once_per_session_then_glances():
    """docs/MASCOTS.md section 6: hello plays once; later pages start
    with a silent glance instead."""
    body = _between(_read(MASCOT_JS), 'function greet()', 'function start()')
    assert '_storageGet(GREETED_KEY)' in body
    set_flag = body.index("_storageSet(GREETED_KEY, '1');")
    hello = body.index('requestOneShot(HELLO')
    assert set_flag < hello, (
        'the session flag must be set before hello plays, so a reload '
        'or navigation cannot greet twice'
    )
    assert 'page_glance_anims' in body, (
        'later pages in the session must take the silent glance branch'
    )


def test_chatter_uses_the_shared_session_timestamp_and_can_be_off():
    """docs/MASCOTS.md section 5: Raster's chatter gap is measured from
    the last line of any kind in sessionStorage, so it carries across
    pages. Pip and Trace never arm it."""
    js = _read(MASCOT_JS)
    delay = _between(js, 'function delayUntilChatter()',
                     'function scheduleChatter(')
    assert '_storageGetInt(LAST_LINE_KEY)' in delay
    assert 'beh.chatter_gap_ms' in delay
    note = _between(js, 'function noteLineShown()',
                    '// ── Session greeting')
    assert '_storageSetInt(LAST_LINE_KEY, Date.now());' in note, (
        'every line must write the shared timestamp'
    )
    assert 'scheduleChatter();' in note
    schedule = _between(js, 'function scheduleChatter(',
                        'function chatterAttempt(')
    assert 'if (!beh.chatter_enabled) return;' in schedule, (
        'the registry flag is what keeps Pip and Trace silent'
    )


# ── Task 6 bug regressions ───────────────────────────────────────────

def test_a_non_talk_line_ends_the_previous_talk_loop():
    """Bug: a click/greeting talk loop survived an event line and resumed
    after the event's bubble hid, leaving the mascot speaking silently.
    A keepAnim line now stops the talk loop; a talk line starts it."""
    body = _between(_read(MASCOT_JS), 'function talkLine(',
                    'var player = createSpritePlayer')
    keep = body.index('if (opts.keepAnim)')
    stop = body.index('_engine.stopTalking();', keep)
    start = body.index('_engine.startTalking();', keep)
    assert keep < stop < start, (
        'keepAnim lines must stop the old talk loop, and talk lines must '
        'start a new one'
    )
    assert 'if (!opts.keepAnim) _engine.startTalking();' not in body


def test_stop_talking_leaves_other_animations_alone():
    """Bug: stopTalking always returned to base, so a bubble hiding could
    cut off an unrelated one-shot. It now switches loops only when the
    talk loop itself is still current."""
    body = _between(_read(MASCOT_JS), 'function stopTalking()',
                    '// ── Idle life')
    assert ('state.kind === \'loop\''
            ' && state.currentAnim === beh.talk_anim') in body
    assert 'returnToBase();' in body


def test_clicks_do_not_interrupt_app_event_one_shots():
    """Bug: a click line could replace an event's one-shot midway. Clicks
    are lower priority than app events (docs/MASCOTS.md section 6)."""
    body = _between(_read(MASCOT_JS), 'function onMascotClick()',
                    'function onKeyDown(')
    guard = ("if (state.kind === 'oneshot'"
             " && state.prio <= PRIO_CLICK) return;")
    assert guard in body, (
        'a click during a click-or-higher one-shot must be ignored'
    )
    assert body.index(guard) < body.index('drawClickBag()'), (
        'the ignored click must not advance the shuffle bag'
    )


def test_loops_do_not_cut_equal_priority_one_shots():
    """Bug: setWorkLoop/talk could replace a running event one-shot at
    equal priority. A loop may replace a loop, never a one-shot of the
    same or higher priority; the work loop resumes afterwards."""
    body = _between(_read(MASCOT_JS), 'function requestLoop(',
                    '// After a one-shot')
    assert 'state.kind === \'oneshot\' && state.prio <= prio' in body


def test_follow_up_animation_is_chained_after_the_first():
    """Bug: relevance_weak lost `encourage` and bell_ready lost its
    glance because both animations were requested at once and only one
    pending slot exists. The follow-up now rides the first onDone."""
    row = _between(_read(MASCOT_JS), 'function playRow(',
                   'function playEvent(')
    assert '_engine.requestOneShot(anim, PRIO_EVENT, sayLine, row.follow);' \
        in row, 'the follow-up must be passed as the first request\'s follow'
    assert '_engine.requestOneShot(row.follow' not in row, (
        'the follow-up must not be requested immediately after the first'
    )


def test_follow_up_runs_before_any_held_event():
    """The chained follow-up is the next thing played; a pending event
    waits until both halves of the follow row have finished."""
    body = _between(_read(MASCOT_JS), 'function firePendingOrBase()',
                    'function requestOneShot(')
    assert body.index('state.follow') < body.index('state.pending'), (
        'state.follow must be drained before the pending event slot'
    )


def test_one_shot_reactions_cannot_loop_forever():
    """Bug: the player always followed the manifest's loop flag, so a
    one-shot using a looping animation (Pip's idle-tail-sway in click,
    hover, idle and bell reactions) never finished and blocked the
    engine. The engine's play kind is now authoritative."""
    js = _read(MASCOT_JS)
    play = _between(js, 'function play(name, opts)', 'function stop()')
    assert 'opts.loop === undefined ? !!anim.loop : !!opts.loop' in play, (
        'the player must accept a one-pass override for a looping sheet'
    )
    now = _between(js, 'function playNow(', 'function holdPending(')
    assert 'loop: opts.loop === true' in now, (
        'playNow must tell the player whether this play loops'
    )


def test_click_bag_is_not_drawn_while_a_long_job_runs():
    """Bug: a suppressed click-talk slot was consumed during a job, so a
    group could contain no talk. Progress is checked before the draw;
    clicks still get a reaction (docs/MASCOTS.md section 5)."""
    body = _between(_read(MASCOT_JS), 'function onMascotClick()',
                    'function onKeyDown(')
    assert body.index('if (window._progressActive)') \
        < body.index('drawClickBag()'), (
        'the progress guard must run before the shuffle bag is drawn'
    )
    assert 'requestOneShot(reactions[' in body, (
        'clicks during a job must still get a reaction'
    )


def test_app_events_reset_the_sleep_clock_when_they_wake_the_mascot():
    """Bug: an app event woke a powered-down mascot but left the old
    sleep debt, so the next tick put it straight back to sleep."""
    for start, end in (
        ('function requestOneShot(', 'function requestLoop('),
        ('function requestLoop(', '// After a one-shot'),
    ):
        body = _between(_read(MASCOT_JS), start, end)
        assert body.count('state.sleepAccum = 0;') == 1, (
            f'{start}: waking on an app event must reset the sleep clock'
        )


def test_cross_tab_mascot_switch_does_not_leak_the_new_voice():
    """Bug: after switching mascot in Settings, an already-open tab got
    the new mascot's line from /mascot/line and showed it in the old
    bubble. The response's mascot id is now checked against the page."""
    body = _between(_read(MASCOT_JS), 'function _resolveLine(',
                    '// ── Sprite player')
    assert 'data.mascot !== cfg.id' in body, (
        'a line for another mascot must not be shown on this page'
    )
    assert 'localLine(cfg.voices, event)' in body, (
        'the page falls back to its own scripted pool'
    )


def test_progress_text_ends_a_running_talk_loop():
    """Bug: progress.js reuses the bubble without clearing the talk
    loop, so the mascot could keep speaking after the bubble became a
    progress display. Progress text now stops the talk loop."""
    body = _between(_read(MASCOT_JS),
                    'window._bubbleTypewrite = function',
                    'window._BUBBLE_TYPEWRITER_CHAR_DELAY_MS')
    assert '_engine.stopTalking();' in body


def test_files_waiting_loop_ends_on_the_next_input():
    """docs/MASCOTS.md section 7: the waiting loop lasts until the next
    input. The document input handler clears it (the upload page re-arms
    its timer for files that are still selected)."""
    body = _between(_read(MASCOT_JS), 'function onDocumentInput()',
                    '    // Typing in a text field')
    assert "_workLoopKey === 'files_waiting'" in body
    assert "clearWorkLoop('files_waiting')" in body
