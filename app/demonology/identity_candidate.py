"""OFFLINE synthetic candidate for one negative action-identity gate.

SPDX-License-Identifier: GPL-3.0-only
Caller-supplied metadata is a fixture claim, never verified physical evidence.
This module registers no reader/provider and must not admit live observations.
It neither measures cooldowns nor establishes positive action eligibility.
"""
from copy import deepcopy
from dataclasses import dataclass, field
import json
from typing import Optional

from .model import State, TEMPLATE
from .providers import FrameRef, EligibilityEvidence, eligibility

SOURCE = "OFFLINE_SYNTHETIC_REVIEW_REQUIRED"
SKILL = "grimoire_imp_lord"


@dataclass(frozen=True)
class OfflineIdentityCandidate:
    observation_json: str
    negative_gate: Optional[bool]
    evidence_level: str = field(default=SOURCE, init=False)
    source_approved: bool = field(default=False, init=False)
    live_enabled: bool = field(default=False, init=False)

    def __post_init__(self):
        if self.negative_gate is not None and self.negative_gate is not False:
            raise ValueError("OFFLINE_IDENTITY_NEGATIVE_OR_UNKNOWN_ONLY")


def offline_replacement_identity(observation, candidate, expected_frame, fixture):
    """Prepare an isolated strict fixture; only a confirmed fixture may say False.

    The existing strict bridge rechecks the profile and full exact work context.
    Unknown eligibility/CD input is required; known facts are never overwritten.
    All fixture identity claims still require source review and game validation.
    No source approval, cooldown value, True gate, cache or fallback is produced.
    """
    from strict_frame import map_strict_snapshot
    if type(expected_frame) is not FrameRef:
        raise ValueError("OFFLINE_IDENTITY_FRAME_REQUIRED")
    state = map_strict_snapshot(observation, candidate, expected_frame)
    if observation["template"] != TEMPLATE or not isinstance(state, State):
        raise ValueError("OFFLINE_DEMONOLOGY_IDENTITY_REQUIRED")
    if state.own_cd[SKILL] is not None or state.ready[SKILL] is not None:
        raise ValueError("OFFLINE_IDENTITY_UNKNOWN_GATES_REQUIRED")

    expected = dict(source=SOURCE, synthetic=True, review_required=True,
        template=TEMPLATE, layout=observation["layout"],
        profile_identity=observation["profile_identity"], frame=expected_frame,
        field="A3.own_cd", skill=SKILL, base_spell_id=1276452,
        current_spell_id=132411, status="替换", reason="CONFIRMED_BASE_REPLACED",
        original_metadata_confirmed=True)
    exact = (type(fixture) is dict and set(fixture) == set(expected) and
        all(type(fixture[k]) is type(v) and fixture[k] == v for k, v in expected.items()))
    evidence = EligibilityEvidence(expected_frame, SKILL, identity_matches=False) if exact else None
    gate = eligibility(evidence, expected_frame, SKILL)
    packet = deepcopy(observation)
    packet["facts"]["eligible." + SKILL] = dict(
        status="known" if gate is False else "unknown", value=gate,
        reason=SOURCE + (":NEGATIVE_ACTION_IDENTITY" if gate is False else ":IDENTITY_UNCONFIRMED"))
    return OfflineIdentityCandidate(json.dumps(packet, ensure_ascii=False, allow_nan=False), gate)
