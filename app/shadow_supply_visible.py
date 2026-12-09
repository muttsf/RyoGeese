"""Explicit offline projection for the new main Shadow D4/D5 native rows.

SPDX-License-Identifier: GPL-3.0-only
The old 25-cell projection is reused without changing its meaning. This is
not an OCR reader: presence/absence must be supplied as explicit fixture facts.
"""
from copy import deepcopy

import reader_profile
import strict_frame
from strict_static import SHADOW
import visible_strict as base

LAYOUT = reader_profile.SHADOW_SUPPLIES
SUPPLIES = (('D4', 'crushing_void.present'), ('D5', 'void_volley.present'))
EXTRA_FIELDS = frozenset(row + '.' + part for row, _ in SUPPLIES
                         for part in ('presence', 'seconds'))


def project(request, candidate, expected_frame, *, no_target_validation=False,
            source_kind='OFFLINE_FIXTURE', unconfirmed_target_validation=False):
    if (type(request) is not dict or request.get('template') != SHADOW or
            request.get('layout') != LAYOUT):
        raise ValueError('SHADOW_SUPPLY_VISIBLE_LAYOUT_REQUIRED')
    rows = base._rows(request.get('facts'), reader_profile.field_names(LAYOUT))
    # Reduce only the explicit extension; the reviewed base still checks the
    # complete request shape, static identity, frame, target negative and values.
    legacy = deepcopy(request)
    legacy['layout'] = base.SHADOW_LAYOUT
    legacy['facts'] = [row for row in legacy['facts'] if row['name'] not in EXTRA_FIELDS]
    report = base.project(legacy, candidate, expected_frame,
                          no_target_validation=no_target_validation, source_kind=source_kind,
                          unconfirmed_target_validation=unconfirmed_target_validation)
    output = report['observation']
    for row_name, target in SUPPLIES:
        value = base._aura_presence(rows[row_name + '.presence'], rows[row_name + '.seconds'])
        rule = 'EXPLICIT_OFFLINE_MAIN_BUFF_PRESENCE'
        output['facts'][target] = dict(status='unknown' if value is None else 'known',
                                      value=value, reason=rule)
        report['origins'][target] = dict(fields=[row_name + '.presence', row_name + '.seconds'], rule=rule)
    # Assertion only: this mapper returns a domain State, not a normalized raw
    # observation. The actual strict evaluator maps the exact raw dictionary again.
    strict_frame.map_strict_snapshot(output, candidate, expected_frame, source_kind=source_kind)
    report.update(source_layout=LAYOUT, raw_facts=deepcopy(request['facts']),
                  known_fields=sorted(k for k, v in output['facts'].items() if v['status'] == 'known'),
                  unknown_fields=sorted(k for k, v in output['facts'].items() if v['status'] == 'unknown'))
    return report
