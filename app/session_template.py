"""Per-session names, keys and diagnostics; never a class rotation or OCR reader.

SPDX-License-Identifier: GPL-3.0-only
Default Demonology preparation and strict offline readers remain disabled.
Only an independently checked source-trial bundle enables its fixed candidate.
"""
from dataclasses import dataclass, field
import math
from types import MappingProxyType

SHADOW_ID = "priest.shadow.voidweaver.single"
DEMONOLOGY_ID = "warlock.demonology.diabolist.single"


@dataclass(frozen=True)
class SessionTemplate:
    id: str
    label: str
    skills: object
    resource_label: str
    reader_enabled: bool
    source_candidate_identity: object = field(default=None, kw_only=True)

    def __post_init__(self):
        object.__setattr__(self, "skills", MappingProxyType(dict(self.skills)))

    def validate_keys(self, values):
        if self.id == DEMONOLOGY_ID:
            from demonology.bindings import validate
        else:
            from keybindings import validate
        return validate(values)

    def resource_value(self, observation):
        if observation.get('schema') == 'reader-source-current/1':
            # Diagnostics only. This identity is supplied by from_bundle after
            # static trial recheck; the request cannot activate a reader.
            if (self.source_candidate_identity is None or not self.reader_enabled or
                    set(observation) != {'schema', 'source', 'profile_identity', 'frame', 'packet'} or
                    observation.get('source') != 'WGC_SOURCE_TRIAL' or
                    observation.get('profile_identity') != self.source_candidate_identity):
                return None
            from reader_profile import check_packet_binding, make_source_trial
            packet = observation.get('packet')
            try:
                binding = check_packet_binding(packet, make_source_trial(self.id)['binding'])
            except ValueError:
                return None
            if binding['templateId'] != self.id:
                return None
            facts = packet.get('facts')
            if type(facts) is not list or any(type(row) is not dict for row in facts):
                return None
            matches = [row for row in facts if row.get('name') == 'C2.current']
            if len(matches) != 1:
                return None
            row = matches[0]
            value = row.get('value')
            return value if row.get('status') == 'known' and type(value) is int and value >= 0 else None
        if self.source_candidate_identity is not None:
            return None
        if observation.get('schema') == 'strict_shadow_resource_snapshot/2':
            # Diagnostics only. Explicitly stop here on unknown; no C2 fallback.
            if (self.id != SHADOW_ID or observation.get('template') != self.id or
                    observation.get('layout') != 'SHADOW-STRICT-EXACT-RESOURCE-V2' or
                    observation.get('source') != 'OFFLINE_FIXTURE'):
                return None
            row = observation.get('facts', {}).get('resource.current', {})
            value = row.get('value')
            if (row.get('status') != 'known' or type(value) not in (int, float) or
                    value < 0 or (type(value) is int and value > 2 ** 53) or not math.isfinite(value)):
                return None
            return value
        if observation.get('schema') == 'strict_current_snapshot/1':
            if observation.get('template') != self.id:
                return None
            row = observation.get('facts', {}).get('resource.current', {})
            return row.get('value') if row.get('status') == 'known' and type(row.get('value')) is int else None
        if self.id == SHADOW_ID:
            return observation.get("C2_current")
        if observation.get("schema") != "demonology_visible_snapshot/1":
            return None
        packet = observation.get("packet", {})
        if packet.get("template") != self.id:
            return None
        matches = [x for x in packet.get("facts", []) if type(x) is dict and x.get("name") == "C2.current"]
        if len(matches) != 1:
            return None
        row = matches[0]
        return row.get("value") if row.get("status") == "known" and type(row.get("value")) is int else None


def by_id(template_id):
    if template_id == DEMONOLOGY_ID:
        from demonology.model import SKILLS
        return SessionTemplate(template_id, "恶魔术", SKILLS, "灵魂碎片", False)
    if template_id == SHADOW_ID:
        from app_support import SKILLS
        return SessionTemplate(template_id, "暗牧", SKILLS, "狂乱", True)
    raise ValueError("UNSUPPORTED_SESSION_TEMPLATE")


def from_bundle(bundle):
    if type(bundle) is not dict:
        raise ValueError("SESSION_BUNDLE_REQUIRED")
    strict_schemas = ('strict_offline_startup_profile/1', 'strict_source_trial_profile/1')
    if (('candidate' in bundle or 'candidate_identity' in bundle or bundle.get('purpose') in ('OFFLINE_ONLY', 'DESKTOP_SOURCE_TRIAL'))
            and bundle.get('schema') not in strict_schemas):
        raise ValueError('STRICT_BUNDLE_FAMILY_CONFLICT')
    if bundle.get('schema') in strict_schemas:
        from strict_runtime_profile import recheck_bundle, TRIAL_SCHEMA
        checked = recheck_bundle(bundle)
        template = by_id(checked['template'])
        trial = checked['schema'] == TRIAL_SCHEMA
        skills = dict(template.skills)
        policy = checked.get('rotation_policy')
        if policy is not None and 'mind_blast' in policy['action_families']:
            skills['mind_blast'] = '心灵震爆／替换形态'
        # The explicit trial enables only its fixed candidate; the existing
        # offline family never admits a native FactStream.
        return SessionTemplate(template.id, template.label, skills, template.resource_label, trial,
                               source_candidate_identity=checked['candidate_identity'] if trial else None)
    if bundle.get("schema") == "demonology_startup_profile/1":
        from demonology.profile import profile_from_bundle
        profile_from_bundle(bundle)
        return by_id(DEMONOLOGY_ID)
    if bundle.get("schema") == "shadow_priest_startup_profile/1":
        if bundle.get("template", SHADOW_ID) != SHADOW_ID:
            raise ValueError("SESSION_TEMPLATE_SCHEMA_CONFLICT")
        # The existing Shadow Importer/SessionEvaluator remains the authority
        # for full admission; this function only routes its existing schema.
        return by_id(SHADOW_ID)
    raise ValueError("UNSUPPORTED_SESSION_BUNDLE")
