"""Presentation model: retain the last delivered decision until explicitly changed."""
import json,threading,uuid
from pipeline_types import Work,Outcome,View
from trinket_hint import MAX_AGE_MS, projected_trinket_ready

def _single_bolt_hint(skill, details, mode):
    """Warn before the recommended builder fills the bar in these two situations."""
    if (details.get('template') != 'warlock.demonology.diabolist.single'
            or details.get('inputEvidence') != 'WGC_CURRENT_SOURCE_TRIAL_ONLY'):
        return False
    if skill == 'infernal_bolt':
        required = {'C2.current': 2, 'C2.maximum': 5}
    elif skill == 'shadow_bolt' and mode == 'auto':
        required = {'A2.own_cd': 'OK', 'C2.current': 4, 'C2.maximum': 5}
    else:
        return False
    projection = details.get('readerSourceProjection')
    facts = projection.get('raw_facts') if isinstance(projection, dict) else None
    if not isinstance(facts, list):
        return False
    seen = set()
    for row in facts:
        name = row.get('name') if isinstance(row, dict) else None
        if isinstance(name, str) and name in required:
            if name in seen or row.get('status') != 'known' or row.get('value') != required[name]:
                return False
            seen.add(name)
    return seen == required.keys()

class BurstControl:
    def __init__(self):self.lock=threading.Lock();self.value=('auto',0)
    def set(self,mode,version):
        with self.lock:self.value=(mode,version)
    def snapshot(self):
        with self.lock:return self.value

class PresentationState:
    def __init__(self,skills,keymap=None,*,clock_ns=None):
        self.clock_ns=clock_ns
        self.trinket_job=None
        self.trinket13_ready=False
        self.skills=dict(skills);self.keymap=dict(keymap or {})
        self.owner=threading.get_ident();self.session=None;self.clock=None
        self.profile=None;self.profile_version=0;self.control_version=0
        self.mode='auto';self.applied_mode=None;self.fence=0;self.job=0
        self.controls=BurstControl()
        self.single_bolt_hint=False
        self.result=None;self.active_work=None;self.terminal=True;self.reason='NOT_STARTED'

    def _owner(self):
        if threading.get_ident()!=self.owner:raise RuntimeError('UI_THREAD_REQUIRED')

    def start(self,clock):
        self._owner();self.session=uuid.uuid4().hex;self.clock=clock
        self.terminal=False;self.result=None;self.reason='WAITING_DECISION'
        self.single_bolt_hint=False
        self.clear_trinket()
        return self.session

    def set_profile(self,identity,*,version=None):
        if version is not None and (type(version) is not int or version<1):
            raise ValueError('POSITIVE_PROFILE_VERSION_REQUIRED')
        self._owner();self.profile=identity
        self.profile_version=self.profile_version+1 if version is None else version
        self.invalidate('PROFILE_CHANGED')

    def request_mode(self,mode):
        self._owner()
        if mode not in ('auto','hold'):raise ValueError('INVALID_BURST_MODE')
        if self.terminal or mode==self.mode:return False
        self.mode=mode;self.control_version+=1
        self.single_bolt_hint=False
        self.clear_trinket()
        self.controls.set(mode,self.control_version)
        return True

    def clear_trinket(self):
        self._owner()
        self.trinket_job=None
        self.trinket13_ready=False

    def note_waiting(self,reason):
        self._owner();self.waiting_reason=str(reason)[:160]
        # Normal 10 ms polling often finds no queued packet between 500 ms samples.
        if reason!='WAITING_FACTS':
            self.clear_trinket()

    def offer(self,stamp,observation):
        self._owner()
        if self.terminal or self.profile is None:return None
        payload=json.dumps(observation,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
        if len(payload.encode('utf-8'))>65536:raise ValueError('OVERSIZED_OBSERVATION')
        self.job+=1
        work=Work(stamp,self.profile,self.profile_version,self.control_version,self.fence,self.job,self.mode,payload)
        self.active_work=work
        self.trinket_job=work.job
        self.trinket13_ready=False
        return work

    def accept(self,outcome):
        """Return whether display state was replaced, not whether FIFO consumed it.

        DisplayDriver.take() has already removed this item before calling us.
        False for retain therefore cannot requeue, drop or stall a later item.
        """
        self._owner()
        if self.terminal:return False
        if not isinstance(outcome,Outcome):raise TypeError('DECISION_MESSAGE_REQUIRED')
        if outcome.skill is not None and outcome.skill not in self.skills:raise ValueError('UNKNOWN_SKILL')
        # The new Demonology evaluator explicitly reports a completed unknown
        # decision. Consume it without replacing the last displayed suggestion.
        # Existing outcomes without this opt-in keep their original behavior.
        details=json.loads(outcome.details_json)
        self.single_bolt_hint=False
        self.trinket13_ready=False
        if details.get('recommendationDisposition')=='retain':
            if outcome.skill is not None:raise ValueError('RETAIN_RESULT_HAS_SKILL')
            if self.active_work==outcome.work:self.note_waiting(outcome.reason)
            else:self.waiting_reason=str(outcome.reason)[:160]
            return False
        # Delivery order belongs to the FIFO; this consumer has no age/job ranking.
        self.result=outcome;self.applied_mode=outcome.applied_mode;self.reason=outcome.reason
        if self.mode==outcome.applied_mode:
            self.single_bolt_hint=_single_bolt_hint(outcome.skill,details,self.mode)
            # The skill still follows FIFO. Only the additional indicator must
            # match the most recent job and the current burst setting.
            if (self.mode=='auto' and outcome.work==self.active_work
                    and self.trinket_job==outcome.work.job
                    and outcome.work.control_version==self.control_version
                    and outcome.work.stamp.session==self.session):
                self.trinket13_ready=projected_trinket_ready(outcome,details)
        return True

    def invalidate(self,reason):
        """Explicit relocation/configuration boundary, never normal frame arrival."""
        self._owner();self.fence+=1;self.result=None;self.active_work=None;self.reason=reason
        self.single_bolt_hint=False
        self.clear_trinket()

    def stop(self,reason='STOP'):
        self.invalidate(reason);self.terminal=True

    def view(self):
        self._owner();result=self.result;skill=result.skill if result is not None else None
        if self.trinket13_ready and self.clock_ns is not None:
            age=self.clock_ns()-result.work.stamp.received_ns
            if not 0<=age<MAX_AGE_MS*1_000_000:self.clear_trinket()
        return View(skill,self.skills[skill] if skill else None,
            (self.keymap.get(skill) or '鼠标点击') if skill else None,self.reason,self.mode,self.applied_mode,
            self.applied_mode!=self.mode,self.terminal,result.details_json if result else None,
            self.single_bolt_hint,trinket13_ready=self.trinket13_ready)
