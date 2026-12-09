"""Geometry readiness for setup and recommendation UI; no combat rules."""
import math

def location_issue(packet):
    """Readable global geometry faults; partial field OCR errors stay separate."""
    if type(packet) is not dict:return None
    faults=packet.get('faults',())
    reasons=[value for value in faults if type(value) is str] if type(faults) in (list,tuple) else []
    facts=packet.get('facts',())
    if type(facts) in (list,tuple):
        reasons.extend(str(row.get('reason','')) for row in facts if type(row) is dict)
    if any('SCALE_OUT_OF_CAL_RANGE' in reason for reason in reasons):return '插件缩放超出当前读取范围，尚未完成定位。'
    if any('DASH_CLIPPED' in reason for reason in reasons):return '插件显示区域不完整，尚未完成定位。'
    if 'SOURCE_PANEL_IDENTITY_UNVERIFIED' in reasons and any(reason.startswith('TITLE:') for reason in reasons):
        return '尚未认出来源面板标题。请确认标题含 SOURCES、右下角有三行技能 ID。如未显示，请脱战输入 /dashsources on，再点“重新定位”。'
    if any(any(token in reason for token in ('SOURCE_PANEL_IDENTITY_UNVERIFIED','SOURCE_PANEL_IDENTITY_SCOPE_LOST','SOURCE_PANEL_SCOPE_REJECTED','SOURCE_PANEL_IDENTITY_NOT_CONSUMED')) for reason in reasons):
        return '尚未确认当前插件的标题与布局，请保持插件完整显示。'
    if any(any(token in reason for token in ('MARKER_MISMATCH','COLUMN_DIVIDER_MISMATCH','PROFILE_MISMATCH_D_HIDDEN')) for reason in reasons):
        return '尚未确认完整插件布局，请保持插件显示。'
    return None


def location_ready(packet, minimum_revision):
    """Geometry readiness only; this never certifies combat values or a template ID."""
    if type(packet) is not dict or packet.get('kind')!='facts':return False
    if location_issue(packet) is not None:return False
    revision=packet.get('revision')
    if type(revision) is not int or revision<minimum_revision:return False
    geometry=packet.get('geometry',{})
    if type(geometry) is not dict or geometry.get('Variant')!='D_VISIBLE':return False
    values=[geometry.get(k) for k in ('Scale','Left','Top')]
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in values):return False
    # Cached geometry alone cannot certify a frame whose layout markers failed.
    facts=packet.get('facts',())
    if type(facts) not in (list,tuple):return False
    for fact in facts:
        if type(fact) is not dict:return False
        reason=str(fact.get('reason',''))
        if 'MARKER_MISMATCH' in reason or 'COLUMN_DIVIDER_MISMATCH' in reason:return False
    scale,left,top=values
    return 1.3<=scale<=1.46 and left>=0 and top>=0

