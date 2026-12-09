"""Current recommendation only; priority rules and history remain in the adapter."""
import json
from dataclasses import replace

class SessionEvaluator:
    """Shared FIFO interface; Demonology has no legacy importer/adapter instance."""
    def __init__(self,profile,journal=None,clock_ns=None,controls=None,*,visible_offline=False,
                 reader_source_binding=None,reader_producer_session=None,observed_source_offline=False):
        if type(visible_offline) is not bool:
            raise ValueError('EXPLICIT_VISIBLE_OFFLINE_FLAG_REQUIRED')
        if type(observed_source_offline) is not bool:
            raise ValueError('EXPLICIT_OBSERVED_SOURCE_OFFLINE_FLAG_REQUIRED')
        bundle=json.loads(profile.bundle_json)
        if bundle.get('schema')=='strict_source_trial_profile/1':
            if visible_offline or observed_source_offline:
                raise ValueError('CURRENT_SOURCE_OFFLINE_FLAGS_REJECTED')
            from strict_evaluator import StrictEvaluator
            from reader_profile import check_binding
            from reader_source import ReaderSourceCurrentEvaluator
            self.profile=profile;self.journal=journal;self.controls=controls
            self.clock_ns=clock_ns;self.importer=None;self.adapter=None;self.demonology=None
            strict=StrictEvaluator(profile,clock_ns)
            self.bundle=strict.bundle
            expected=self.bundle['source_reader']['binding']
            if reader_source_binding is not None and check_binding(reader_source_binding)!=expected:
                raise ValueError('CURRENT_SOURCE_EXPECTED_BINDING_MISMATCH')
            self.strict=ReaderSourceCurrentEvaluator(strict,reader_binding=expected,
                                                    producer_session=reader_producer_session)
            return
        source_replay=reader_source_binding is not None or reader_producer_session is not None
        if observed_source_offline and not source_replay:
            raise ValueError('OBSERVED_SOURCE_OFFLINE_BINDING_AND_PRODUCER_REQUIRED')
        if source_replay and (visible_offline or reader_source_binding is None or reader_producer_session is None):
            raise ValueError('EXPLICIT_READER_SOURCE_REPLAY_CONFIGURATION_REQUIRED')
        if (('candidate' in bundle or 'candidate_identity' in bundle or bundle.get('purpose') in ('OFFLINE_ONLY','DESKTOP_SOURCE_TRIAL'))
                and bundle.get('schema')!='strict_offline_startup_profile/1'):
            raise ValueError('STRICT_BUNDLE_FAMILY_CONFLICT')
        if visible_offline and bundle.get('schema')!='strict_offline_startup_profile/1':
            raise ValueError('VISIBLE_OFFLINE_STRICT_PROFILE_REQUIRED')
        if source_replay and bundle.get('schema')!='strict_offline_startup_profile/1':
            raise ValueError('READER_SOURCE_OFFLINE_STRICT_PROFILE_REQUIRED')
        self.strict=None
        self.demonology=None
        if bundle.get('schema')=='strict_offline_startup_profile/1':
            from strict_evaluator import StrictEvaluator
            self.profile=profile;self.journal=journal;self.controls=controls
            self.bundle=bundle;self.clock_ns=clock_ns
            self.importer=None;self.adapter=None
            self.strict=StrictEvaluator(profile,clock_ns)
            if visible_offline:
                from visible_strict import VisibleOfflineEvaluator
                self.strict=VisibleOfflineEvaluator(self.strict)
            elif source_replay:
                from reader_source import ReaderSourceReplayEvaluator
                self.strict=ReaderSourceReplayEvaluator(self.strict,reader_binding=reader_source_binding,
                                                       producer_session=reader_producer_session,
                                                       observed_source_offline=observed_source_offline)
            return
        if bundle.get('schema')=='demonology_startup_profile/1':
            if clock_ns is None:
                from visual_backend import qpc_ns
                clock_ns=qpc_ns
            from demonology.evaluator import Evaluator
            self.profile=profile;self.journal=journal;self.controls=controls
            self.bundle=bundle;self.clock_ns=clock_ns
            self.importer=None;self.adapter=None
            self.demonology=Evaluator(profile,clock_ns)
            return
        from app_support import IMPORTER
        from visual_backend import qpc_ns
        self.profile=profile;self.journal=journal;self.importer=IMPORTER.Importer()
        self.clock_ns=clock_ns or qpc_ns
        self.controls=controls
        self.bundle=json.loads(profile.bundle_json);self.adapter=self.importer.make_adapter(self.bundle)
        self.origin=None;self.context=None
        self.last_received=None
    def bind_reader_producer(self,producer_session):
        bind=getattr(self.strict,'bind_producer',None)
        if bind is None:raise ValueError('CURRENT_SOURCE_PRODUCER_BINDING_REQUIRED')
        bind(producer_session)
    def prepare_work(self,work):
        if self.controls is None:return work
        mode,version=self.controls.snapshot()
        return replace(work,mode=mode,control_version=version)
    def __call__(self,work):
        if self.strict is not None:return self.strict(work)
        if self.demonology is not None:return self.demonology(work)
        from pipeline_types import Outcome
        begin=self.clock_ns()
        if work.profile_identity!=self.profile.identity:raise ValueError('PROFILE_IDENTITY_MISMATCH')
        context=(work.stamp.session,work.stamp.revision,work.stamp.generation)
        gap=self.last_received is not None and work.stamp.received_ns-self.last_received>=1_000_000_000
        if context!=self.context or gap:
            self.adapter=self.importer.make_adapter(self.bundle);self.context=context
        self.last_received=work.stamp.received_ns
        if self.origin is None:self.origin=work.stamp.received_ns
        for skill in ('voidform','power_infusion'):self.adapter.set_burst_mode(skill,work.mode)
        t=(work.stamp.received_ns-self.origin)/1_000_000;o=json.loads(work.observation_json)
        result=self.adapter.model.recommend(t,o)
        end=self.clock_ns()
        details=dict(recommendation=result,configuration=self.adapter._configuration(),actualCastConfirmed=False,
            sourceAgeVerified=False,inputEvidence='VISUAL_SCALARS_ADMITTED_BY_SESSION',
            sourceTimeMeaning='WGC_COMPOSITOR_QPC_100NS_NOT_GAME_RENDER_TIME',nativeCastability='UNKNOWN',
            timing=dict(evaluationBeginQpcNs=begin,evaluationEndQpcNs=end))
        return Outcome(work,result.get('skill'),result.get('reason','NO_SKILL'),work.mode,json.dumps(details,ensure_ascii=False,allow_nan=False))
    def after_publish(self,work,outcome):
        if self.journal is not None:self.journal.submit(work,outcome)
