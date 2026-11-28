"""Tests for the line generator's JSON contract, the scripted mascots,
the /mascot/line route and the long-job stage keys.

The JSON-mode fix is pinned here: call_ollama always answers JSON, so
the generator asks for {"line": "<text>"} and parses it with
llm_json.extract_json — raw JSON can never reach the bubble.
"""
import tempfile

import pytest
from cachelib import FileSystemCache

from src import create_app, db
from src.models import User
from src.services import mascot_lines as ml
from src.services import progress_tracker
from src.services.mascot_lines import generate_line
from src.services.mascot_voices import POOLS, RARE_LINES, STAGE_KEYS
from src.services.tts_worker import TTS_STAGES


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv(
        'DATABASE_URL',
        'postgresql+psycopg2://study_user:study_pass@localhost:5432/study_and_learn'
    )
    monkeypatch.setenv('AI_MOCK', 'true')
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
            user = User(username=username, email=f'{username}@example.com',
                        **kwargs)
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


def _trace_click_lines():
    """Trace's click pool plus the 1-in-20 Clippy callback."""
    return (POOLS['trace']['click']
            + [RARE_LINES[('trace', 'click')][0]])


# ── JSON-mode fix ──────────────────────────────────────────────────────────


class TestJsonContract:
    def test_json_line_parsed_exactly(self, app, make_user, monkeypatch):
        monkeypatch.setattr(ml, 'call_ollama',
                            lambda prompt: '{"line": "Ready, Stephen?"}')
        line = generate_line(make_user(), 'Stephen', 'chatter',
                             mascot_id='raster')
        assert line == 'Ready, Stephen?'

    def test_not_json_falls_back_to_scripted_line(self, app, make_user,
                                                  monkeypatch):
        monkeypatch.setattr(ml, 'call_ollama', lambda prompt: 'not json')
        line = generate_line(make_user(), 'Stephen', 'chatter',
                             mascot_id='raster')
        assert line in POOLS['raster']['chatter']

    def test_empty_line_falls_back_to_scripted_line(self, app, make_user,
                                                    monkeypatch):
        monkeypatch.setattr(ml, 'call_ollama', lambda prompt: '{"line": ""}')
        line = generate_line(make_user(), 'Stephen', 'chatter',
                             mascot_id='raster')
        assert line in POOLS['raster']['chatter']

    def test_long_line_capped_on_word_boundary(self, app, make_user,
                                               monkeypatch):
        words = ['word%02d' % i for i in range(40)]
        text = ' '.join(words)   # 200+ chars of real words
        assert len(text) > 200
        monkeypatch.setattr(ml, 'call_ollama',
                            lambda prompt: '{"line": "%s"}' % text)
        line = generate_line(make_user(), 'Stephen', 'chatter',
                             mascot_id='raster')
        assert len(line) <= 70
        assert text.startswith(line), 'the line must be cut on a word boundary'
        assert len(line) == 70 or text[len(line)] == ' '

    def test_raster_never_shows_raw_json(self, app, make_user, monkeypatch):
        """Even a chatty model that wraps the line in prose is parsed."""
        monkeypatch.setattr(
            ml, 'call_ollama',
            lambda prompt: 'Sure! Here it is: {"line": "All systems green."}')
        line = generate_line(make_user(), 'Stephen', 'chatter',
                             mascot_id='raster')
        assert line == 'All systems green.'


# ── Pip and Trace never call the LLM ───────────────────────────────────────


class TestScriptedMascots:
    def test_pip_line_without_the_llm(self, app, make_user, monkeypatch):
        def explode(prompt):
            raise AssertionError('Pip must never call the LLM')
        monkeypatch.setattr(ml, 'call_ollama', explode)
        uid = make_user(username='pipfan', mascot='pip')
        line = generate_line(uid, 'Pipfan', 'click', mascot_id='pip')
        assert line in POOLS['pip']['click']

    def test_trace_line_without_the_llm(self, app, make_user, monkeypatch):
        def explode(prompt):
            raise AssertionError('Trace must never call the LLM')
        monkeypatch.setattr(ml, 'call_ollama', explode)
        uid = make_user(username='tracefan', mascot='trace')
        line = generate_line(uid, 'Tracefan', 'job_complete', mascot_id='trace')
        assert line in POOLS['trace']['job_complete']

    def test_route_serves_pip_and_trace_without_the_llm(self, app, client,
                                                        make_user,
                                                        monkeypatch):
        def explode(prompt):
            raise AssertionError('Pip/Trace must never call the LLM')
        monkeypatch.setattr(ml, 'call_ollama', explode)
        for username, mascot in (('pipfan', 'pip'), ('tracefan', 'trace')):
            make_user(username=username, mascot=mascot)
            _login(client, username)
            resp = client.get('/mascot/line?context=click')
            assert resp.status_code == 200
            data = resp.get_json()
            assert data['mascot'] == mascot
            expected = (_trace_click_lines() if mascot == 'trace'
                        else POOLS[mascot]['click'])
            assert data['text'] in expected


# ── Cache isolation ────────────────────────────────────────────────────────


class TestCacheIsolation:
    def test_cache_keyed_by_user_mascot_and_event(self, app, make_user,
                                                  monkeypatch):
        calls = []

        def fake_llm(prompt):
            calls.append(prompt)
            return '{"line": "Raster speaks."}'
        monkeypatch.setattr(ml, 'call_ollama', fake_llm)
        ml._line_cache.clear()
        ml._last_line.clear()

        uid = make_user()
        raster_line = generate_line(uid, 'Bobby', 'chatter',
                                    mascot_id='raster')
        # Same user + event again: served from cache, no second LLM call.
        generate_line(uid, 'Bobby', 'chatter', mascot_id='raster')
        assert len(calls) == 1
        assert raster_line == 'Raster speaks.'

        # Same user + event, different mascot: a different cache entry
        # that can never serve the previous mascot's line.
        pip_line = generate_line(uid, 'Bobby', 'chatter', mascot_id='pip')
        assert len(calls) == 1
        assert pip_line != raster_line
        assert (uid, 'raster', 'chatter') in ml._line_cache
        assert (uid, 'pip', 'chatter') in ml._line_cache

    def test_no_repeat_state_is_per_mascot(self, app, make_user):
        """A line said by one mascot does not constrain another, and the
        line said last (on any event) is not repeated."""
        uid = make_user()
        first = generate_line(uid, 'Bobby', 'click', mascot_id='pip')
        second = generate_line(uid, 'Bobby', 'job_complete', mascot_id='pip')
        assert second != first
        trace_line = generate_line(uid, 'Bobby', 'click', mascot_id='trace')
        assert trace_line in _trace_click_lines()


# ── /mascot/line route ─────────────────────────────────────────────────────


class TestRouteContract:
    def test_mascot_comes_from_the_user_not_the_query(self, app, client,
                                                      make_user):
        make_user(username='pipfan', mascot='pip')
        _login(client, 'pipfan')
        resp = client.get('/mascot/line?context=click&mascot=trace')
        data = resp.get_json()
        assert data['mascot'] == 'pip'
        assert data['text'] in POOLS['pip']['click']

    def test_event_keys_are_accepted(self, app, client, make_user):
        make_user()
        _login(client)
        for event in ('session_hello', 'chatter', 'click', 'wake_up',
                      'job_complete', 'lessons_ready', 'weak_signals',
                      'suggestions_found', 'path_completed',
                      'relevance_strong', 'relevance_partial',
                      'relevance_weak'):
            resp = client.get(f'/mascot/line?context={event}')
            assert resp.status_code == 200
            assert resp.get_json()['mascot'] == 'raster'


# ── Stage keys ─────────────────────────────────────────────────────────────


class TestStageKeys:
    def test_every_stage_dict_has_a_key_from_the_doc(self):
        for stage in (progress_tracker.PROCESS_STAGES
                      + progress_tracker.GENERATE_STAGES):
            assert stage['key'] in STAGE_KEYS, stage
        for stage in TTS_STAGES:
            assert stage['key'] in STAGE_KEYS, stage

    def test_stage_keys_are_unique_per_list(self):
        process = [s['key'] for s in progress_tracker.PROCESS_STAGES]
        generate = [s['key'] for s in progress_tracker.GENERATE_STAGES]
        tts = [s['key'] for s in TTS_STAGES]
        assert len(process) == len(set(process))
        assert len(generate) == len(set(generate))
        assert len(tts) == len(set(tts))

    def test_progress_entry_carries_the_key(self):
        task_id = progress_tracker.create_task()
        assert progress_tracker.get_progress(task_id)['key'] == 'parse'
        progress_tracker.update_progress(task_id, 2)
        assert progress_tracker.get_progress(task_id)['key'] == 'retrieve'
        # The TTS worker publishes its stage keys cosmetically.
        progress_tracker.update_cosmetic(task_id, key='tts_record')
        assert progress_tracker.get_progress(task_id)['key'] == 'tts_record'
        progress_tracker.cleanup_task(task_id)

    def test_progress_json_includes_the_key(self, client):
        task_id = progress_tracker.create_task(
            task_id='stage-key-probe', stages=progress_tracker.PROCESS_STAGES)
        try:
            data = client.get(f'/progress?task_id={task_id}').get_json()
            assert data['key'] == 'upload'
            assert 'mascot' in data and 'mascot_state' in data
        finally:
            progress_tracker.cleanup_task(task_id)

    def test_soft_warning_and_map_step_keys(self):
        """The RAG fallback is a soft warning; the map step publishes
        read_all (docs/MASCOTS.md sections 7-8)."""
        from pathlib import Path

        processing = (Path(ml.__file__).resolve().parent.parent
                      / 'routes' / 'processing.py')
        text = processing.read_text(encoding='utf-8')
        assert "key='rag_fallback'" in text
        assert "key='read_all'" in text
