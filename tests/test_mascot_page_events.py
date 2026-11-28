"""Tests for mascot page wiring: which pages carry the mascot, the
server cue that hands a reaction to the next page, and the static JS
contracts behind the event hooks (docs/MASCOTS.md sections 7 and 10).

The JS contracts are checked as text in the style of
tests/test_crt_speech_bubble.py; the page and cue behaviour runs against
a real Flask test client.
"""
import re
import tempfile
from pathlib import Path

import pytest
from cachelib import FileSystemCache

from src import create_app, db
from src.models import LessonProgress, StudyPath, User

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'src'
MASCOT_JS = SRC / 'static' / 'js' / 'mascot.js'
PROGRESS_JS = SRC / 'static' / 'js' / 'progress.js'
UPLOAD_JS = SRC / 'static' / 'js' / 'upload.js'
BASE_TEMPLATE = SRC / 'templates' / 'base.html'
LESSONS_TEMPLATE = SRC / 'templates' / 'lessons.html'


def _read(path):
    return path.read_text(encoding='utf-8')


def _config_json(body):
    m = re.search(
        r'<script type="application/json" id="mascot-config">(.*?)</script>',
        body, re.S,
    )
    assert m, 'page must render the mascot config JSON block'
    import json
    return json.loads(m.group(1))


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv(
        'DATABASE_URL',
        'postgresql+psycopg2://study_user:study_pass@localhost:5432/study_and_learn'
    )
    monkeypatch.setenv('AI_MOCK', 'true')
    monkeypatch.setenv('CI', 'true')
    with tempfile.TemporaryDirectory() as temp_dir:
        app_instance = create_app()
        app_instance.config.update({
            'TESTING': True,
            'UPLOAD_FOLDER': temp_dir,
            'WTF_CSRF_ENABLED': False,
            'SECRET_KEY': 'test-secret',
            'SESSION_TYPE': 'cachelib',
            'SESSION_CACHELIB': FileSystemCache(
                cache_dir=temp_dir, threshold=500, mode=0o700
            ),
            'SESSION_PERMANENT': False,
        })
        from flask_session import Session
        Session(app_instance)
        app_instance.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
        app_instance.extensions.pop('sqlalchemy', None)
        db.init_app(app_instance)
        with app_instance.app_context():
            db.create_all()
            yield app_instance
            db.session.remove()
            db.drop_all()


@pytest.fixture
def user_client(app):
    """A test client logged in as a regular learner."""
    with app.app_context():
        user = User(username='pageuser', email='pageuser@example.com')
        user.set_password('testpass1')
        db.session.add(user)
        db.session.commit()
    client = app.test_client()
    client.post('/login', data={'username': 'pageuser',
                                'password': 'testpass1'})
    return client


@pytest.fixture
def admin_client(app):
    with app.app_context():
        admin = User(username='pageadmin', email='pageadmin@example.com',
                     is_admin=True)
        admin.set_password('testpass1')
        db.session.add(admin)
        db.session.commit()
    client = app.test_client()
    client.post('/login', data={'username': 'pageadmin',
                                'password': 'testpass1'})
    return client


def _seed_all_passed_path(title='Finished Course'):
    user = User.query.filter_by(username='pageuser').first()
    path = StudyPath(user_id=user.id, title=title,
                     learning_goal='Learn', status='active')
    db.session.add(path)
    db.session.commit()
    for i in range(2):
        db.session.add(LessonProgress(
            study_path_id=path.id, module_index=i,
            score=90, passed=True, completed=True,
        ))
    db.session.commit()
    return path


class TestPages:
    def test_dashboard_signup_and_error_carry_the_mascot(self, app,
                                                         user_client):
        for body in (user_client.get('/dashboard').data.decode('utf-8'),
                     app.test_client().get('/signup').data.decode('utf-8'),
                     user_client.get('/definitely-not-a-page')
                     .data.decode('utf-8')):
            assert 'id="mascot"' in body
            assert 'js/mascot.js' in body

    def test_admin_reset_password_and_settings_stay_quiet(self, admin_client):
        for url in ('/admin', '/reset-password', '/settings'):
            body = admin_client.get(url).data.decode('utf-8')
            assert 'id="mascot"' not in body, f'{url} must not carry a mascot'
            assert 'mascot-config' not in body

    def test_404_renders_the_confused_reaction(self, user_client):
        body = user_client.get('/definitely-not-a-page').data.decode('utf-8')
        assert 'data-cue="http_404"' in body, (
            'the 404 page must play the http_404 reaction on load'
        )
        cfg = _config_json(body)
        assert cfg['events']['http_404']['anim'] == 'confused'
        assert cfg['voices']['events']['http_404'], (
            'the 404 line must be in the page config — error pages never '
            'make a network call for lines'
        )

    def test_anonymous_404_uses_raster(self, app):
        body = app.test_client().get('/nope-nope').data.decode('utf-8')
        cfg = _config_json(body)
        assert cfg['id'] == 'raster'
        assert cfg['scripted_only'] is True
        assert 'data-cue="http_404"' in body

    def test_signup_greets_with_the_signup_line(self, app):
        body = app.test_client().get('/signup').data.decode('utf-8')
        assert _config_json(body)['hello_event'] == 'signup_hello'

    def test_flash_categories_reach_the_mascot(self, app, user_client):
        # The login flash rode along on the first page after login.
        body = user_client.get('/dashboard').data.decode('utf-8')
        assert 'data-flash-category="success"' in body
        base = _read(BASE_TEMPLATE)
        assert 'data-flash-category' in base
        # Info flashes get no reaction (docs/MASCOTS.md section 7).
        from src.services.mascot_registry import FLASH_EVENTS
        assert 'info' not in FLASH_EVENTS


class TestCues:
    def test_path_completed_cue_is_consumed_once(self, app, user_client):
        with app.app_context():
            path = _seed_all_passed_path()
            path_id = path.id
        rv = user_client.post(f'/study-path/{path_id}/complete')
        assert rv.status_code in (301, 302)
        first = user_client.get('/dashboard').data.decode('utf-8')
        assert 'data-cue="path_completed"' in first
        second = user_client.get('/dashboard').data.decode('utf-8')
        assert 'data-cue="path_completed"' not in second, (
            'the cue must be consumed exactly once'
        )
        assert 'data-cue=""' in second

    def test_error_pages_cue_their_reaction(self, user_client):
        for url, cue in (('/definitely-not-a-page', 'http_404'),):
            body = user_client.get(url).data.decode('utf-8')
            assert f'data-cue="{cue}"' in body

    def test_lessons_ready_handoff_is_client_side(self):
        """progress.js stores the pending cue just before the hand-off
        navigation and mascot.js plays it once on arrival — no server
        time window (docs/MASCOTS.md section 7)."""
        progress = _read(PROGRESS_JS)
        js = _read(MASCOT_JS)
        store = progress.index(
            "sessionStorage.setItem('mascot_pending_cue', 'lessons_ready')")
        nav = progress.index('window.location.href = finalUrl')
        assert store < nav, (
            'the lessons_ready cue must be stored before navigating'
        )
        assert "PENDING_CUE_KEY" in js
        assert "_storageGet(PENDING_CUE_KEY)" in js
        assert "_storageSet(PENDING_CUE_KEY, '')" in js, (
            'the pending cue must be cleared once played'
        )
        # The lessons page no longer forces a happy state on load.
        lessons = _read(LESSONS_TEMPLATE)
        assert 'setMascotState' not in lessons
        assert "'happy'" not in lessons


class TestLegacyIsGone:
    def test_no_legacy_state_names_remain_in_src(self):
        for path in SRC.rglob('*'):
            if not path.is_file() or path.suffix not in (
                    '.py', '.js', '.css', '.html', '.json'):
                continue
            text = path.read_text(encoding='utf-8', errors='ignore')
            for legacy in ('busyB', 'busyC', 'setMascotState'):
                assert legacy not in text, f'{path}: still uses {legacy}'
            assert "'happy'" not in text and '"happy"' not in text, (
                f'{path}: the old happy state name must be gone'
            )


class TestStaticJsContracts:
    def _calls(self, js, name):
        """Every call to ``name(`` with its argument list, balanced."""
        calls = []
        for m in re.finditer(re.escape(name) + r'\(', js):
            depth = 1
            i = m.end()
            in_quote = None
            while i < len(js) and depth:
                ch = js[i]
                if in_quote:
                    if ch == '\\':
                        i += 1
                    elif ch == in_quote:
                        in_quote = None
                elif ch in ('"', "'"):
                    in_quote = ch
                elif ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
                i += 1
            calls.append(js[m.end():i - 1])
        return calls

    def _bubble_literals(self, js):
        """The strings handed to the bubble.

        Conservative by design: every quoted piece inside a bubble call
        counts as bubble text, and pieces joined by ``+`` count as one
        concatenated string (the class of bug behind the old over-long
        hard-timeout line).
        """
        strings = []
        for name in ('window.setBubblePersistent', 'window._mascotTalk',
                     'window._bubbleTypewrite'):
            for args in self._calls(js, name):
                group = ''
                prev_end = None
                for m in re.finditer(r"'([^']*)'|\"([^\"]*)\"", args):
                    piece = (m.group(1) if m.group(1) is not None
                             else m.group(2))
                    if prev_end is not None:
                        gap = args[prev_end:m.start()]
                        if re.fullmatch(r'\s*\+\s*', gap):
                            group += piece
                            prev_end = m.end()
                            continue
                        strings.append(group)
                    group = piece
                    prev_end = m.end()
                if group:
                    strings.append(group)
        return strings

    def test_bubble_strings_fit_the_70_char_limit(self):
        """docs/MASCOTS.md section 4: the bubble has a hard 70-character
        limit, so every literal progress.js and upload.js send to it
        must fit (the old 89-char hard-timeout line got cut off)."""
        for path in (PROGRESS_JS, UPLOAD_JS):
            for literal in self._bubble_literals(_read(path)):
                assert len(literal) <= 70, (
                    f'{path.name}: bubble string is {len(literal)} chars: '
                    f'{literal!r}'
                )

    def test_hard_timeout_message_is_short(self):
        assert 'Still working. Check back later from your Dashboard.' \
            in _read(PROGRESS_JS)

    def test_empty_pools_never_fetch_a_line(self):
        """A deliberately silent event must not cost a network call
        (e.g. Trace's session greeting)."""
        js = _read(MASCOT_JS)
        guard = "source !== 'llm' && pool.length === 0"
        assert guard in js, (
            'the line resolver must skip the request for empty pools'
        )
        assert js.index(guard) < js.index("fetch('/mascot/line"), (
            'the empty-pool skip must run before the request'
        )

    def test_logout_falls_back_to_a_plain_link(self):
        """The goodbye handler navigates on a timer (the animation or
        1.5 s, whichever comes first), a second click navigates at once,
        and the link keeps its real href so a JS failure changes
        nothing (docs/MASCOTS.md section 7)."""
        base = _read(BASE_TEMPLATE)
        assert 'id="logout-link"' in base
        assert "url_for('main.logout')" in base, (
            'the logout link must keep its real href'
        )
        js = _read(MASCOT_JS)
        handler = js[js.index("getElementById('logout-link')"):]
        handler = handler[:handler.index('Page-load moments')]
        assert 'addEventListener(\'click\'' in handler
        assert 'e.preventDefault()' in handler
        assert 'if (leaving) return;' in handler, (
            'a second click must navigate immediately'
        )
        assert 'playEvent(\'logout\'' in handler
        assert 'window.location.href = logoutLink.href' in handler
        assert 'setTimeout' in handler and 'Math.min' in handler, (
            'navigation must wait for the animation or 1.5 s, '
            'whichever comes first'
        )

    def test_recovered_flag_marks_the_error_tab(self):
        js = _read(MASCOT_JS)
        assert 'ERROR_FLAG_KEY' in js
        assert '_storageSet(ERROR_FLAG_KEY' in js, (
            'a hard error must arm the recovered flag'
        )
        assert '_storageGet(ERROR_FLAG_KEY)' in js
        assert "'recovered'" in js, (
            'the recovered row must play before the next done moment'
        )
        assert 'row.recover' in js

    def test_typing_plays_the_listening_loop(self):
        js = _read(MASCOT_JS)
        assert "playEvent('typing'" in js, (
            'typing in a text field must go through the event map'
        )
        # The 3 s idle gap lives on the map's typing row, not here.
        from src.services.mascot_registry import EVENT_MAP
        for mid, row in EVENT_MAP['typing'].items():
            assert row['idle_ms'] == 3000, mid

    def test_power_down_line_rides_with_the_pose(self):
        """Pip's "zzz..." shows with the asleep pose (keepAnim), and the
        silent mascots stay silent through the same call."""
        js = _read(MASCOT_JS)
        sleep = js[js.index('Sleep (docs/MASCOTS.md section 6)'):]
        sleep = sleep[:sleep.index('Chatter (docs/MASCOTS.md section 5)')]
        assert "sayLine('power_down', { keepAnim: true })" in sleep, (
            'the power-down line must ride with the held pose'
        )

    def test_waiting_timer_only_arms_for_unsubmitted_files(self):
        """docs/MASCOTS.md section 7: files selected but not submitted
        play the waiting loop. Activity re-arms the countdown; the loop
        itself ends on input (mascot.js), and an empty list or a submit
        leaves no timer behind."""
        js = _read(UPLOAD_JS)
        assert 'function armWaiting()' in js
        body = js[js.index('function armWaiting()'):
                  js.index('fileInput.addEventListener')]
        assert 'clearTimeout(waitingTimer);' in body
        assert 'submitted || selectedFiles.length === 0' in body
        assert "window._mascotEvent('files_waiting')" in body
        assert js.count('armWaiting();') >= 2, (
            'the timer must re-arm after choosing and after removing files'
        )
        assert 'submitted = true;' in js
        for event in ("'mousemove'", "'keydown'", "'pointerdown'",
                      "'scroll'", "'touchstart'"):
            assert event in js, f'activity event {event} must re-arm the timer'

    def test_pages_only_name_event_keys(self):
        """Call sites must never hard-code animation names: every
        mascot call in the page scripts goes through the map."""
        anims = set()
        from src.services.mascot_registry import MASCOT_IDS, load_manifest
        for mid in MASCOT_IDS:
            anims.update(load_manifest(mid)['animations'])
        for path in [p for p in (SRC / 'templates').glob('*.html')]:
            text = _read(path)
            for call in self._calls(text, 'window._mascotEvent'):
                key = call.strip().strip('()').split(',')[0].strip(' "\'')
                assert key not in anims, (
                    f'{path.name}: _mascotEvent called with an animation '
                    f'name ({key}) instead of an event key'
                )
