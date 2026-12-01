"""
Tests for the user Settings page and persistence of user preferences.

Covers:
  - User model defaults (avatar, mascot, tts_enabled, tts_speaker,
    lesson_difficulty)
  - settings_service validators (reject junk, fall back to defaults)
  - /settings GET/POST route (login required, form persistence)
  - Mascot picker markup, selection, memory and per-user active config
  - Navbar avatar in base.html renders the user's avatar, not avatar-0.png
  - Avatar assets exist on disk in the new images/avatars/ subdirectory
"""
import json
import re
import tempfile
from pathlib import Path

import pytest
from cachelib import FileSystemCache
from PIL import Image

from src import create_app, db
from src.models import User
from src.services.mascot_registry import DEFAULT_MASCOT
from src.services.settings_service import (
    ALLOWED_AVATARS,
    DEFAULT_AVATAR,
    DEFAULT_DIFFICULTY,
    DEFAULT_TTS_SPEAKER,
    DIFFICULTY_LEVELS,
    TTS_SPEAKERS,
    apply_settings,
    validate_avatar,
    validate_difficulty,
    validate_full_name,
    validate_mascot,
    validate_nickname,
    validate_tts_speaker,
)

# ── Shared app fixture (mirrors existing test patterns) ────────────────────


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv(
        'DATABASE_URL',
        'postgresql+psycopg2://study_user:study_pass@localhost:5432/study_and_learn'
    )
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
def client(app):
    return app.test_client()


@pytest.fixture
def make_user(app):
    def _make(username='tester', password='testpass1', **kwargs):
        with app.app_context():
            user = User(username=username, email=f'{username}@example.com', **kwargs)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            return user.id
    return _make


def _login(client, username='tester', password='testpass1'):
    return client.post(
        '/login',
        data={'username': username, 'password': password},
        follow_redirects=False,
    )


def _rendered_mascot_config(body):
    match = re.search(
        r'<script type="application/json" id="mascot-config">(.*?)</script>',
        body,
        re.S,
    )
    assert match, 'page must render the mascot config JSON block'
    return json.loads(match.group(1))


def _settings_data(**overrides):
    data = {
        'avatar': 'avatar-0.png',
        'tts_enabled': '',
        'tts_speaker': 'Ava',
        'lesson_difficulty': 'Normal',
        'nickname': '',
        'full_name': '',
    }
    data.update(overrides)
    return data


# ── Validator unit tests ───────────────────────────────────────────────────


class TestSettingsServiceValidators:
    def test_known_avatar_is_kept(self):
        assert validate_avatar('avatar-3.png') == 'avatar-3.png'

    def test_unknown_avatar_falls_back_to_default(self):
        assert validate_avatar('not-an-avatar.png') == DEFAULT_AVATAR
        assert validate_avatar('') == DEFAULT_AVATAR
        assert validate_avatar(None) == DEFAULT_AVATAR

    def test_known_speaker_kept(self):
        assert validate_tts_speaker('Emma') == 'Emma'

    def test_unknown_speaker_falls_back_to_default(self):
        assert validate_tts_speaker('Zelda') == DEFAULT_TTS_SPEAKER
        assert validate_tts_speaker('') == DEFAULT_TTS_SPEAKER

    def test_known_mascots_are_kept(self):
        for mascot_id in ('raster', 'pip', 'trace'):
            assert validate_mascot(mascot_id) == mascot_id

    def test_unknown_mascot_falls_back_to_default(self):
        assert validate_mascot('') == DEFAULT_MASCOT
        assert validate_mascot(None) == DEFAULT_MASCOT
        assert validate_mascot('robot') == DEFAULT_MASCOT
        assert validate_mascot('<script>') == DEFAULT_MASCOT

    def test_known_difficulty_kept(self):
        assert validate_difficulty('Easy') == 'Easy'
        assert validate_difficulty('Hard') == 'Hard'

    def test_unknown_difficulty_falls_back_to_default(self):
        assert validate_difficulty('Insane') == DEFAULT_DIFFICULTY
        assert validate_difficulty('') == DEFAULT_DIFFICULTY

    def test_nickname_strips_and_truncates(self):
        assert validate_nickname('  Ali  ') == 'Ali'
        assert validate_nickname('x' * 50) == 'x' * 40

    def test_nickname_none_or_empty_returns_none(self):
        assert validate_nickname(None) is None
        assert validate_nickname('') is None
        assert validate_nickname('   ') is None

    def test_full_name_strips_and_truncates(self):
        assert validate_full_name('  Alice  Smith ') == 'Alice Smith'
        assert validate_full_name('y' * 90) == 'y' * 80

    def test_full_name_none_or_empty_returns_none(self):
        assert validate_full_name(None) is None
        assert validate_full_name('') is None

    def test_allowed_lists_have_expected_size(self):
        assert len(ALLOWED_AVATARS) == 15
        assert TTS_SPEAKERS == ['Ava', 'Emma', 'Ryan', 'Andrew']
        assert DIFFICULTY_LEVELS == ['Easy', 'Normal', 'Hard']

    def test_apply_settings_updates_only_changed_fields(self, app, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            changed, msg = apply_settings(user, avatar='avatar-5.png')
            assert changed is True
            assert user.avatar == 'avatar-5.png'
            assert user.tts_enabled is False
            assert user.tts_speaker == 'Ava'
            assert 'Avatar' in msg

    def test_apply_settings_ignores_unchanged_values(self, app, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            changed, _ = apply_settings(user, tts_speaker='Ava')
            assert changed is False

    def test_apply_settings_rejects_garbage_via_fallback(self, app, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            apply_settings(user, avatar='hax0r.png', tts_speaker='DropTable', lesson_difficulty='YOLO')
            assert user.avatar == DEFAULT_AVATAR
            assert user.tts_speaker == DEFAULT_TTS_SPEAKER
            assert user.lesson_difficulty == DEFAULT_DIFFICULTY

    def test_apply_settings_persists_nickname_and_full_name(self, app, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            changed, msg = apply_settings(user, nickname='Ali', full_name='Alice Smith')
            assert changed is True
            assert user.nickname == 'Ali'
            assert user.full_name == 'Alice Smith'
            assert user.display_name == 'Ali'  # nickname wins
            assert 'Nickname' in msg

    def test_apply_settings_clearing_nickname_falls_back_to_full_name(self, app, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            user.nickname = 'Ali'
            user.full_name = 'Alice Smith'
            db.session.commit()
            # Empty nickname string → validate_nickname returns None
            apply_settings(user, nickname='', full_name='Alice Smith')
            assert user.nickname is None
            assert user.display_name == 'Alice Smith'  # falls back to full_name


# ── User model defaults ────────────────────────────────────────────────────


class TestUserModelDefaults:
    def test_new_user_has_expected_settings_defaults(self, app, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            assert user.avatar == 'avatar-0.png'
            assert user.mascot == 'raster'
            assert user.tts_enabled is False
            assert user.tts_speaker == 'Ava'
            assert user.lesson_difficulty == 'Normal'
            assert user.nickname is None
            assert user.full_name is None
            assert user.display_name == 'tester'  # falls back to username


# ── /settings route ────────────────────────────────────────────────────────


class TestSettingsRoute:
    def test_anonymous_user_is_redirected_to_login(self, client):
        resp = client.get('/settings')
        assert resp.status_code in (302, 303)
        assert '/login' in resp.headers.get('Location', '')

    def test_get_renders_settings_page(self, app, client, make_user):
        make_user()
        _login(client)
        resp = client.get('/settings')
        assert resp.status_code == 200
        body = resp.get_data(as_text=True)
        assert 'Settings' in body
        assert 'avatar-0.png' in body
        # The avatar URL must point to the new avatars/ subdirectory
        assert 'images/avatars/avatar-0.png' in body
        assert 'Text to Speech' in body
        assert 'Lesson Difficulty' in body
        # The new Profile Name section must be rendered
        assert 'Profile Name' in body
        assert 'name="nickname"' in body
        assert 'name="full_name"' in body
        # The settings.js file must actually be loaded — otherwise the
        # avatar modal never opens when the user clicks their profile pic.
        assert 'js/settings.js' in body
        # All 15 avatar cells should be rendered in the modal markup
        for av in ALLOWED_AVATARS:
            assert f'images/avatars/{av}' in body

    def test_mascot_picker_is_below_profile_picture(self, app, client, make_user):
        make_user()
        _login(client)
        body = client.get('/settings').get_data(as_text=True)
        assert body.index('Change Profile Picture') < body.index('Change Mascot')
        assert body.index('Change Mascot') < body.index('Text to Speech')
        assert 'name="mascot"' in body
        assert 'Select Your Mascot' in body
        grid = re.search(r'id="mascot-grid"(.*?)</div>', body, re.S).group(1)
        assert grid.count('data-mascot=') == 3
        assert grid.count('aria-label="Select ') == 3
        for mascot_id in ('raster', 'pip', 'trace'):
            assert f'images/mascots/{mascot_id}/preview-idle.gif' in grid

    def test_current_mascot_cell_is_preselected(self, app, client, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            user.mascot = 'trace'
            db.session.commit()
        _login(client)
        body = client.get('/settings').get_data(as_text=True)
        grid = re.search(r'id="mascot-grid"(.*?)</div>', body, re.S).group(1)
        selected = [
            tag for tag in re.findall(r'<button[^>]*>', grid)
            if 'is-selected' in tag
        ]
        assert len(selected) == 1
        assert 'data-mascot="trace"' in selected[0]

    def test_mascot_memory_copy_uses_current_mascot_name(self, app, client, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            user.mascot = 'trace'
            db.session.commit()
        _login(client)
        body = client.get('/settings').get_data(as_text=True)
        assert 'Trace remembers your preferences' in body
        assert 'Trace will no longer remember' in body
        assert 'The study robot remembers' not in body
        assert 'The mascot will no longer remember' not in body

    def test_post_persists_avatar(self, app, client, make_user):
        make_user()
        _login(client)
        resp = client.post(
            '/settings',
            data={
                'avatar': 'avatar-4.png',
                'tts_enabled': '',
                'tts_speaker': 'Ava',
                'lesson_difficulty': 'Normal',
                'nickname': '',
                'full_name': '',
            },
            follow_redirects=False,
        )
        assert resp.status_code in (302, 303)
        with app.app_context():
            user = User.query.filter_by(username='tester').first()
            assert user.avatar == 'avatar-4.png'

    def test_post_persists_tts_and_difficulty(self, app, client, make_user):
        make_user()
        _login(client)
        resp = client.post(
            '/settings',
            data={
                'avatar': 'avatar-0.png',
                'tts_enabled': 'on',
                'tts_speaker': 'Ryan',
                'lesson_difficulty': 'Hard',
                'nickname': 'Bobster',
                'full_name': 'Bob Jones',
            },
            follow_redirects=False,
        )
        assert resp.status_code in (302, 303)
        with app.app_context():
            user = User.query.filter_by(username='tester').first()
            assert user.tts_enabled is True
            assert user.tts_speaker == 'Ryan'
            assert user.lesson_difficulty == 'Hard'
            assert user.nickname == 'Bobster'
            assert user.full_name == 'Bob Jones'
            assert user.display_name == 'Bobster'

    def test_post_rejects_garbage_values(self, app, client, make_user):
        make_user()
        _login(client)
        client.post(
            '/settings',
            data={
                'avatar': 'malicious.png',
                'tts_enabled': 'on',
                'tts_speaker': 'Voldemort',
                'lesson_difficulty': 'YOLO',
                'nickname': 'x' * 50,  # truncated to 40
                'full_name': 'y' * 90,  # truncated to 80
            },
            follow_redirects=False,
        )
        with app.app_context():
            user = User.query.filter_by(username='tester').first()
            assert user.avatar == 'avatar-0.png'
            assert user.tts_speaker == 'Ava'
            assert user.lesson_difficulty == 'Normal'
            assert user.tts_enabled is True  # bool field untouched
            assert user.nickname == 'x' * 40
            assert user.full_name == 'y' * 80

    def test_post_unchecked_checkbox_disables_tts(self, app, client, make_user):
        """Regression: an unchecked checkbox is absent from the POST body.
        The route must interpret that absence as False so a user who enabled
        TTS can later disable it. Previously `request.form.get('tts_enabled')`
        returned None and apply_settings skipped the field entirely."""
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            user.tts_enabled = True
            db.session.commit()
        _login(client)
        # NOTE: 'tts_enabled' intentionally omitted from the form data,
        # mirroring how a real browser submits an unchecked checkbox.
        resp = client.post(
            '/settings',
            data={
                'avatar': 'avatar-0.png',
                'tts_speaker': 'Ava',
                'lesson_difficulty': 'Normal',
                'nickname': '',
                'full_name': '',
            },
            follow_redirects=False,
        )
        assert resp.status_code in (302, 303)
        with app.app_context():
            user = db.session.get(User, uid)
            assert user.tts_enabled is False

    def test_get_reflects_existing_preferences(self, app, client, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            user.avatar = 'avatar-7.png'
            user.tts_enabled = True
            user.tts_speaker = 'Andrew'
            user.lesson_difficulty = 'Easy'
            user.nickname = 'Andy'
            db.session.commit()
        _login(client)
        body = client.get('/settings').get_data(as_text=True)
        assert 'avatar-7.png' in body
        assert 'value="Andrew" selected' in body
        # The Easy tick is the leftmost (index 0) on the slider
        assert 'value="0"' in body
        # The nickname field is pre-filled with the stored value
        assert 'value="Andy"' in body

    def test_logout_link_still_present(self, app, client, make_user):
        make_user()
        _login(client)
        body = client.get('/').get_data(as_text=True)
        assert 'Logout' in body
        assert 'Settings' in body
        assert 'Reset Password' in body


# ── Navbar avatar wiring ──────────────────────────────────────────────────


class TestNavbarAvatar:
    def test_navbar_avatar_reflects_user_choice(self, app, client, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            user.avatar = 'avatar-2.png'
            db.session.commit()
        _login(client)
        body = client.get('/').get_data(as_text=True)
        # The navbar should show the chosen avatar, not the hard-coded default
        assert 'images/avatars/avatar-2.png' in body

    def test_default_new_user_keeps_avatar_zero(self, app, client, make_user):
        make_user()
        _login(client)
        body = client.get('/').get_data(as_text=True)
        assert 'images/avatars/avatar-0.png' in body

    def test_navbar_uses_avatars_subdirectory(self, app, client, make_user):
        """After the images/ reorganization, the navbar must read from
        images/avatars/, not images/<bare-filename>."""
        make_user()
        _login(client)
        body = client.get('/').get_data(as_text=True)
        # Positive: the new path is present
        assert 'images/avatars/avatar-0.png' in body
        # Negative: the old flat path is gone
        assert "filename='images/avatar-0.png'" not in body
        assert '"images/avatar-0.png"' not in body


# ── Static asset layout (regression guard for images/ reorganization) ──────


class TestStaticAssetLayout:
    """Asserts that the on-disk layout under src/static/images/ matches
    the structure expected by the templates. If anyone moves files back
    into a flat directory, these tests will fail."""

    AVATAR_DIR = Path(__file__).resolve().parent.parent / 'src' / 'static' / 'images' / 'avatars'
    MASCOTS_DIR = Path(__file__).resolve().parent.parent / 'src' / 'static' / 'images' / 'mascots'

    def test_avatar_directory_exists(self):
        assert self.AVATAR_DIR.is_dir(), f'Missing {self.AVATAR_DIR}'

    def test_all_avatar_files_present(self):
        for i in range(15):
            assert (self.AVATAR_DIR / f'avatar-{i}.png').is_file(), (
                f'Missing avatar-{i}.png in {self.AVATAR_DIR}'
            )

    def test_all_avatars_are_square(self):
        """Avatars must always render at a square aspect ratio. Square
        source assets guarantee that at every render site (picker grid,
        profile button, navbar), regardless of object-fit mode."""
        for path in sorted(self.AVATAR_DIR.glob('avatar-*.png')):
            with Image.open(path) as img:
                width, height = img.size
            assert width == height, (
                f'{path.name} is {width}x{height}; avatars must be square'
            )

    def test_mascots_directory_has_per_mascot_dirs(self):
        for mid in ('raster', 'pip', 'trace'):
            assert (self.MASCOTS_DIR / mid).is_dir(), (
                f'Missing {self.MASCOTS_DIR / mid}'
            )

    def test_each_mascot_has_manifest_and_still(self):
        for mid in ('raster', 'pip', 'trace'):
            assert (self.MASCOTS_DIR / mid / 'manifest.json').is_file()
            assert (self.MASCOTS_DIR / mid / 'still.png').is_file()


# ── TTS voice memory (slice 3) ─────────────────────────────────────────────


class TestTtsVoiceMemory:
    def test_speaker_change_stores_procedural_memory(self, app, client, make_user):
        make_user()
        _login(client)
        client.post(
            '/settings',
            data={
                'avatar': 'avatar-0.png',
                'tts_enabled': 'on',
                'tts_speaker': 'Emma',
                'lesson_difficulty': 'Normal',
                'nickname': '',
                'full_name': '',
            },
            follow_redirects=False,
        )
        with app.app_context():
            from src.models import MascotMemory
            rows = MascotMemory.query.filter_by(memory_type='procedural').all()
            assert any('Emma' in (r.content or '') for r in rows)

    def test_unchanged_speaker_stores_no_voice_memory(self, app, client, make_user):
        make_user(tts_speaker='Ava')
        _login(client)
        client.post(
            '/settings',
            data={
                'avatar': 'avatar-0.png',
                'tts_enabled': '',
                'tts_speaker': 'Ava',
                'lesson_difficulty': 'Normal',
                'nickname': '',
                'full_name': '',
            },
            follow_redirects=False,
        )
        with app.app_context():
            from src.models import MascotMemory
            rows = MascotMemory.query.filter_by(memory_type='procedural').all()
            assert all('TTS voice' not in (r.content or '') for r in rows)


# ── Settings picker JS (static contract) ───────────────────────────────────


class TestSettingsPickerScript:
    SETTINGS_JS = Path(__file__).resolve().parent.parent / 'src' / 'static' / 'js' / 'settings.js'

    def test_both_pickers_share_one_helper(self):
        js = self.SETTINGS_JS.read_text(encoding='utf-8')
        assert js.count('function setupPicker(config)') == 1
        assert js.count('setupPicker({') == 2

    def test_mascot_hello_preview_is_cache_busted_and_capped(self):
        js = self.SETTINGS_JS.read_text(encoding='utf-8')
        assert 'preview-hello.gif?t=' in js
        assert 'Math.min(totalMs, 3500)' in js
        assert 'confirmBtn.disabled = true' in js


# ── Mascot choice (Task 3) ─────────────────────────────────────────────────


class TestMascotSelection:
    def test_post_persists_mascot_and_stores_procedural_memory(
            self, app, client, make_user):
        uid = make_user()
        _login(client)
        resp = client.post(
            '/settings',
            data=_settings_data(mascot='pip'),
            follow_redirects=False,
        )
        assert resp.status_code in (302, 303)
        with app.app_context():
            user = db.session.get(User, uid)
            assert user.mascot == 'pip'
            from src.models import MascotMemory
            rows = MascotMemory.query.filter_by(memory_type='procedural').all()
            assert len(rows) == 1
            assert rows[0].content == 'Chose Pip as study buddy'

    def test_mascot_change_flashes_display_name(self, app, client, make_user):
        make_user()
        _login(client)
        body = client.post(
            '/settings',
            data=_settings_data(mascot='pip'),
            follow_redirects=True,
        ).get_data(as_text=True)
        assert body.count('Mascot set to Pip.') == 1

    def test_invalid_mascot_saves_the_default(self, app, client, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            user.mascot = 'pip'
            db.session.commit()
        _login(client)
        client.post(
            '/settings',
            data=_settings_data(mascot='<script>'),
            follow_redirects=False,
        )
        with app.app_context():
            assert db.session.get(User, uid).mascot == 'raster'

    def test_missing_mascot_leaves_the_current_value(self, app, client, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            user.mascot = 'trace'
            db.session.commit()
        _login(client)
        client.post('/settings', data=_settings_data(), follow_redirects=False)
        with app.app_context():
            assert db.session.get(User, uid).mascot == 'trace'
            from src.models import MascotMemory
            rows = MascotMemory.query.filter_by(memory_type='procedural').all()
            assert all('study buddy' not in (r.content or '') for r in rows)

    def test_logged_in_user_sees_their_mascot_config(self, app, client, make_user):
        uid = make_user()
        with app.app_context():
            user = db.session.get(User, uid)
            user.mascot = 'trace'
            db.session.commit()
        _login(client)
        body = client.get('/').get_data(as_text=True)
        cfg = _rendered_mascot_config(body)
        assert cfg['id'] == 'trace'
        assert cfg['name'] == 'Trace'

    def test_anonymous_visitor_sees_raster_config(self, client):
        body = client.get('/').get_data(as_text=True)
        cfg = _rendered_mascot_config(body)
        assert cfg['id'] == 'raster'
        assert cfg['name'] == 'Raster'

    def test_init_db_defines_mascot_column_with_default(self):
        sql = (Path(__file__).resolve().parent.parent / 'init_db.sql').read_text(
            encoding='utf-8'
        )
        assert re.search(
            r"mascot\s+VARCHAR\(16\)\s+NOT NULL DEFAULT 'raster'", sql
        )
