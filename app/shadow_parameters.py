"""Bounded, source-derived Shadow parameters; no runtime or stat inference.

``effective_nodes`` must be the complete source-rebuilt effective node list
from the same imported profile. This projection validates each supplied node,
rank and allocation against the sealed source catalogue; it cannot establish
that a caller has not omitted a node or that the complete talent path is legal.
The current scope is spec 258 / Voidweaver 18, including verified MID2 gear.
"""
import hashlib
import json
from pathlib import Path


SOURCE_COMMIT = 'd91a57073f82f023076e6e3737389bb86193a0f9'
CATALOG_SHA256 = '9f224f8cfbc8137381e447db7e3380244bc57d9addfc17542ee82ca9be97fbc8'
STATUS = 'SOURCE_VERIFIED_CANDIDATE'
_NODE_FIELDS = {'node', 'entry', 'rank', 'spell', 'tree', 'hero', 'allocations'}
_ALLOCATION_FIELDS = {'entry', 'spell', 'rank'}


def _catalog():
    raw = Path(__file__).with_name('shadow_parameter_sources.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != CATALOG_SHA256:
        raise ValueError('SHADOW_PARAMETER_SOURCE_HASH_MISMATCH')
    data = json.loads(raw)
    if (data['schema'] != 'shadow-parameter-source-catalog/1'
            or data['source_commit'] != SOURCE_COMMIT
            or data['spec_id'] != 258 or data['hero_subtree'] != 18):
        raise ValueError('SHADOW_PARAMETER_SOURCE_SCOPE_MISMATCH')
    return data


def derive_shadow_parameters(*, effective_nodes, set_mode, fixed_source, set_effects=()):
    """Derive integer milliseconds and paid cost, or raise a specific error.

    No set, haste, equipment or current free-proc value is guessed. In
    particular, absent Distorted Reality does not imply selected Mind's Eye.
    The dynamic Mind Devourer free buff remains a separate current input.
    """
    if type(fixed_source) is not str or fixed_source != SOURCE_COMMIT:
        raise ValueError('UNVERIFIED_SHADOW_PARAMETER_SOURCE')
    # The MID2 pre-pull Mind Blast does not alter paid cost or refresh limits.
    modes = {'none': (), 'two_piece': (1296579,), 'four_piece': (1296579, 1296580)}
    if type(set_mode) is not str or set_mode not in modes or set_effects != modes[set_mode]:
        raise ValueError('UNSUPPORTED_SHADOW_PARAMETER_SET_MODE')
    if type(effective_nodes) not in (list, tuple) or not effective_nodes:
        raise ValueError('COMPLETE_EFFECTIVE_SHADOW_NODES_REQUIRED')
    data = _catalog()
    by_node = {}
    for row in data['entries']:
        by_node.setdefault(row['node'], []).append(row)
    seen, spell_ranks = set(), {}
    for node in effective_nodes:
        if (type(node) is not dict or set(node) != _NODE_FIELDS
                or any(type(node[key]) is not int for key in _NODE_FIELDS - {'allocations'})):
            raise ValueError('INVALID_SHADOW_PARAMETER_NODE_RECORD')
        if node['node'] in seen:
            raise ValueError('DUPLICATE_SHADOW_PARAMETER_NODE')
        seen.add(node['node'])
        entries = by_node.get(node['node'], ())
        selected = [entry for entry in entries if entry['entry'] == node['entry']]
        if len(selected) != 1:
            raise ValueError('UNKNOWN_SHADOW_PARAMETER_NODE_OR_ENTRY')
        source = selected[0]
        if any(node[key] != source[key] for key in ('spell', 'tree', 'hero')):
            raise ValueError('SHADOW_PARAMETER_NODE_SOURCE_CONFLICT')
        if (type(node['allocations']) is not list or not node['allocations']
                or any(type(part) is not dict or set(part) != _ALLOCATION_FIELDS
                       or any(type(value) is not int for value in part.values())
                       for part in node['allocations'])):
            raise ValueError('INVALID_SHADOW_PARAMETER_ALLOCATIONS')
        expected = []
        if source['kind'] == 1:
            # Source order is selection order; tiered nodes store total rank
            # on the first entry, with individual spell ranks in allocations.
            if node['entry'] != entries[0]['entry']:
                raise ValueError('SHADOW_PARAMETER_TIER_ENTRY_CONFLICT')
            remaining = node['rank']
            if not 0 < remaining <= sum(entry['ranks'] for entry in entries):
                raise ValueError('INVALID_SHADOW_PARAMETER_RANK')
            for entry in entries:
                allocated = min(remaining, entry['ranks'])
                if allocated:
                    expected.append(dict(entry=entry['entry'], spell=entry['spell'], rank=allocated))
                remaining -= allocated
        else:
            if not 0 < node['rank'] <= source['ranks']:
                raise ValueError('INVALID_SHADOW_PARAMETER_RANK')
            expected = [dict(entry=source['entry'], spell=source['spell'], rank=node['rank'])]
        if node['allocations'] != expected:
            raise ValueError('SHADOW_PARAMETER_ALLOCATION_SOURCE_CONFLICT')
        for part in expected:
            if part['spell'] in spell_ranks:
                raise ValueError('CONFLICTING_SHADOW_PARAMETER_SPELL_RANK')
            spell_ranks[part['spell']] = part['rank']
    if (spell_ranks.get(228260) != 1 or spell_ranks.get(450405) != 1
            or sum(spell_ranks.get(spell, 0) for spell in (238558, 1279350)) != 1):
        raise ValueError('UNCONFIRMED_SHADOW_PARAMETER_PROFILE_SCOPE')
    values = dict(data['base'])
    modifiers = []
    for modifier in data['modifiers']:
        rank = spell_ranks.get(modifier['spell'], 0)
        values[modifier['target']] += modifier['per_rank'] * rank
        modifiers.append(dict(modifier, rank=rank))
    numerator, denominator = values['pandemic_numerator'], values['pandemic_denominator']
    return dict(schema='shadow-parameters/1', source_commit=SOURCE_COMMIT,
                status=STATUS, modifiers=modifiers, set_mode=set_mode,
                touch_duration_ms=values['touch_duration_ms'],
                pain_duration_ms=values['pain_duration_ms'],
                touch_refresh_limit_ms=values['touch_duration_ms'] * numerator // denominator,
                pain_refresh_limit_ms=values['pain_duration_ms'] * numerator // denominator,
                paid_madness_cost=values['paid_madness_cost'],
                catalog_sha256=CATALOG_SHA256,
                source_evidence_sha256=data['source_evidence_sha256'],
                current_free_proc_included=False,
                complete_node_list_required=True,
                full_talent_path_legality_verified=False, runtime_ready=False)
