"""Bound reader packets through the existing Work lane, explicit offline replay.

SPDX-License-Identifier: GPL-3.0-only
The packet retains its producer clocks as metadata. It is never relabeled as
live capture, and this entry does not admit a desktop reader or inherit CAL.
"""
from copy import deepcopy
from dataclasses import asdict, replace
from decimal import Decimal
import json
import math
import re

from demonology.providers import FrameRef
from demonology.model import conjunction
import reader_profile as readers
import strict_frame
from strict_static import SHADOW, DEMONOLOGY, canonical, recheck_record
import visible_strict as visible

SCHEMA = 'reader-source-replay/1'
SOURCE = 'OFFLINE_READER_REPLAY'
CURRENT_SCHEMA = 'reader-source-current/1'
CURRENT_SOURCE = strict_frame.CURRENT_SOURCE
CURRENT_CLOCK = 'QPC_NS_FIFO_NO_DISPLAY_TTL'
# Fixed input policy for an explicit offline candidate, not an OCR calibration
# or authority to consume a native source profile on the desktop.
OBSERVED_SOURCE_MINIMUM_CONFIDENCE = .85
# Base spell -> (effective replacement ID, recommended replacement action).
# The imp lord transforms into a utility spell outside the rotation.
_REPLACEMENTS = {228260: (1242173, 'void_volley'), 1276452: (132411, None),
                 105174: (434635, 'ruination')}
_SKILLS = {
    SHADOW: ('power_infusion', 'voidform', 'shadow_word_madness'),
    DEMONOLOGY: ('grimoire_imp_lord', 'hand_of_guldan', 'summon_demonic_tyrant'),
}


def observed_source_context_issue(facts):
    """Check a current numeric observation, never target identity or live proof.

    The R56 saved-image experiment used a local, less general guard on pinned
    native results. This reusable entry also rejects leading zeros and missing
    or invalid raw confidence; it does not reinterpret that frozen experiment.
    """
    if type(facts) is not list or any(type(row) is not dict for row in facts):
        return 'OBSERVED_SOURCE_FACTS_REQUIRED'
    rows = [row for row in facts if row.get('name') == 'C1.target_context']
    if len(rows) != 1:
        return 'OBSERVED_SOURCE_C1_SINGLE_ROW_REQUIRED'
    row = rows[0]
    if (row.get('scope') != 'target' or row.get('status') != 'unknown' or
            row.get('value') is not None or row.get('reason') != 'TARGET_IDENTITY_NOT_PROVIDED'):
        return 'OBSERVED_SOURCE_C1_OBSERVATION_REQUIRED'
    raw = row.get('raw_text')
    if type(raw) is not str or re.fullmatch(r'(?:100|[1-9][0-9]?)', raw) is None:
        return 'OBSERVED_SOURCE_C1_CANONICAL_1_TO_100_REQUIRED'
    confidence = row.get('confidence')
    if (type(confidence) not in (int, float) or
            not OBSERVED_SOURCE_MINIMUM_CONFIDENCE <= confidence <= 1 or
            not math.isfinite(confidence)):
        return 'OBSERVED_SOURCE_C1_CONFIDENCE_REQUIRED'
    return None


def observed_source_nt_context_issue(facts):
    """Independent negative context; never relax the numeric-only contract."""
    if type(facts) is not list or any(type(row) is not dict for row in facts):
        return 'OBSERVED_SOURCE_NT_FACTS_REQUIRED'
    context = [row for row in facts if row.get('name') == 'C1.target_context']
    hp = [row for row in facts if row.get('name') == 'C1.hp_percent']
    if len(context) != 1 or len(hp) != 1:
        return 'OBSERVED_SOURCE_NT_SINGLE_PAIR_REQUIRED'
    row, percent = context[0], hp[0]
    if (row.get('scope') != 'target' or row.get('status') != 'known' or
            row.get('value') != 'no_target' or
            row.get('reason') != 'VISIBLE_NT_NEGATIVE_ONLY' or row.get('raw_text') != 'NT'):
        return 'OBSERVED_SOURCE_EXACT_NATIVE_NT_REQUIRED'
    confidence = row.get('confidence')
    if (type(confidence) not in (int, float) or
            not OBSERVED_SOURCE_MINIMUM_CONFIDENCE <= confidence <= 1 or
            not math.isfinite(confidence)):
        return 'OBSERVED_SOURCE_NT_CONFIDENCE_REQUIRED'
    if (percent.get('scope') != 'target' or percent.get('status') != 'unknown' or
            percent.get('value') is not None or
            percent.get('reason') != 'NOT_APPLICABLE_NO_TARGET'):
        return 'OBSERVED_SOURCE_NT_HP_NOT_APPLICABLE_REQUIRED'
    return None


def unconfirmed_numeric_target_issue(packet):
    """Allow rule-scoped player advice, never confirm a target or an HP value.

    The original OCR threshold and all raw facts stay unchanged. This narrow
    case is a numeric-looking C1 whose exact value was explicitly rejected.
    Missing/blank/NT/foreign faults do not become evidence of target presence.
    """
    if (type(packet) is not dict or type(packet.get('facts')) is not list or
            any(type(row) is not dict for row in packet['facts'])):
        return 'UNCONFIRMED_TARGET_FACTS_REQUIRED'
    if type(packet.get('faults')) is not list or packet['faults']:
        return 'UNCONFIRMED_TARGET_GLOBAL_FAULT'
    rows = {name: [r for r in packet['facts'] if r.get('name') == name]
            for name in ('C1.hp_percent', 'C1.target_context')}
    if any(len(values) != 1 for values in rows.values()):
        return 'UNCONFIRMED_TARGET_SINGLE_PAIR_REQUIRED'
    hp, target = (rows[name][0] for name in rows)
    if any(r.get('scope') != 'target' or r.get('status') != 'unknown' or
           r.get('value') is not None for r in (hp, target)):
        return 'UNCONFIRMED_TARGET_UNKNOWN_PAIR_REQUIRED'
    if (hp.get('reason') != 'PROFILE_OCR_LOW_CONFIDENCE' or
            target.get('reason') != 'SOURCE_CONTEXT_NOT_OBSERVED'):
        return 'UNCONFIRMED_TARGET_OCR_REASON_REQUIRED'
    raw, confidence = hp.get('raw_text'), hp.get('confidence')
    if (type(raw) is not str or re.fullmatch(r'(?:100|[1-9][0-9]?)', raw) is None or
            target.get('raw_text') != raw):
        return 'UNCONFIRMED_TARGET_NUMERIC_SHAPE_REQUIRED'
    if (type(confidence) not in (int, float) or not math.isfinite(confidence) or
            not 0 < confidence < OBSERVED_SOURCE_MINIMUM_CONFIDENCE or
            type(target.get('confidence')) is not type(confidence) or
            target['confidence'] != confidence):
        return 'UNCONFIRMED_TARGET_REJECTED_OCR_CONFIDENCE_REQUIRED'
    return None


def observed_zero_target_issue(packet, *, template=DEMONOLOGY):
    """A displayed zero is not proof of no target or death.

    Only an exact current pair from the selected reader can supply zero.
    Preserve the known zero and unknown context; do not manufacture a target.
    """
    if (type(packet) is not dict or type(packet.get('facts')) is not list or
            any(type(row) is not dict for row in packet['facts']) or
            type(packet.get('faults')) is not list or packet['faults']):
        return 'OBSERVED_ZERO_TARGET_PACKET_REQUIRED'
    reason = {DEMONOLOGY: 'DEMO_RUNTIME_VISIBLE_INTEGER', SHADOW: 'VISIBLE_INTEGER'}.get(template)
    if reason is None:
        return 'OBSERVED_ZERO_TARGET_TEMPLATE_REQUIRED'
    pairs = [[r for r in packet['facts'] if r.get('name') == name]
             for name in ('C1.hp_percent', 'C1.target_context')]
    if any(len(pair) != 1 for pair in pairs):
        return 'OBSERVED_ZERO_TARGET_SINGLE_PAIR_REQUIRED'
    hp, target = (pair[0] for pair in pairs)
    if (hp.get('scope') != 'target' or hp.get('status') != 'known' or
            type(hp.get('value')) is not int or hp['value'] != 0 or
            hp.get('reason') != reason or
            target.get('scope') != 'target' or target.get('status') != 'unknown' or
            target.get('value') is not None or
            target.get('reason') != 'SOURCE_CONTEXT_NOT_OBSERVED' or
            hp.get('raw_text') != '0' or target.get('raw_text') != '0'):
        return 'OBSERVED_ZERO_TARGET_EXACT_PAIR_REQUIRED'
    confidence = hp.get('confidence')
    if (type(confidence) not in (int, float) or not math.isfinite(confidence) or
            not OBSERVED_SOURCE_MINIMUM_CONFIDENCE <= confidence <= 1 or
            type(target.get('confidence')) is not type(confidence) or
            target['confidence'] != confidence):
        return 'OBSERVED_ZERO_TARGET_CONFIDENCE_REQUIRED'
    return None


def demonology_player_context_issue(facts):
    """Only explicit native NT can veto player-only advice; HP is diagnostic.

    An unknown context never proves a target exists. Its OCR text, confidence
    and diagnostic reason do not become an unrelated player-fact prerequisite.
    The caller has already checked the complete packet and current R3 policy.
    """
    if type(facts) is not list or any(type(row) is not dict for row in facts):
        return 'DEMO_PLAYER_CONTEXT_FACTS_REQUIRED'
    rows = [r for r in facts if r.get('name') == 'C1.target_context']
    if len(rows) != 1 or rows[0].get('scope') != 'target':
        return 'DEMO_PLAYER_CONTEXT_SINGLE_TARGET_ROW_REQUIRED'
    row = rows[0]
    if row.get('status') == 'unknown' and row.get('value') is None:
        return None
    if (row.get('status') != 'known' or row.get('value') != 'no_target' or
            row.get('raw_text') != 'NT' or row.get('reason') != 'VISIBLE_NT_NEGATIVE_ONLY'):
        return 'DEMO_PLAYER_CONTEXT_UNKNOWN_OR_EXPLICIT_NT_REQUIRED'
    confidence = row.get('confidence')
    if (type(confidence) not in (int, float) or not math.isfinite(confidence) or
            not OBSERVED_SOURCE_MINIMUM_CONFIDENCE <= confidence <= 1):
        return 'DEMO_PLAYER_CONTEXT_NT_CONFIDENCE_REQUIRED'
    return None


def _loads(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('READER_SOURCE_DUPLICATE_JSON_KEY')
            result[key] = value
        return result
    def constant(value):
        raise ValueError('READER_SOURCE_NONFINITE_JSON_LITERAL')
    return json.loads(text, object_pairs_hook=unique, parse_constant=constant)


def _frame(value):
    return visible._frame(value) if not isinstance(value, FrameRef) else value


def _rows(packet, binding, frame, producer_session):
    if (type(producer_session) is not str or not 1 <= len(producer_session) <= 128 or
            packet.get('session') != producer_session):
        raise ValueError('READER_SOURCE_PRODUCER_SESSION_MISMATCH')
    readers.check_packet_binding(packet, binding)
    if packet.get('kind') != 'facts':
        raise ValueError('READER_SOURCE_FACTS_PACKET_REQUIRED')
    for key in ('seq', 'revision', 'generation', 'sourceOrdinal', 'qpcFrequency',
                'qpcTicks', 'receivedTicks', 'nativeFrameTicks'):
        if type(packet.get(key)) is not int or packet[key] < 0:
            raise ValueError('READER_SOURCE_EXACT_COUNTER_REQUIRED')
    if (packet['seq'] < 1 or packet['sourceOrdinal'] < 1 or packet['qpcFrequency'] < 1 or
            packet['receivedTicks'] > packet['qpcTicks']):
        raise ValueError('READER_SOURCE_INVALID_CLOCK_METADATA')
    if (packet.get('revision'), packet.get('generation'), packet.get('sourceOrdinal')) != (
            frame.revision, frame.generation, frame.ordinal):
        raise ValueError('READER_SOURCE_WORK_FRAME_MISMATCH')
    # Native Fact carries scope/raw_text/confidence too. Keep the original
    # packet intact, project only the reviewed four semantic keys.
    fields = []
    if type(packet.get('facts')) is not list or any(type(row) is not dict for row in packet['facts']):
        raise ValueError('READER_SOURCE_SEMANTIC_FIELD_REQUIRED')
    for row in packet['facts']:
        if not {'name', 'status', 'value', 'reason'}.issubset(row):
            raise ValueError('READER_SOURCE_SEMANTIC_FIELD_REQUIRED')
        fields.append({key: deepcopy(row[key]) for key in ('name', 'status', 'value', 'reason')})
    return visible._rows(fields, readers.field_names(binding['profileId'])), fields


def _apply_timing(report, packet, template, rows):
    facts = report['observation']['facts']
    def put(key, value, fields, reason):
        facts[key] = dict(value=value, status='known', reason=reason)
        report['origins'][key] = dict(fields=fields, rule=reason)

    if template == SHADOW:
        # In build 71319, 450193 is the visible eight-second self aura that
        # summons the Rift, with the same duration modifiers as driver 459314.
        present = visible._aura_presence(rows['D1.presence'], rows['D1.seconds'])
        if present is not None:
            put('rift_up', present, ['D1.presence', 'D1.seconds'], 'VISIBLE_ENTROPIC_RIFT_SUMMON_AURA')
    timing = packet.get('timing')
    if type(timing) is not dict or timing.get('schema') != 'dash-timing/1':
        return
    haste = [timing.get(field) for field in ('meleeHaste', 'spellHaste')]
    if all(type(v) is str and re.fullmatch(r'-?(?:0|[1-9][0-9]{0,2})\.[0-9]{2}', v) for v in haste):
        rate = max(map(Decimal, haste))
        if rate >= -50:
            # SimC uses the faster of melee and spell haste, floors to whole
            # milliseconds and clamps at 750 ms. Respect the display rounding.
            def gcd(percentage):
                return str(Decimal(max(750, int(150000 / (100 + percentage)))) / 1000)
            put('gcd_max', dict(lower=gcd(rate + Decimal('0.005')), upper=gcd(rate - Decimal('0.005')),
                                lower_open=False, upper_open=False),
                ['timing.meleeHaste', 'timing.spellHaste'], 'CURRENT_HASTE_GCD_MILLISECONDS')

    key = 'madness.remaining' if template == SHADOW else 'own_cd.summon_demonic_tyrant'
    if template == SHADOW and facts['madness.present']['value'] is not True:
        return
    coarse = facts[key]['value']
    token = timing.get('seconds')
    if coarse is None or type(token) is not str or not re.fullmatch(r'(?:0|[1-9][0-9]{0,2})\.[0-9]{2}', token):
        return
    # Only refine a timer when both visible displays agree in this frame.
    # The decimal display rounds to nearest; the original timer rounds up/down.
    center = Decimal(token)
    lo = max(Decimal(coarse['lower']), center - Decimal('0.005'))
    hi = min(Decimal(coarse['upper']), center + Decimal('0.005'))
    lo_open = lo == Decimal(coarse['lower']) and coarse['lower_open']
    hi_open = hi == Decimal(coarse['upper']) and coarse['upper_open']
    if lo < hi or (lo == hi and not lo_open and not hi_open):
        fields = report['origins'][key]['fields'] + ['timing.seconds']
        put(key, dict(lower=str(lo), upper=str(hi), lower_open=lo_open, upper_open=hi_open),
            fields, 'CONFIRMED_DECIMAL_DURATION')

def _source_gate(rows, slot, base_id):
    values = {part: rows[f'S{slot}.{part}']['value']
              for part in ('current_id', 'k_current', 'usable', 'no_power')}
    current = values['current_id']
    if current is not None and (type(current) is not int or current <= 0):
        raise ValueError('READER_SOURCE_POSITIVE_EXACT_ID_REQUIRED')
    for part in ('k_current', 'usable', 'no_power'):
        if values[part] is not None and type(values[part]) is not bool:
            raise ValueError('READER_SOURCE_EXACT_BOOLEAN_REQUIRED')
    known, usable, no_power = (values[x] for x in ('k_current', 'usable', 'no_power'))
    if usable is True and no_power is True:
        raise ValueError('READER_SOURCE_U_P_CONFLICT')
    replacement = _REPLACEMENTS.get(base_id)
    identity = (True if current == base_id else
                False if replacement and current == replacement[0] else None)
    resource = (True if usable is True and no_power is False else
                False if usable is False and no_power is True else None)
    if current is None:
        resource = None
    # K is only a positive gate for this exact current base action. K0 never
    # rewrites the static imported talent profile; replacement resource is not
    # borrowed by the base. CD, charges, supply and class-ready remain in core.
    base_resource = resource if identity is True else None
    gate = conjunction(identity, True if known is True else None, base_resource)
    return dict(base_id=base_id, current_id=current, k_current=known,
                identity_matches=identity, current_resource=resource,
                base_resource=base_resource, eligibility_subgate=gate,
                reason=('DECLARED_REPLACEMENT_EXCLUDES_BASE_ONLY' if identity is False else
                        'EXACT_BASE_K_POSITIVE_AND_CURRENT_RESOURCE_ONLY'))


def project_replay(request, candidate, expected_frame, *, reader_binding, producer_session,
                   observed_source_offline=False, source_context=None):
    """The existing offline entry never accepts a current-source request."""
    return _project_reader(request, candidate, expected_frame,
        reader_binding=reader_binding, producer_session=producer_session,
        observed_source_offline=observed_source_offline, source_context=source_context)


def project_current(request, candidate, expected_frame, *, reader_binding, producer_session,
                    source_trial, source_context):
    """Current producer data under an independently verified static trial."""
    checked = recheck_record(candidate)
    trial = readers.check_source_trial(source_trial, checked['template'])
    if readers.check_binding(reader_binding) != trial['binding']:
        raise ValueError('CURRENT_SOURCE_EXPECTED_BINDING_MISMATCH')
    context = readers.check_source_context(source_context, checked['template'])
    return _project_reader(request, checked, expected_frame,
        reader_binding=trial['binding'], producer_session=producer_session,
        observed_source_offline=True, source_context=context, source_kind=CURRENT_SOURCE)


def _project_reader(request, candidate, expected_frame, *, reader_binding, producer_session,
                    observed_source_offline=False, source_context=None,
                    source_kind='OFFLINE_FIXTURE'):
    """One exact packet -> existing projection -> restricted source subgates.

    Caller's independent binding and producer identity are mandatory. Both the
    request and Work frame must agree; native clock metadata remains untouched.
    Typed replay inputs are test evidence, not proof of pixels or live health.
    """
    if source_kind not in ('OFFLINE_FIXTURE', CURRENT_SOURCE):
        raise ValueError('READER_SOURCE_INPUT_CONTRACT_REQUIRED')
    current_source = source_kind == CURRENT_SOURCE
    request_schema, request_source = ((CURRENT_SCHEMA, CURRENT_SOURCE) if current_source
                                      else (SCHEMA, SOURCE))
    if type(observed_source_offline) is not bool:
        raise ValueError('EXPLICIT_OBSERVED_SOURCE_OFFLINE_FLAG_REQUIRED')
    checked = recheck_record(candidate)
    binding = readers.check_binding(reader_binding)
    profile = binding['profileId']
    if profile not in readers.ACTION_BASE_IDS or binding['templateId'] != checked['template']:
        raise ValueError('READER_SOURCE_PROFILE_OR_TEMPLATE_MISMATCH')
    if source_context is not None:
        source_context = readers.check_source_context(source_context, checked['template'])
        if not observed_source_offline:
            raise ValueError('SOURCE_CONTEXT_REQUIRES_OBSERVED_SOURCE_OFFLINE')
        if source_context['profileId'] != profile:
            raise ValueError('READER_SOURCE_CONTEXT_PROFILE_MISMATCH')
    if (type(request) is not dict or set(request) !=
            {'schema', 'source', 'profile_identity', 'frame', 'packet'} or
            request['schema'] != request_schema or request['source'] != request_source or
            request['profile_identity'] != checked['identity']):
        raise ValueError('EXPLICIT_READER_SOURCE_REPLAY_REQUIRED')
    frame = _frame(expected_frame)
    if _frame(request['frame']) != frame:
        raise ValueError('READER_SOURCE_REQUEST_FRAME_MISMATCH')
    packet = request['packet']
    if type(packet) is not dict:
        raise ValueError('READER_SOURCE_PACKET_OBJECT_REQUIRED')
    rows, fields = _rows(packet, binding, frame, producer_session)
    if (current_source and source_context is not None and
            source_context['version'] in readers.RULE_SCOPED_CONTEXT_VERSIONS and
            (type(packet.get('faults')) is not list or packet['faults'])):
        raise ValueError('CURRENT_RULE_SCOPED_GLOBAL_FAULT')
    no_target = (source_context is not None and
                 rows['C1.target_context']['status'] == 'known' and
                 rows['C1.target_context']['value'] == 'no_target')
    demo_player_only = (current_source and checked['template'] == DEMONOLOGY and
                        source_context is not None and
                        source_context['version'] in readers.PLAYER_FACTS_VERSIONS)
    target_unconfirmed = False
    if observed_source_offline:
        if demo_player_only:
            issue = demonology_player_context_issue(packet['facts'])
            target_unconfirmed = not no_target
        else:
            context_check = observed_source_nt_context_issue if no_target else observed_source_context_issue
            issue = context_check(packet['facts'])
            if (issue is not None and current_source and not no_target and
                    source_context is not None and
                    source_context['version'] in readers.RULE_SCOPED_CONTEXT_VERSIONS and
                    (unconfirmed_numeric_target_issue(packet) is None or
                     ((source_context['version'], checked['template']) in (
                         (readers.SOURCE_CONTEXT_RULE_SCOPED_ZERO, DEMONOLOGY),
                         (readers.SOURCE_CONTEXT_SHADOW_ZERO, SHADOW)) and
                      observed_zero_target_issue(packet, template=checked['template']) is None))):
                # Preserve the observed pair, including a known displayed zero.
                # No target=True, default value or historical fact is introduced.
                target_unconfirmed = True
                issue = None
        if issue is not None:
            raise ValueError(issue)
    base_fields = [row for row in fields if row['name'] not in readers.SOURCE_FIELDS]
    source_request = dict(schema=visible.SCHEMA, source=source_kind,
        template=checked['template'], profile_identity=checked['identity'],
        frame=asdict(frame), layout=(readers.SHADOW_SUPPLIES if checked['template'] == SHADOW
                                    else readers.DEMONOLOGY), facts=base_fields)
    if checked['template'] == SHADOW:
        from shadow_supply_visible import project
    else:
        project = visible.project
    # Validate all the same class fields, including contradictions, without
    # changing the observed C1 pair. A no-target report never reaches the core.
    options = dict(source_kind=source_kind) if current_source else {}
    if demo_player_only:
        options['ignore_hp_validation'] = True
    if no_target:
        options['no_target_validation'] = True
    if target_unconfirmed and checked['template'] == SHADOW:
        options['unconfirmed_target_validation'] = True
    report = project(source_request, checked, frame, **options)
    _apply_timing(report, packet, checked['template'], rows)
    gates = []
    for slot, (base_id, skill) in enumerate(zip(readers.ACTION_BASE_IDS[profile],
                                               _SKILLS[checked['template']]), 1):
        gate = _source_gate(rows, slot, base_id)
        key = 'eligible.' + skill
        display_excludes = report['observation']['facts'][key]['value'] is False
        display_origin = report['origins'].get(key) if display_excludes else None
        value = False if display_excludes else gate['eligibility_subgate']
        report['observation']['facts'][key] = dict(
            status='unknown' if value is None else 'known', value=value,
            reason=(display_origin['rule'] if display_excludes else
                    ('CURRENT_READER_ID_K_RESOURCE_SUBGATE_ONLY' if current_source
                     else 'OFFLINE_READER_ID_K_RESOURCE_SUBGATE_ONLY')))
        report['origins'][key] = dict(fields=(list(display_origin['fields']) if display_excludes else []) +
            [f'S{slot}.{part}' for part in ('current_id', 'k_current', 'usable', 'no_power')],
            rule=(display_origin['rule'] if display_excludes else
                  'CURRENT_BASE_ID_K_POSITIVE_RESOURCE_WITH_CLASS_GATES_SEPARATE'))
        # Keep the raw source subgate, but make its visible veto and final
        # projection explicit; a positive raw gate is not the emitted fact.
        gates.append(dict(skill=skill, slot=slot, display_excluded=display_excludes,
                          effective_eligibility_subgate=value, **gate))
        if gate['identity_matches'] is False and gate['current_resource'] is False:
            replacement_skill = _REPLACEMENTS[base_id][1]
            if replacement_skill is not None:
                key = 'eligible.' + replacement_skill
                if report['observation']['facts'][key]['value'] is not False:
                    reason = 'CURRENT_REPLACEMENT_INSUFFICIENT_RESOURCE'
                    report['observation']['facts'][key] = dict(status='known', value=False, reason=reason)
                    report['origins'][key] = dict(
                        fields=[f'S{slot}.{part}' for part in ('current_id', 'usable', 'no_power')],
                        rule=reason)
    strict_frame.map_strict_snapshot(report['observation'], checked, frame, source_kind=source_kind)
    report.update(schema=('reader-source-current-projection/1' if current_source
                          else 'reader-source-replay-projection/1'), source_layout=profile,
        raw_facts=deepcopy(fields), raw_packet=deepcopy(packet), reader_binding=deepcopy(binding),
        source_gates=gates, eligibility_derived=True, source_approved=False,
        live_enabled=current_source, authenticated_live_evidence=False,
        known_fields=sorted(k for k, v in report['observation']['facts'].items() if v['status'] == 'known'),
        unknown_fields=sorted(k for k, v in report['observation']['facts'].items() if v['status'] == 'unknown'))
    if observed_source_offline and not current_source:
        report.update(observed_source_offline=True,
                      context_input_contract='CANONICAL_NUMERIC_UNKNOWN_CONTEXT_ONLY',
                      context_confidence_minimum=OBSERVED_SOURCE_MINIMUM_CONFIDENCE,
                      input_contract_is_calibration=False)
    if source_context is not None:
        report.update(source_context=source_context,
                      target_context=('no_target' if no_target else
                                      'unconfirmed' if target_unconfirmed else 'numeric_observation'),
                      context_input_contract=(source_context['no_target'] if no_target
                                              else source_context['unconfirmed'] if target_unconfirmed
                                              else source_context['positive']))
    return report


class ReaderSourceReplayEvaluator:
    """Same Work/Outcome/FIFO, no startup switch or native admission flag."""
    def __init__(self, evaluator, *, reader_binding, producer_session, observed_source_offline=False,
                 _current_trial=False):
        from strict_evaluator import StrictEvaluator
        from strict_runtime_profile import FIELD_SCHEMA, PURPOSE, TRIAL_PURPOSE
        if type(observed_source_offline) is not bool:
            raise ValueError('EXPLICIT_OBSERVED_SOURCE_OFFLINE_FLAG_REQUIRED')
        if (not isinstance(evaluator, StrictEvaluator) or
                evaluator.bundle['field_schema'] != FIELD_SCHEMA):
            raise ValueError('READER_SOURCE_INTEGER_STRICT_EVALUATOR_REQUIRED')
        if type(_current_trial) is not bool:
            raise ValueError('EXPLICIT_CURRENT_SOURCE_CONTRACT_REQUIRED')
        if evaluator.bundle['purpose'] != (TRIAL_PURPOSE if _current_trial else PURPOSE):
            raise ValueError('READER_SOURCE_EVALUATOR_CONTRACT_MISMATCH')
        self.current_source = _current_trial
        self.evaluator = evaluator
        self.binding = readers.check_binding(reader_binding)
        if (self.binding['profileId'] not in readers.ACTION_BASE_IDS or
                self.binding['templateId'] != evaluator.candidate['template']):
            raise ValueError('READER_SOURCE_PROFILE_OR_TEMPLATE_MISMATCH')
        if not (_current_trial and producer_session is None) and (
                type(producer_session) is not str or not 1 <= len(producer_session) <= 128):
            raise ValueError('READER_SOURCE_PRODUCER_SESSION_REQUIRED')
        self.producer_session = producer_session
        self.observed_source_offline = observed_source_offline
        self.source_context = evaluator.bundle.get('source_context')
        if self.source_context is not None and not observed_source_offline:
            raise ValueError('SOURCE_CONTEXT_REQUIRES_OBSERVED_SOURCE_OFFLINE')
        self.source_trial = evaluator.bundle.get('source_reader') if _current_trial else None
        if _current_trial:
            trial = readers.check_source_trial(self.source_trial, evaluator.candidate['template'])
            if self.binding != trial['binding']:
                raise ValueError('CURRENT_SOURCE_EXPECTED_BINDING_MISMATCH')

    def bind_producer(self, producer_session):
        """Called by the owning Session after its Backend binding is checked."""
        if not self.current_source:
            raise ValueError('CURRENT_SOURCE_PRODUCER_BINDING_REQUIRED')
        if type(producer_session) is not str or not 1 <= len(producer_session) <= 128:
            raise ValueError('READER_SOURCE_PRODUCER_SESSION_REQUIRED')
        if self.producer_session is not None and self.producer_session != producer_session:
            raise ValueError('CURRENT_SOURCE_PRODUCER_ALREADY_BOUND')
        self.producer_session = producer_session

    def _check_current_clock(self, work, request):
        # Recheck unit conversions against the immutable Work. The owning UI
        # separately checks the packet frequency against the local QPC clock.
        # Compositor age is diagnostic; there is no TTL or native/arrival gate.
        if type(request) is not dict or type(request.get('packet')) is not dict:
            raise ValueError('CURRENT_SOURCE_PACKET_OBJECT_REQUIRED')
        packet = request['packet']
        for name in ('qpcFrequency', 'receivedTicks', 'qpcTicks', 'nativeFrameTicks'):
            if type(packet.get(name)) is not int or packet[name] < 0:
                raise ValueError('CURRENT_SOURCE_EXACT_CLOCK_REQUIRED:' + name)
        frequency = packet['qpcFrequency']
        if frequency <= 0 or packet['nativeFrameTicks'] <= 0:
            raise ValueError('CURRENT_SOURCE_POSITIVE_CLOCK_REQUIRED')
        expected = dict(received_ns=packet['receivedTicks'] * 1_000_000_000 // frequency,
                        recognized_ns=packet['qpcTicks'] * 1_000_000_000 // frequency,
                        native_ns=packet['nativeFrameTicks'] * 100)
        for name, value in expected.items():
            actual = getattr(work.stamp, name)
            if type(actual) is not int or actual != value:
                raise ValueError('CURRENT_SOURCE_STAMP_CLOCK_MISMATCH:' + name)
        if (type(work.stamp.admitted_ns) is not int or
                work.stamp.admitted_ns < expected['recognized_ns']):
            raise ValueError('CURRENT_SOURCE_ADMISSION_BEFORE_RECOGNITION')

    def _retain(self, work, reason, projection=None):
        from pipeline_types import Outcome
        begin = self.evaluator.clock_ns()
        bundle = self.evaluator.bundle
        details = dict(template=bundle['template'], rotationRevision=bundle['rotation_revision'],
            candidateIdentity=self.evaluator.candidate['identity'],
            profileIdentity=self.evaluator.applied.identity, profileVersion=self.evaluator.applied.revision,
            purpose=bundle['purpose'], fieldSchema=bundle['field_schema'], inputLayout=bundle['layout'],
            providerFrame=asdict(FrameRef.from_stamp(work.stamp)),
            recommendation=dict(skill=None, reason=reason, update_recommendation=False),
            recommendationDisposition='retain', coreInvoked=False,
            actualCastConfirmed=False, nativeCastability='UNKNOWN', liveEnabled=bundle['liveEnabled'],
            inputEvidence=('WGC_CURRENT_SOURCE_TRIAL_ONLY' if self.current_source
                           else 'OFFLINE_OBSERVED_BOUND_READER_REPLAY_ONLY'),
            sourceAgeVerified=False, sourceContext=self.source_context,
            timing=dict(evaluationBeginQpcNs=begin, evaluationEndQpcNs=self.evaluator.clock_ns()))
        if self.current_source:
            details['sourceTimeMeaning'] = 'WGC_COMPOSITOR_QPC_100NS_NOT_GAME_RENDER_TIME'
            details['calibrated'] = False
            details['sourceReaderTrial'] = self.source_trial
        if 'rotation_policy' in bundle:
            details['rotationPolicy'] = bundle['rotation_policy']
        if projection is not None:
            details['readerSourceProjection'] = projection
        else:
            details['inputRejected'] = reason
        return Outcome(work, None, reason, work.mode,
                       json.dumps(details, ensure_ascii=False, allow_nan=False))

    def __call__(self, work):
        from pipeline_types import Work, Outcome
        if not isinstance(work, Work) or work.stamp.clock != (CURRENT_CLOCK if self.current_source else 'OFFLINE_FIXTURE'):
            raise ValueError('CURRENT_SOURCE_QPC_WORK_REQUIRED' if self.current_source
                             else 'READER_SOURCE_OFFLINE_WORK_REQUIRED')
        applied = self.evaluator.applied
        if (work.profile_identity != applied.identity or type(work.profile_version) is not int or
                work.profile_version < 1 or work.profile_version != applied.revision):
            raise ValueError('STRICT_WORK_PROFILE_IDENTITY_OR_VERSION')
        if self.current_source and self.producer_session is None:
            raise ValueError('CURRENT_SOURCE_PRODUCER_NOT_BOUND')
        if work.mode not in ('auto', 'hold'):
            raise ValueError('INVALID_STRICT_MODE')
        try:
            request = _loads(work.observation_json)
            if self.current_source:
                self._check_current_clock(work, request)
                projection = project_current(request, self.evaluator.candidate,
                    FrameRef.from_stamp(work.stamp), reader_binding=self.binding,
                    producer_session=self.producer_session, source_trial=self.source_trial,
                    source_context=self.source_context)
            else:
                projection = project_replay(request, self.evaluator.candidate,
                    FrameRef.from_stamp(work.stamp), reader_binding=self.binding,
                    producer_session=self.producer_session, observed_source_offline=self.observed_source_offline,
                    source_context=self.source_context)
        except ValueError as error:
            if not self.current_source:
                raise
            return self._retain(work, 'INPUT_REJECTED:' + str(error)[:160])
        if projection.get('target_context') == 'no_target':
            return self._retain(work, 'NO_TARGET', projection)
        result = self.evaluator(replace(work, observation_json=canonical(projection['observation'])))
        details = json.loads(result.details_json)
        details.update(inputEvidence='OFFLINE_BOUND_READER_PACKET_REPLAY_ONLY',
                       readerSourceProjection=projection)
        if self.observed_source_offline:
            details['inputEvidence'] = 'OFFLINE_OBSERVED_BOUND_READER_REPLAY_ONLY'
        if self.current_source:
            details.update(inputEvidence='WGC_CURRENT_SOURCE_TRIAL_ONLY', calibrated=False,
                           sourceReaderTrial=self.source_trial, sourceAgeVerified=False,
                           sourceTimeMeaning='WGC_COMPOSITOR_QPC_100NS_NOT_GAME_RENDER_TIME')
        return Outcome(work, result.skill, result.reason, result.applied_mode,
                       json.dumps(details, ensure_ascii=False, allow_nan=False))


class ReaderSourceCurrentEvaluator(ReaderSourceReplayEvaluator):
    """Explicit current-QPC contract; it never relabels an offline Work."""
    def __init__(self, evaluator, *, reader_binding, producer_session=None):
        super().__init__(evaluator, reader_binding=reader_binding,
                         producer_session=producer_session, observed_source_offline=True,
                         _current_trial=True)
