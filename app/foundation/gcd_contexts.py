"""Source-rebuilt static inputs for four fixed APL gcd.max contexts only.

SPDX-License-Identifier: GPL-3.0-only
No current GCD, haste conversion, action eligibility or live registration.
Player base_gcd is distinct from a spell's trigger_gcd and cast duration.
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

from strict_static import SHADOW, DEMONOLOGY, SIMC, recheck_record
from shadow_parameters import STATUS as SHADOW_PARAMETER_STATUS
from demonology.parameters import STATUS as DEMONOLOGY_PARAMETER_STATUS

CATALOG_SHA256 = '4f9a6b86cd63d9bfdc1b2721bb3747581e947b970e8ca1831c7ee8fc9ccea61f'


@dataclass(frozen=True)
class GcdContext:
    profile_identity: str
    template: str
    action: str
    spell_id: int
    base_ms: int
    action_min_ms: int
    source_commit: str
    source_catalog_sha256: str
    purpose: str = 'STATIC_ONLY'


def _catalog():
    raw = Path(__file__).with_name('gcd_context_sources.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != CATALOG_SHA256:
        raise ValueError('GCD_CONTEXT_SOURCE_HASH_MISMATCH')
    data = json.loads(raw)
    if (data['schema'] != 'fixed-gcd-max-context-source/1' or data['source_commit'] != SIMC
            or data['build'] != '12.1.5.70448' or data['level'] != 90):
        raise ValueError('GCD_CONTEXT_SOURCE_SCOPE_MISMATCH')
    return data


def context_for_record(record, action):
    """Return bound base/minimum integers; reject unsupported or forged inputs.

    Rebuild through the existing admission path, rather than trusting a caller's
    template, set, parameter status or self-rehashed identity. None-set admission
    remains the current parameter implementation's scope, not a new talent gate.
    """
    checked = recheck_record(record)
    expected = {SHADOW: ('shadow-parameters/1', SHADOW_PARAMETER_STATUS),
                DEMONOLOGY: ('demonology-static-parameters/1', DEMONOLOGY_PARAMETER_STATUS)}
    template = checked['template']
    if template not in expected:
        raise ValueError('UNSUPPORTED_GCD_CONTEXT_TEMPLATE')
    parameters = checked['mechanism_parameters']
    schema, status = expected[template]
    if (checked['sets']['mode'] != 'none' or not checked['sets']['complete_equipment']
            or checked['sets']['other_active_set_ids'] or parameters.get('schema') != schema
            or parameters.get('status') != status or parameters.get('source_commit') != SIMC):
        raise ValueError('GCD_CONTEXT_SUPPORTED_NONE_PARAMETERS_REQUIRED')
    data = _catalog()
    if type(action) is not str or action not in data['contexts'][template]:
        raise ValueError('UNSUPPORTED_GCD_MAX_ACTION_CONTEXT')
    source = data['contexts'][template][action]
    defaults = data['player_defaults']
    # spell_base_t copies the player's minimum; action_t::init then clamps it
    # by the spell's trigger. This is metadata, never the current action GCD.
    minimum = min(defaults['min_gcd_ms'], source['trigger_gcd_ms'])
    return GcdContext(checked['identity'], template, action, source['spell_id'],
                      defaults['base_gcd_ms'], minimum, SIMC, CATALOG_SHA256)
