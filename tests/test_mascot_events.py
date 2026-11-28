"""Tests for the mascot event map and stage table.

The map in src/services/mascot_registry.py is the one place animations
are chosen: every app event (docs/MASCOTS.md section 7) and every
long-job stage key (section 8) resolves there, per mascot. These tests
keep the map in step with the doc and prove the promise of section 9:
every animation in every pack has at least one real trigger.
"""
import re
from pathlib import Path

from src.services import mascot_registry as registry

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / 'docs' / 'MASCOTS.md'

LINE_SOURCES = ('none', 'pool', 'llm', 'functional')
TOKENS = ('talk', 'glance')

# The engine's fixed triggers (docs/MASCOTS.md sections 6 and 9): the
# base loop, the sleep cycle, the greeting, the cursor/page glances and
# the talk animation. These never go through the map.
FIXED_TRIGGERS = ('idle-blink', 'sleepy', 'power-down', 'wake-up', 'hello')
GLANCES = ('look-left', 'look-right', 'look-up', 'look-down')


def _doc_section(number):
    text = DOC.read_text(encoding='utf-8')
    m = re.search(rf'## {number}\..*?(?=\n## |\Z)', text, re.S)
    assert m, f'section {number} missing from docs/MASCOTS.md'
    return m.group(0)


def _table_keys(section_text, column):
    """Every backticked key in one column of the section's first table."""
    keys = []
    for line in section_text.splitlines():
        if not line.startswith('|'):
            continue
        cells = line.split('|')
        if len(cells) < 3:
            continue
        cell = cells[column + 1]
        if set(cell.strip()) <= set('-: '):
            continue
        found = re.findall(r'`([^`]+)`', cell)
        if found and found[0] not in ('Event', 'Stage key'):
            keys.extend(found)
    return keys


def _referenced(mid):
    """Every animation name that has a real trigger for one mascot."""
    beh = registry.BEHAVIOUR[mid]
    names = set(FIXED_TRIGGERS) | set(GLANCES) | {beh['talk_anim']}
    for row in registry.EVENT_MAP.values():
        entry = row.get(mid)
        if not entry:
            continue
        for anim in (entry['anim'], entry.get('follow')):
            if anim == 'talk':
                names.add(beh['talk_anim'])
            elif anim == 'glance':
                names.update(beh['page_glance_anims'])
            elif anim:
                names.add(anim)
    for anims in registry.STAGE_ANIMS.values():
        names.add(anims[mid])
    for entry in beh['idle_pool']:
        if entry['anim'] == 'cursor-glance':
            names.update(GLANCES)
        else:
            names.add(entry['anim'])
    names.update(beh['click_reactions'])
    names.update(beh['hover_anims'])
    names.update(beh['page_glance_anims'])
    return names


class TestAnimationCoverage:
    def test_every_animation_of_every_mascot_has_a_trigger(self):
        """docs/MASCOTS.md section 9: none of the 32 animations in any
        pack is dead weight. Each one is referenced by the event map,
        the stage table, the idle/click/hover pools, or the engine's
        fixed triggers (base loop, sleep, greeting, glances, talk)."""
        missing_report = []
        for mid in registry.MASCOT_IDS:
            manifest = registry.load_manifest(mid)['animations']
            missing = sorted(set(manifest) - _referenced(mid))
            if missing:
                missing_report.append(f'{mid}: {missing}')
        assert not missing_report, (
            'animations with no trigger (docs/MASCOTS.md section 9):\n  '
            + '\n  '.join(missing_report)
        )

    def test_every_manifest_has_exactly_32(self):
        for mid in registry.MASCOT_IDS:
            assert len(registry.load_manifest(mid)['animations']) == 32


class TestMapMatchesMascotsDoc:
    def test_event_keys_match_section_7(self):
        keys = _table_keys(_doc_section(7), 1)
        assert keys, 'section 7 key column parsed empty — parser broken?'
        assert sorted(keys) == sorted(registry.EVENT_MAP), (
            'the event map and the Key column of docs/MASCOTS.md section 7 '
            'must change together'
        )

    def test_stage_keys_match_section_8(self):
        keys = _table_keys(_doc_section(8), 0)
        assert keys, 'section 8 key column parsed empty — parser broken?'
        assert sorted(keys) == sorted(registry.STAGE_ANIMS), (
            'the stage table and docs/MASCOTS.md section 8 must change '
            'together'
        )

    def test_stage_keys_match_the_voice_tables(self):
        from src.services.mascot_voices import STAGE_KEYS

        assert set(registry.STAGE_ANIMS) == set(STAGE_KEYS)


class TestRows:
    def test_rows_are_well_formed(self):
        for key, row in registry.EVENT_MAP.items():
            for mid, entry in row.items():
                assert mid in registry.MASCOT_IDS, f'{key}: unknown mascot'
                for field in ('anim', 'follow', 'line'):
                    assert field in entry, f'{key}/{mid}: {field} missing'
                assert entry['line'] in LINE_SOURCES, f'{key}/{mid}'
                animations = registry.load_manifest(mid)['animations']
                anim = entry['anim']
                if anim is None:
                    assert key == 'stage', (
                        f'{key}/{mid}: only the stage row resolves its '
                        f'animation elsewhere'
                    )
                elif anim in TOKENS and key in ('click', 'chatter', 'page_enter'):
                    pass
                else:
                    assert anim in animations, f'{key}/{mid}: {anim} missing'
                follow = entry['follow']
                if follow is not None:
                    assert follow in animations, (
                        f'{key}/{mid}: follow {follow} missing'
                    )

    def test_only_talk_moments_use_the_talk_token(self):
        """docs/MASCOTS.md sections 2 and 9: the talk animation is for
        the moments where the line is the whole moment — click-talk and
        chatter (the greeting and wake-up lines follow their own
        animations inside the engine)."""
        talk_rows = sorted(
            key for key, row in registry.EVENT_MAP.items()
            if any(e['anim'] == 'talk' for e in row.values())
        )
        assert talk_rows == ['chatter', 'click']

    def test_stage_rows_resolve_through_the_stage_table(self):
        assert all(e['anim'] is None
                   for e in registry.EVENT_MAP['stage'].values())
        for key, anims in registry.STAGE_ANIMS.items():
            for mid, anim in anims.items():
                assert anim in registry.load_manifest(mid)['animations'], (
                    f'{key}/{mid}: {anim} missing'
                )

    def test_recover_rows_are_the_done_moments(self):
        """docs/MASCOTS.md section 7: `recovered` plays before the first
        done moment after an error — the job's arrival reactions."""
        recover_rows = sorted(
            key for key, row in registry.EVENT_MAP.items()
            if any(e.get('recover') for e in row.values())
        )
        assert recover_rows == [
            'job_complete', 'lessons_ready', 'path_completed',
            'relevance_partial', 'relevance_strong', 'relevance_weak',
        ]

    def test_follow_rows_match_the_doc(self):
        """docs/MASCOTS.md section 7: weak match is warning then
        encourage (Raster only), and a ready bell is notice then a
        glance (Pip sways instead)."""
        expected = {
            'bell_ready': {
                'raster': 'look-up',
                'pip': 'idle-tail-sway',
                'trace': 'look-up',
            },
            'relevance_weak': {
                'raster': 'encourage',
                'pip': None,
                'trace': None,
            },
        }
        actual = {
            key: {mid: entry.get('follow') for mid, entry in row.items()}
            for key, row in registry.EVENT_MAP.items()
            if any(entry.get('follow') for entry in row.values())
        }
        assert actual == expected


class TestAgreedDecisions:
    def test_trace_celebrates_path_completed(self):
        """Stephen 2026-11-28: finishing a study path is the one win big
        enough for Trace to break its restraint — all three celebrate."""
        for mid in registry.MASCOT_IDS:
            assert registry.EVENT_MAP['path_completed'][mid]['anim'] \
                == 'celebrate', mid

    def test_upload_submitted_leaves_raster_silent(self):
        """docs/MASCOTS.md section 7: Raster has no line here — his stage
        narration starts straight away anyway."""
        assert registry.EVENT_MAP['upload_submitted']['raster']['line'] \
            == 'none'
        assert registry.EVENT_MAP['upload_submitted']['pip']['line'] == 'pool'

    def test_pip_power_down_says_zzz(self):
        """docs/MASCOTS.md sections 2 and 7: Pip's power-down line rides
        with the asleep pose; the others are silent."""
        assert registry.EVENT_MAP['power_down']['pip']['line'] == 'pool'
        assert registry.EVENT_MAP['power_down']['raster']['line'] == 'none'
        assert registry.EVENT_MAP['power_down']['trace']['line'] == 'none'
        from src.services.mascot_voices import POOLS
        assert POOLS['pip']['power_down'] == ['zzz...']

    def test_settings_saved_is_gone_from_map_and_doc(self):
        assert 'settings_saved' not in registry.EVENT_MAP
        assert 'settings_saved' not in _doc_section(7)

    def test_soft_warning_keys_are_flagged(self):
        assert registry.SOFT_WARNING_KEYS == ('rag_fallback',)
        assert registry.EVENT_MAP['soft_warning']['raster']['anim'] == 'warning'

    def test_flash_categories_map_to_flash_rows(self):
        assert registry.FLASH_EVENTS == {
            'success': 'flash_success',
            'danger': 'flash_danger',
            'error': 'flash_danger',
            'warning': 'flash_warning',
        }
        for key in registry.FLASH_EVENTS.values():
            assert key in registry.EVENT_MAP

    def test_config_carries_the_map_for_the_active_mascot(self):
        for mid in registry.MASCOT_IDS:
            cfg = registry.build_mascot_config(mid)
            expected = {key for key, row in registry.EVENT_MAP.items()
                        if mid in row}
            assert set(cfg['events']) == expected
            for key in expected:
                assert cfg['events'][key] == registry.EVENT_MAP[key][mid], (
                    f'{key}/{mid}'
                )
            assert set(cfg['stage_anims']) == set(registry.STAGE_ANIMS)
            assert cfg['hello_event'] == 'session_hello'
