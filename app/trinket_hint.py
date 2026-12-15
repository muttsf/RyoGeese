"""Slot 13 is display-only. Never add a fact, alter the rotation or bind an action."""
import json

MAX_AGE_MS = 1000


def frame_age_ms(packet):
    """Include time spent in the desktop queue when live QPC metadata is present."""
    age = packet.get("receivedAgeMs")
    if type(age) not in (int, float) or not 0 <= age < MAX_AGE_MS:
        return None
    if "receivedTicks" in packet or "qpcFrequency" in packet:
        tick, frequency = packet.get("receivedTicks"), packet.get("qpcFrequency")
        if type(tick) is not int or type(frequency) is not int or tick <= 0 or frequency <= 0:
            return None
        from visual_backend import qpc_ns
        elapsed = (qpc_ns() - tick * 1_000_000_000 // frequency) / 1_000_000
        if not 0 <= elapsed < MAX_AGE_MS:
            return None
        age = max(age, elapsed)
    return age


def trinket_ready(packet, skill, *, hold=False, facts=None, age_ms=None):
    """Only use a fresh, explicitly positive native flag on a real recommendation."""
    if (not skill or hold or packet.get("trinket13Ready") is not True
            or packet.get("kind") != "facts" or packet.get("faults") != []):
        return False
    if facts is not None:
        if (facts.get("player.input_context") != 1 or facts.get("target.attackable") is not True
                or facts.get("player.channeling") is not False
                or any(facts.get("player." + kind, False) is not False
                       for kind in ("casting", "empowering", "eons_flight", "deep_breath_flight"))):
            return False
    age = frame_age_ms(packet) if age_ms is None else age_ms
    return type(age) in (int, float) and 0 <= age < MAX_AGE_MS


def projected_trinket_ready(outcome, details):
    """Shadow and Demonology retain a copy of the validated native packet."""
    projection = details.get("readerSourceProjection")
    if (details.get("inputEvidence") != "WGC_CURRENT_SOURCE_TRIAL_ONLY"
            or details.get("recommendationDisposition") != "replace"
            or details.get("template") not in ("priest.shadow.voidweaver.single",
                                               "warlock.demonology.diabolist.single")
            or not isinstance(projection, dict)
            or projection.get("schema") != "reader-source-current-projection/1"
            or projection.get("target_context") not in ("numeric_observation", "unconfirmed")):
        return False
    packet = projection.get("raw_packet")
    stamp = outcome.work.stamp
    frame = dict(session=stamp.session, revision=stamp.revision,
                 generation=stamp.generation, ordinal=stamp.ordinal)
    if (not isinstance(packet, dict) or details.get("providerFrame") != frame
            or (packet.get("revision"), packet.get("generation"), packet.get("sourceOrdinal"))
            != (stamp.revision, stamp.generation, stamp.ordinal)
            or packet.get("nativeFrameTicks") != stamp.native_ns // 100):
        return False
    if not trinket_ready(packet, outcome.skill, hold=outcome.applied_mode != "auto",
                         age_ms=packet.get("receivedAgeMs")):
        return False
    # A retained UI outcome or another session's projection must not carry
    # this hint into a newly submitted frame.
    source = json.loads(outcome.work.observation_json)
    return (isinstance(source, dict) and source.get("frame") == frame
            and source.get("packet") == packet and source["packet"].get("trinket13Ready") is True)
