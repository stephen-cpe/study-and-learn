"""Tests for the three bubble skins (docs/MASCOTS.md section 4).

The rendered page carries the skin marker and the scripted pools for the
active mascot; the CSS defines the LCD and printout skins inside the same
outer box as the CRT.
"""
import json
import re
import tempfile
from pathlib import Path

import pytest
from cachelib import FileSystemCache

from src import create_app, db
from src.models import User

ROOT = Path(__file__).resolve().parent.parent
RETRO_CSS = ROOT / 'src' / 'static' / 'css' / 'retro.css'

SKIN_MARKERS = {'raster': 'bubble-skin-crt', 'pip': 'bubble-skin-lcd',
                'trace': 'bubble-skin-printout'}


def _config_json(body):
    m = re.search(
        r'<script type="application/json" id="mascot-config">(.*?)</script>',
        body, re.S,
    )
    assert m, 'page must render the mascot config JSON block'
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
def login_client(app):
    """A test client logged in as a user with the given mascot."""
    def _make(mascot='raster', username='bubbler'):
        with app.app_context():
            user = User(username=username,
                        email=f'{username}@example.com', mascot=mascot)
            user.set_password('testpass1')
            db.session.add(user)
            db.session.commit()
        client = app.test_client()
        client.post('/login', data={'username': username,
                                    'password': 'testpass1'})
        return client
    return _make


class TestRenderedSkins:
    def test_page_carries_the_bubble_skin_marker(self, app, login_client):
        for mascot, marker in SKIN_MARKERS.items():
            body = login_client(mascot, username=f'skin-{mascot}') \
                .get('/').data.decode('utf-8')
            assert marker in body, f'{mascot}: missing {marker}'
            cfg = _config_json(body)
            assert cfg['id'] == mascot
            assert cfg['bubble_skin'] in ('crt', 'lcd', 'printout')

    def test_anonymous_page_is_raster_and_scripted_only(self, app):
        client = app.test_client()
        body = client.get('/').data.decode('utf-8')
        assert SKIN_MARKERS['raster'] in body
        cfg = _config_json(body)
        assert cfg['id'] == 'raster'
        assert cfg['scripted_only'] is True
        # Raster's logged-out greeting must be speakable without a request.
        assert cfg['voices']['events']['session_hello']

    def test_error_page_is_scripted_only_when_logged_in(self, app,
                                                        login_client):
        """Even for a logged-in learner, the 404 page must never call
        /mascot/line — the server itself may be failing. It carries the
        http_404 line for their mascot instead."""
        client = login_client('pip', username='errpip')
        body = client.get('/definitely-not-a-page').data.decode('utf-8')
        assert SKIN_MARKERS['pip'] in body
        cfg = _config_json(body)
        assert cfg['id'] == 'pip'
        assert cfg['scripted_only'] is True
        assert cfg['voices']['events']['http_404'] == ['huh?']

    def test_signup_always_shows_raster(self, app, login_client):
        client = login_client('trace', username='signuptrace')
        body = client.get('/signup').data.decode('utf-8')
        cfg = _config_json(body)
        assert cfg['id'] == 'raster'
        assert cfg['scripted_only'] is True

    def test_dashboard_carries_the_mascot(self, app, login_client):
        body = login_client('trace', username='dashtrace') \
            .get('/dashboard').data.decode('utf-8')
        assert SKIN_MARKERS['trace'] in body


class TestSkinCss:
    def _skin_block(self, skin):
        css = RETRO_CSS.read_text(encoding='utf-8')
        m = re.search(
            r'#speech-bubble\.bubble-skin-' + skin + r'\s*\{[^}]*\}', css)
        assert m, f'no #speech-bubble.bubble-skin-{skin} block in retro.css'
        return m.group(0)

    def test_lcd_and_printout_skins_are_defined(self):
        self._skin_block('lcd')
        self._skin_block('printout')

    def test_skins_keep_the_shared_outer_size(self):
        """The skins change only what is inside the box (docs/MASCOTS.md
        section 4): no geometry overrides."""
        for skin in ('lcd', 'printout'):
            block = self._skin_block(skin)
            for prop in ('width', 'aspect-ratio', 'font-size', 'bottom',
                         'right', 'position'):
                assert not re.search(prop + r'\s*:', block), (
                    f'{skin} skin must not override {prop}'
                )

    def test_skin_colours_match_the_doc(self):
        lcd = self._skin_block('lcd')
        assert '#4d6ca1' in lcd and '#314973' in lcd, 'LCD plastic frame'
        assert '#a8c8a0' in lcd, 'muted LCD-green screen'
        assert '#0d0f1b' in lcd, 'dark LCD text'
        printout = self._skin_block('printout')
        assert '#f4f1e6' in printout and '#e2eedd' in printout, 'green-bar paper'
        assert '#2a2f3a' in printout, 'dark ink'
        assert '#cfc9b4' in printout, 'the paper edge colour'
        holes = re.search(
            r'#speech-bubble\.bubble-skin-printout::before,\s*'
            r'#speech-bubble\.bubble-skin-printout::after\s*\{[^}]*\}',
            RETRO_CSS.read_text(encoding='utf-8'),
        )
        assert holes and 'var(--az-darker)' in holes.group(0), (
            'the tractor holes must be painted --az-darker'
        )

    def test_printout_has_tractor_feed_holes(self):
        css = RETRO_CSS.read_text(encoding='utf-8')
        assert re.search(
            r'bubble-skin-printout::before[\s\S]{0,400}radial-gradient', css), (
            'the printout must punch tractor-feed holes down both edges'
        )
        assert 'bubble-skin-printout::after' in css

    def test_progress_bars_follow_the_skin(self):
        css = RETRO_CSS.read_text(encoding='utf-8')
        assert ('#speech-bubble.bubble-skin-lcd .bubble-progress-fill'
                in css), 'LCD needs its dark segmented bar'
        assert ('#speech-bubble.bubble-skin-printout .bubble-progress-fill'
                in css), 'printout needs its ink bar'
