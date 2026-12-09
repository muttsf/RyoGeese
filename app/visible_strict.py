"""Reviewed visible-cell projection and explicit offline session dispatch.

SPDX-License-Identifier: GPL-3.0-only
No reader, capture, native admission or previous-frame cache. The declared
fixture is not authenticated live evidence; unsupported facts stay unknown.
"""
from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal
import re
from foundation.demonology_contract import Interval, integer_up_cd
from demonology.providers import FrameRef
from strict_static import recheck_record, SHADOW, DEMONOLOGY
import strict_frame as strict

SCHEMA = 'visible_current_fixture/1'
SHADOW_LAYOUT = 'L16'


def _frame(value):
    if (type(value) is not dict or
            set(value) != {'session', 'revision', 'generation', 'ordinal'}):
        raise ValueError('VISIBLE_FIXTURE_FRAME_REQUIRED')
    return FrameRef(**value)


def _rows(rows, expected):
    if type(rows) is not list or len(rows) != len(expected):
        raise ValueError('INCOMPLETE_VISIBLE_FIXTURE_FIELDS')
    by = {}
    for row in rows:
        if (type(row) is not dict or set(row) != {'name', 'status', 'value', 'reason'} or
                type(row['name']) is not str or row['name'] not in expected or row['name'] in by or
                row['status'] not in ('known', 'unknown') or
                (row['value'] is None) != (row['status'] == 'unknown') or
                type(row['value']) not in (str, int, bool, type(None)) or
                type(row['reason']) is not str or not 1 <= len(row['reason']) <= 240):
            raise ValueError('INVALID_VISIBLE_FIXTURE_FIELD')
        by[row['name']] = row
    return by


def _interval(value):
    return dict(lower=str(value.lower), upper=str(value.upper),
                lower_open=value.lower_open, upper_open=value.upper_open)


def _display_value(row):
    """Interpret the accepted ASCII dash alias without rewriting raw facts."""
    return '—' if row['value'] == '-' else row['value']


def _cooldown(row):
    if row['status'] == 'unknown':
        return None
    value = _display_value(row)
    if value == 'OK':
        return Interval.point('0')
    if type(value) is int and value > 0:
        interval = integer_up_cd(str(value))
        if interval is not None:
            return interval
    if type(value) is str and value in ('NA', '替换', '—', '?', '!', '~', ''):
        return None
    raise ValueError('INVALID_VISIBLE_FIXTURE_COOLDOWN')


def _down_duration(row):
    """Keep the engine's Down formatter precision, including its m/h unit."""
    if row['status'] == 'unknown':
        return None
    value = row['value']
    if type(value) is int and value >= 0:
        lower, step = value, 1
    elif type(value) is str and re.fullmatch(r'[1-9][0-9]*[mh]', value):
        amount = int(value[:-1])
        if value[-1] == 'm' and amount >= 60:
            raise ValueError('INVALID_VISIBLE_AURA_SECONDS')
        step = 60 if value[-1] == 'm' else 3600
        lower = amount * step
    else:
        raise ValueError('INVALID_VISIBLE_AURA_SECONDS')
    return Interval(Decimal(lower), Decimal(lower + step), upper_open=True)


def _aura_presence(presence, seconds):
    value = presence['value']
    if value is not None and type(value) is not bool:
        raise ValueError('INVALID_VISIBLE_AURA_PRESENCE')
    duration = _down_duration(seconds)
    # Known absence is already a display fact. An unread duration's diagnostic
    # wording is not a second presence signal. Retain real numeric conflicts.
    if value is False and duration is not None and duration.lower > 0:
        raise ValueError('VISIBLE_AURA_ABSENCE_CONFLICT')
    return value


def project(request, candidate, expected_frame, *, no_target_validation=False,
            source_kind='OFFLINE_FIXTURE', unconfirmed_target_validation=False,
            ignore_hp_validation=False):
    """Return a diagnostic projection; never supplies positive eligibility.

    Both frame references and profile identity are checked, but their presence
    in a fixture is not proof that a real producer captured those facts.
    """
    if type(no_target_validation) is not bool:
        raise ValueError('EXPLICIT_NO_TARGET_VALIDATION_FLAG_REQUIRED')
    if (type(unconfirmed_target_validation) is not bool or
            (unconfirmed_target_validation and
             (no_target_validation or source_kind != strict.CURRENT_SOURCE))):
        raise ValueError('EXPLICIT_CURRENT_UNCONFIRMED_TARGET_FLAG_REQUIRED')
    if type(source_kind) is not str or source_kind not in ('OFFLINE_FIXTURE', strict.CURRENT_SOURCE):
        raise ValueError('VISIBLE_INPUT_SOURCE_CONTRACT_REQUIRED')
    checked = recheck_record(candidate)
    template = checked['template']
    if (type(ignore_hp_validation) is not bool or
            (ignore_hp_validation and (source_kind != strict.CURRENT_SOURCE or
                                       template != DEMONOLOGY or unconfirmed_target_validation))):
        raise ValueError('EXPLICIT_CURRENT_DEMONOLOGY_PLAYER_FACTS_FLAG_REQUIRED')
    from demonology.fields import LAYOUT_L5, FIELDS_L5, CD_L5, map_packet
    if (type(request) is not dict or set(request) !=
            {'schema', 'source', 'template', 'layout', 'profile_identity', 'frame', 'facts'} or
            request['schema'] != SCHEMA or request['source'] != source_kind or
            request['template'] != template or request['profile_identity'] != checked['identity'] or
            request['layout'] != (SHADOW_LAYOUT if template == SHADOW else LAYOUT_L5)):
        raise ValueError('VISIBLE_FIXTURE_IDENTITY_OR_SCOPE_MISMATCH')
    frame = _frame(request['frame'])
    expected = expected_frame if isinstance(expected_frame, FrameRef) else _frame(expected_frame)
    if frame != expected:
        raise ValueError('VISIBLE_FIXTURE_FRAME_MISMATCH')
    if template == SHADOW:
        from foundation.simc_runtime.display_fields import FIELDS as SOURCE_FIELDS
    else:
        SOURCE_FIELDS = FIELDS_L5
    rows = _rows(request['facts'], SOURCE_FIELDS)
    if no_target_validation:
        target, hp = rows['C1.target_context'], rows['C1.hp_percent']
        if (target['status'] != 'known' or target['value'] != 'no_target' or
                target['reason'] != 'VISIBLE_NT_NEGATIVE_ONLY' or
                (not ignore_hp_validation and (hp['status'] != 'unknown' or hp['value'] is not None or
                                               hp['reason'] != 'NOT_APPLICABLE_NO_TARGET'))):
            raise ValueError('EXPLICIT_NO_TARGET_PAIR_REQUIRED')
    if unconfirmed_target_validation:
        target, hp = rows['C1.target_context'], rows['C1.hp_percent']
        # The source adapter already verified raw text, scope and confidence.
        # A displayed zero can drive execute without asserting a live target.
        unknown_hp = (hp['status'] == 'unknown' and hp['value'] is None and
                      hp['reason'] == 'PROFILE_OCR_LOW_CONFIDENCE')
        visible_zero = (template == SHADOW and hp['status'] == 'known' and
                        type(hp['value']) is int and hp['value'] == 0 and hp['reason'] == 'VISIBLE_INTEGER')
        if (target['status'] != 'unknown' or target['value'] is not None or
                target['reason'] != 'SOURCE_CONTEXT_NOT_OBSERVED' or
                not (unknown_hp or visible_zero)):
            raise ValueError('EXPLICIT_UNCONFIRMED_TARGET_PAIR_REQUIRED')
    output = dict(schema=strict.SCHEMA, source=source_kind, template=template,
        layout=strict.LAYOUTS[template], profile_identity=checked['identity'], frame=asdict(frame),
        facts={name: dict(status='unknown', value=None, reason='NO_VERIFIED_VISIBLE_SOURCE')
               for name in sorted(strict.FIELDS[template])})
    origins = {}

    def put(name, value, source, rule):
        if value is None:
            output['facts'][name]['reason'] = rule
        else:
            output['facts'][name] = dict(status='known',
                value=_interval(value) if isinstance(value, Interval) else value, reason=rule)
        origins[name] = dict(fields=list(source), rule=rule)

    if template == DEMONOLOGY:
        from demonology.profile import Profile
        player_options = dict(ignore_hp_validation=True) if ignore_hp_validation else {}
        state = map_packet(dict(template=template, layout=request['layout'], facts=request['facts']),
                           Profile.from_dict(checked['talent_projection']), **player_options)
        issues = tuple(issue for issue in state.issues
                       if not (no_target_validation and issue == 'EXPLICIT_NO_TARGET'))
        if issues:
            raise ValueError('VISIBLE_FIXTURE_DOMAIN_CONFLICT:' + ','.join(issues))
        if ((state.shard_max is not None and state.shard_max != 5) or
                (state.shards is not None and state.shards > 5)):
            raise ValueError('VISIBLE_FIXTURE_SHARD_RANGE_CONFLICT')
        for field, skill in CD_L5.items():
            put('own_cd.'+skill, state.own_cd[skill], [field], 'REUSED_L5_OWN_CD_ONLY')
        if state.ready.get('grimoire_imp_lord') is False:
            put('eligible.grimoire_imp_lord', False, ['A3.own_cd'],
                'VISIBLE_REPLACEMENT_EXCLUDES_BASE_ACTION')
        for name, value, source in [
                ('resource.current', state.shards, ['C2.current']),
                ('resource.maximum', state.shard_max, ['C2.maximum']),
                ('core.stacks', state.core, ['D1.presence', 'D1.stacks']),
                ('imps.count', state.imps, ['D3.presence', 'D3.count']),
                ('argus.present', state.argus, ['D2.presence']),
                ('infernal_bolt.present', state.infernal_bolt_buff, ['D4.presence']),
                ('ruination.present', state.ruination_buff, ['D5.presence'])]:
            put(name, value, source, 'REUSED_L5_CURRENT_FACT')
    else:
        target = rows['C1.target_context']
        if not no_target_validation and target['status'] == 'known':
            raise ValueError('EXPLICIT_NO_TARGET_OR_FOREIGN_CONTEXT')
        if (not no_target_validation and not unconfirmed_target_validation and
                target['reason'] != 'TARGET_IDENTITY_NOT_PROVIDED'):
            raise ValueError('INVALID_VISIBLE_TARGET_CONTEXT')
        for field, key in [('A1.display', 'blast'), ('A3.display', 'torrent'),
                           ('A4.display', 'death'), ('A5.display', 'power_infusion'),
                           ('A6.display', 'voidform')]:
            put('own_cd.'+key, _cooldown(rows[field]), [field], 'INTEGER_UP_OWN_CD_ONLY')
        for field, skill in [('A3.display', 'void_torrent'),
                             ('A4.display', 'shadow_word_death'),
                             ('A5.display', 'power_infusion'), ('A6.display', 'voidform')]:
            if _display_value(rows[field]) in ('NA', '—'):
                put('eligible.' + skill, False, [field], 'VISIBLE_ACTION_UNAVAILABLE')
        count = rows['A2.charges']
        value = _display_value(count)
        unavailable_reason = ('OBSERVED_CHARGES_UNAVAILABLE_NA' if value == 'NA'
                              else 'OBSERVED_CHARGES_UNAVAILABLE_DISPLAY')
        unavailable = value in ('NA', '—')
        if unavailable:
            value = None
        if value is not None and (type(value) is not int or not 0 <= value <= 2):
            raise ValueError('INVALID_VISIBLE_TENTACLE_CHARGES')
        put('tentacle.charges', value, ['A2.charges'],
            unavailable_reason if unavailable else 'OBSERVED_CHARGES_ONLY')
        if unavailable:
            put('eligible.tentacle_slam', False, ['A2.charges'], 'VISIBLE_ACTION_UNAVAILABLE')
        put('tentacle.recharge', _cooldown(rows['A2.recharge_display']),
            ['A2.recharge_display'], 'INTEGER_UP_NEXT_RECHARGE_ONLY')
        if _display_value(rows['A7.ready']) == '—':
            # RDY displays a dash when the current button is the base spell,
            # even if the adjacent USE glyph was unread in this frame.
            fields = ['A7.uses', 'A7.ready'] if _display_value(rows['A7.uses']) == '—' else ['A7.ready']
            put('eligible.void_volley', False, fields, 'VISIBLE_ACTION_UNAVAILABLE')
        for row_name, aura in [('B1', 'pain'), ('B2', 'touch'), ('B3', 'madness')]:
            presence, seconds = rows[row_name+'.presence'], rows[row_name+'.seconds']
            present, value = _aura_presence(presence, seconds), seconds['value']
            if present is False:
                remaining = Interval.point('0')
            elif present is True and value is not None:
                # Keep units and precision from the existing Down formatter:
                # 1m is [60,120), never an exact sixty-second assertion.
                if type(value) is int and value >= 60:
                    raise ValueError('INVALID_VISIBLE_AURA_SECONDS')
                remaining = _down_duration(seconds)
            else:
                remaining = None
            put(aura+'.present', present, [row_name+'.presence'], 'INDEPENDENT_HEALTHY_PRESENCE')
            put(aura+'.remaining', remaining, [row_name+'.presence', row_name+'.seconds'],
                'INTEGER_DOWN_UNIT_INTERVAL_OR_CONFIRMED_ABSENCE')
        for row_name, name in [('D2', 'form_up'), ('D3', 'infusion_up')]:
            value = _aura_presence(rows[row_name+'.presence'], rows[row_name+'.seconds'])
            put(name, value, [row_name+'.presence', row_name+'.seconds'], 'INDEPENDENT_HEALTHY_PRESENCE')
        # Consume the game's integer display as displayed. This integer branch
        # does not assert the unrendered internal fractional resource/HP value.
        for field, target, minimum, maximum in [
                ('C2.current', 'resource.current', 0, None),
                ('C2.maximum', 'resource.maximum', 1, None),
                ('C1.hp_percent', 'target.hp_percent', 0, 100)]:
            value = rows[field]['value']
            if value is not None and (type(value) is not int or value < minimum or
                                      (maximum is not None and value > maximum)):
                raise ValueError('INVALID_VISIBLE_INTEGER_DISPLAY:' + field)
            put(target, Interval.point(str(value)) if target == 'target.hp_percent' and value is not None else value,
                [field], 'OBSERVED_INTEGER_DISPLAY_NOT_INTERNAL_FRACTION')
        # Different observed objects and facts absent from the screen are not
        # made equivalent merely because other game displays are trusted.
        for name, source, rule in [
                ('rift_up', ['D1.presence'], 'RIFT_450193_459314_EQUIVALENCE_NOT_VERIFIED'),
                ('crushing_void.present', ['A7.uses', 'A7.ready'], 'A7_PROXY_NOT_DIRECT_BUFF'),
                ('void_volley.present', ['A7.uses', 'A7.ready'], 'A7_PROXY_NOT_DIRECT_BUFF')]:
            put(name, None, source, rule)
    # Assertion only: the mapper returns a domain State, not normalized JSON.
    # StrictEvaluator maps this exact raw observation again before recommending.
    strict.map_strict_snapshot(output, checked, frame, source_kind=source_kind)
    return dict(schema='visible-strict-fixture-projection/1', observation=output,
        source_layout=request['layout'], raw_facts=deepcopy(request['facts']), origins=origins,
        known_fields=sorted(k for k, v in output['facts'].items() if v['status'] == 'known'),
        unknown_fields=sorted(k for k, v in output['facts'].items() if v['status'] == 'unknown'),
        live_enabled=False, authenticated_live_evidence=False,
        eligibility_derived=any(k.startswith('eligible.') and v['status'] == 'known'
                                for k, v in output['facts'].items()),
        frame_identity_is_fixture_metadata_only=True)


class VisibleOfflineEvaluator:
    """Project an explicitly offline Work through the existing strict evaluator.

    The temporary Work carries the validated strict observation internally. The
    returned Outcome remains bound to the original immutable Work so the same
    FIFO, journal and presentation interfaces retain the received input.
    """

    def __init__(self, evaluator):
        from strict_evaluator import StrictEvaluator
        from strict_runtime_profile import FIELD_SCHEMA, PURPOSE
        if not isinstance(evaluator, StrictEvaluator):
            raise ValueError('VISIBLE_STRICT_EVALUATOR_REQUIRED')
        if (evaluator.applied.purpose != PURPOSE or
                evaluator.bundle['field_schema'] != FIELD_SCHEMA):
            raise ValueError('VISIBLE_OFFLINE_INTEGER_BUNDLE_REQUIRED')
        self.evaluator = evaluator

    def __call__(self, work):
        from dataclasses import replace
        import json
        from pipeline_types import Work, Outcome
        from strict_static import canonical
        if not isinstance(work, Work) or work.stamp.clock != 'OFFLINE_FIXTURE':
            raise ValueError('VISIBLE_OFFLINE_WORK_REQUIRED')
        applied = self.evaluator.applied
        if (work.profile_identity != applied.identity or type(work.profile_version) is not int or
                work.profile_version < 1 or work.profile_version != applied.revision):
            raise ValueError('STRICT_WORK_PROFILE_IDENTITY_OR_VERSION')
        frame = FrameRef.from_stamp(work.stamp)
        request = json.loads(work.observation_json)
        from reader_profile import SHADOW_SUPPLIES
        if type(request) is dict and request.get('layout') == SHADOW_SUPPLIES:
            from shadow_supply_visible import project as project_supplies
            projection = project_supplies(request, self.evaluator.candidate, frame)
        else:
            projection = project(request, self.evaluator.candidate, frame)
        projected_work = replace(work, observation_json=canonical(projection['observation']))
        result = self.evaluator(projected_work)
        details = json.loads(result.details_json)
        details['inputEvidence'] = 'OFFLINE_VISIBLE_FIXTURE_PROJECTED_ONLY'
        details['visibleProjection'] = projection
        return Outcome(work, result.skill, result.reason, result.applied_mode,
                       json.dumps(details, ensure_ascii=False, allow_nan=False))
