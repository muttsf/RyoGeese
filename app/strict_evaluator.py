"""Explicit offline dispatch through current-frame mapping and the pure cores.

SPDX-License-Identifier: GPL-3.0-only
This lane shares Work/Outcome with the desktop FIFO. It has no reader, history,
old adapter, previous-fact fallback or native admission toggle.
"""
from dataclasses import asdict
import json
from time import perf_counter_ns
from pipeline_types import Outcome
from reader_profile import SOURCE_CONTEXT_SHADOW_ZERO
from strict_runtime_profile import (PURPOSE, recheck_bundle, core_profile_from_bundle,
                                    input_contract_for_bundle, SHADOW_RESOURCE_FIELD_SCHEMA,
                                    TRIAL_SCHEMA, TRIAL_PURPOSE)
from strict_static import SHADOW, _SessionCandidate


class StrictEvaluator:
    def __init__(self, applied_profile, clock_ns=None):
        if getattr(applied_profile, 'purpose', None) not in (PURPOSE, TRIAL_PURPOSE):
            raise ValueError('STRICT_OFFLINE_PROFILE_PURPOSE_REQUIRED')
        self.bundle = recheck_bundle(json.loads(applied_profile.bundle_json))
        if self.bundle['purpose'] != applied_profile.purpose:
            raise ValueError('STRICT_APPLIED_PROFILE_PURPOSE_MISMATCH')
        self.current_source = self.bundle['schema'] == TRIAL_SCHEMA
        if applied_profile.identity != self.bundle['identity']:
            raise ValueError('STRICT_APPLIED_PROFILE_IDENTITY')
        if type(applied_profile.revision) is not int or applied_profile.revision < 1:
            raise ValueError('STRICT_PROFILE_REVISION_REQUIRED')
        self.applied = applied_profile
        # A new session rechecks its static import once; each frame still
        # validates all current observations, identities, clocks and gates.
        self.candidate = (_SessionCandidate(self.bundle['candidate']) if self.current_source
                          else self.bundle['candidate'])
        self.profile = core_profile_from_bundle(self.bundle)
        self.input_contract = input_contract_for_bundle(self.bundle)
        # Only the independently rechecked static bundle selects this policy.
        self.readiness_scope = self.bundle.get('readiness_scope')
        self.readiness_policy = (None if self.readiness_scope is None else
                                 self.readiness_scope['version'])
        self.rotation_policy = self.bundle.get('rotation_policy')
        self.allow_unknown_execute_hp = (
            self.current_source and self.rotation_policy is not None and
            self.bundle.get('source_context', {}).get('version') == SOURCE_CONTEXT_SHADOW_ZERO)
        self.clock_ns = clock_ns or perf_counter_ns

    def __call__(self, work):
        if work.profile_identity != self.applied.identity or work.profile_version != self.applied.revision:
            raise ValueError('STRICT_WORK_PROFILE_IDENTITY_OR_VERSION')
        if work.mode not in ('auto', 'hold'):
            raise ValueError('INVALID_STRICT_MODE')
        if self.current_source and work.stamp.clock != 'QPC_NS_FIFO_NO_DISPLAY_TTL':
            raise ValueError('CURRENT_SOURCE_QPC_WORK_REQUIRED')
        frame = {name: getattr(work.stamp, name) for name in ('session', 'revision', 'generation', 'ordinal')}
        observation = json.loads(work.observation_json)
        begin = self.clock_ns()
        from strict_frame import map_strict_snapshot, map_shadow_resource_snapshot
        if (type(observation) is not dict or
                observation.get('schema') != self.input_contract['snapshotSchema'] or
                observation.get('layout') != self.input_contract['inputLayout']):
            raise ValueError('STRICT_BUNDLE_SNAPSHOT_CONTRACT_MISMATCH')
        mapper = (map_shadow_resource_snapshot
                  if self.bundle['field_schema'] == SHADOW_RESOURCE_FIELD_SCHEMA
                  else map_strict_snapshot)
        if self.current_source:
            from strict_frame import CURRENT_SOURCE
            state = mapper(observation, self.candidate, frame,
                           readiness_policy=self.readiness_policy, source_kind=CURRENT_SOURCE)
        else:
            state = mapper(observation, self.candidate, frame,
                           readiness_policy=self.readiness_policy)
        if self.candidate['template'] == SHADOW:
            from shadow_priest_core import recommend
            options = (dict(rotation_policy_version=self.rotation_policy['version'])
                       if self.rotation_policy is not None else {})
            result = recommend(self.profile, state, infusion_mode=work.mode, form_mode=work.mode,
                               skip_execute_without_hp=self.allow_unknown_execute_hp, **options)
        else:
            from demonology.model import recommend
            options = (dict(rotation_policy_version=self.rotation_policy['version'])
                       if self.rotation_policy is not None else {})
            result = recommend(state, work.mode, **options)
        end = self.clock_ns()
        details = dict(template=self.bundle['template'], rotationRevision=self.bundle['rotation_revision'],
                       simcCommit=self.candidate['source_refs']['rotation_commit'],
                       candidateIdentity=self.candidate['identity'], profileIdentity=self.applied.identity,
                       profileVersion=self.applied.revision, purpose=self.bundle['purpose'],
                       fieldSchema=self.bundle['field_schema'], inputLayout=self.bundle['layout'],
                       providerFrame=frame, inputFieldCount=len(observation['facts']),
                       recommendation=asdict(result),
                       recommendationDisposition='replace' if result.update_recommendation else 'retain',
                       actualCastConfirmed=False, nativeCastability='UNKNOWN',
                       liveEnabled=self.bundle['liveEnabled'],
                       inputEvidence=('WGC_CURRENT_SOURCE_TRIAL_ONLY' if self.current_source
                                      else 'OFFLINE_CURRENT_FRAME_FIXTURE_ONLY'),
                       remainingGates=self.candidate['remaining_gates'],
                       configuration=dict(keys=self.bundle['keys'], mode=self.bundle['mode'],
                                          modeSource=self.bundle['mode_source'],
                                          mechanismParameters=self.candidate['mechanism_parameters']),
                       timing=dict(evaluationBeginQpcNs=begin, evaluationEndQpcNs=end))
        if self.readiness_scope is not None:
            details['readinessScope'] = self.readiness_scope
            details['rawEligibilityFilled'] = False
        if self.rotation_policy is not None:
            details['rotationPolicy'] = self.rotation_policy
            if result.skill in self.rotation_policy['action_families']:
                details['recommendationGranularity'] = 'CURRENT_BUTTON_FAMILY'
                details['specificSpellIdentity'] = 'UNKNOWN'
        if self.bundle['field_schema'] == SHADOW_RESOURCE_FIELD_SCHEMA:
            details['inputContract'] = dict(self.input_contract)
        return Outcome(work, result.skill, result.reason, work.mode,
                       json.dumps(details, ensure_ascii=False, allow_nan=False))
