"""Existing immutable FIFO message interface; no native capture is enabled here.

SPDX-License-Identifier: GPL-3.0-only
"""
from dataclasses import asdict
import json
from pipeline_types import Outcome
from .profile import profile_from_bundle
from .fields import map_packet
from .model import TEMPLATE, REVISION, SIMC, CORE_REACTION_POLICY, recommend
from .providers import FrameRef


class Evaluator:
    def __init__(self, applied_profile, clock_ns):
        self.identity = applied_profile.identity
        self.profile = profile_from_bundle(json.loads(applied_profile.bundle_json))
        self.clock_ns = clock_ns

    def __call__(self, work):
        if work.profile_identity != self.identity:
            raise ValueError("PROFILE_IDENTITY_MISMATCH")
        frame = FrameRef.from_stamp(work.stamp)
        begin = self.clock_ns()
        observation = json.loads(work.observation_json)
        if type(observation) is not dict or set(observation) != {"schema", "packet"} or observation["schema"] != "demonology_visible_snapshot/1":
            raise ValueError("DEMONOLOGY_OBSERVATION_REQUIRED")
        state = map_packet(observation["packet"], self.profile)
        result = recommend(state, work.mode)
        end = self.clock_ns()
        details = dict(template=TEMPLATE, rotationRevision=REVISION, simcCommit=SIMC,
                       inputLayout=observation["packet"]["layout"],
                       inputFieldCount=len(observation["packet"]["facts"]),
                       recommendation=dict(asdict(result), rotationRevision=REVISION,
                                           coreReactionPolicy=CORE_REACTION_POLICY, observedCoreStacks=state.core),
                       coreReactionPolicy=CORE_REACTION_POLICY,
                       recommendationDisposition="replace" if result.update_recommendation else "retain",
                       providerFrame=asdict(frame),
                       actualCastConfirmed=False, nativeCastability="UNKNOWN", liveEnabled=False,
                       inputEvidence="DEMONOLOGY_VISIBLE_SCALARS_ONLY_NOT_NATIVE_OCR_VALIDATION",
                       unresolvedInputs=["FULL_ACTION_ELIGIBILITY", "GCD_MAX_MAPPING",
                                         "CURRENT_ACTION_COSTS", "STATIC_ATTRIBUTE_AND_SET_MECHANISMS",
                                         "NATIVE_L4_17_FIELD_READER"],
                       configuration=self.profile.as_dict(),
                       timing=dict(evaluationBeginQpcNs=begin, evaluationEndQpcNs=end))
        return Outcome(work, result.skill, result.reason, work.mode,
                       json.dumps(details, ensure_ascii=False, allow_nan=False))
