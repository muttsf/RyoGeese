"""Current recommendation session; configuration belongs to DesktopApp."""
import collections,json,tkinter as tk
from tkinter import ttk
from app_support import ROOT
from session_template import from_bundle
from recommendation_window import RecommendationWindow
from presentation_state import PresentationState
from pipeline_types import Stamp
from sequential_worker import SequentialWorker
from session_evaluator import SessionEvaluator
from recommendation_log import CurrentLog
from live_input import map_facts,frame_times
from shutdown import request_close
from location_feedback import location_ready

def clear_stage(root):
    root.overrideredirect(False)
    for child in root.winfo_children():
        if not isinstance(child,tk.Toplevel):child.destroy()

class Session:
    def __init__(self,flow,profile,keys):
        bundle=json.loads(profile.bundle_json)
        self.template=from_bundle(bundle)
        if not self.template.reader_enabled:
            raise ValueError('恶魔术实战读取尚未开放；请先完成专用识别与关键采集验证。')
        keys=self.template.validate_keys(keys)
        if bundle.get('schema')=='strict_source_trial_profile/1' and keys!=bundle['keys']:
            raise ValueError('SOURCE_TRIAL_PROFILE_KEYS_MISMATCH')
        self.flow=flow;self.root=flow.root;self.profile=profile;self.keys=keys
        self.window=None;self.closed=False;self.after=None;self.sequence=0;self.last_source=None;self.native_session=None;self.required_revision=0
        self.close_after=None;self.close_callback=None;self.close_complete=False;self.cleanup_errors=[]
        self.location_pending=True
        self.reader_ending=None
        from visual_backend import qpc_ns
        self.state=PresentationState(self.template.skills,keymap=keys,clock_ns=qpc_ns)
        self.state.start('QPC_NS_FIFO_NO_DISPLAY_TTL')
        self.source_trial=bundle.get('schema')=='strict_source_trial_profile/1'
        self.reader_binding=bundle['source_reader']['binding'] if self.source_trial else None
        if self.source_trial:self.state.set_profile(profile.identity,version=profile.revision)
        else:self.state.set_profile(profile.identity)
        if self.source_trial and bundle['mode']!='auto':self.state.request_mode(bundle['mode'])
        self.timings=collections.deque(maxlen=4096);self.timing_dropped=0;self.input_issues=collections.Counter()
        parent=getattr(flow,'session_root',ROOT/('demo_sessions' if flow.preview else 'short_sessions' if getattr(flow,'short_validation',False) else 'sessions'))
        run=parent/self.state.session
        debug_logs=getattr(flow,'debug_logs',True)
        if debug_logs:run.mkdir(parents=True)
        self.run=run
        configuration=({k:bundle[k] for k in ('talentProfile','gearProfile')}
                       if not self.source_trial else dict(template=bundle['template'],
                           candidateIdentity=bundle['candidate_identity'],
                           rotationRevision=bundle['rotation_revision'],
                           purpose=bundle['purpose'],sourceReaderTrial=bundle['source_reader'],
                           readinessScope=bundle['readiness_scope'],sourceContext=bundle['source_context'],
                           keys=bundle['keys'],mode=bundle['mode']))
        if self.source_trial:
            configuration['captureIntervalMs']=500
            sets=bundle['candidate']['sets']
            configuration['equippedTier']=dict(setId=sets['current_set_id'],
                                                pieces=sets['current_known_pieces'],mode=sets['mode'])
        if self.source_trial and 'rotation_policy' in bundle:
            configuration['rotationPolicy']=bundle['rotation_policy']
        self.current_log=CurrentLog(run/'recommendations.jsonl',compact=not debug_logs,
            logs=getattr(flow,'log_files',None),configuration=configuration,
            context=dict(profile=profile.identity,session=self.state.session),template_id=self.template.id,
            **(dict(session_template=self.template) if self.source_trial else {}))
        self.evaluator=SessionEvaluator(profile,self.current_log,controls=self.state.controls,
                                        clock_ns=qpc_ns if self.source_trial else None)
        self.worker=SequentialWorker(self.evaluator,after_publish=self.evaluator.after_publish,
                                     prepare_work=self.evaluator.prepare_work,clock_ns=qpc_ns)
        if flow.backend_factory is None:
            from visual_backend import VisualBackend
            factory=(lambda root:VisualBackend(root,reader_binding=self.reader_binding,
                         source_reader_trial=bundle['source_reader'])) if self.source_trial else VisualBackend
        else:factory=flow.backend_factory
        try:self.backend=factory(self.root)
        except Exception:
            self.worker.close(0);self.current_log.close();raise
        clear_stage(self.root);self.root.title('启动预热');self.root.geometry('650x230');self.root.minsize(580,210)
        self.warm_frame=ttk.Frame(self.root,padding=24);self.warm_frame.pack(fill='both',expand=True)
        ttk.Label(self.warm_frame,text='正在准备推荐',font=('Microsoft YaHei UI',18,'bold')).pack(anchor='w')
        self.message=tk.StringVar(value='核验运行文件，然后预热GPU并定位Dash；尚无推荐。')
        ttk.Label(self.warm_frame,textvariable=self.message,wraplength=590).pack(anchor='w',pady=18)
        text='停止本次短验' if getattr(flow,'short_validation',False) else '取消并返回按键'
        self.cancel_button=ttk.Button(self.warm_frame,text=text,command=lambda:self.close(lambda:flow.keys(profile)))
        self.cancel_button.pack(anchor='e')
        self.root.protocol('WM_DELETE_WINDOW',self.close)
        try:
            self.backend.start()
            begin=getattr(self.backend,'begin_recommendations',None)
            if begin:begin()
        except Exception as ex:
            self.reader_ending=('START_FAILED',str(ex),'','')
            self.message.set('启动失败：'+str(ex))
            # The desktop owner must finish attaching this session before its close callback.
            self.after=self.root.after_idle(self.close)
            return
        self.after=self.root.after(10,self.pulse)
    def show_window(self):
        clear_stage(self.root)
        self.window=RecommendationWindow(self.root,self.state,self.worker,preview=self.flow.preview,
            on_locate=self.relocate,on_config=lambda:self.close(self.flow.profile),
            on_keys=lambda:self.close(lambda:self.flow.keys(self.profile)),on_close=self.close,
            specialization_name=self.template.label,template_id=self.template.id)
        self.window.driver.after_render=self.after_display
        self.window.start()
    def pulse(self):
        self.after=None
        if self.closed:return
        try:
            # Do not consume the stream's next item until its receiving stage has room.
            packet,reason,terminal,error,banner=self.backend.view() if self.worker.has_capacity() else (None,'DECISION_QUEUE_BUSY',False,None,'')
            if terminal:
                self.state.clear_trinket()
                panel=getattr(self.backend,'panel',None)
                stopped=getattr(panel,'worker_stopped',None) or {}
                normal=(reason=='DURATION_COMPLETE' or stopped.get('reason')=='DURATION_COMPLETE') and not error
                counts=self.worker.stats()
                draining=normal and (counts['pending'] or counts['completed'] or counts['inFlight'])
                if normal and not draining:
                    self.current_log.close()
                    draining=self.current_log.thread.is_alive()
                if not draining:
                    self.reader_ending=(reason,error,banner,stopped.get('reason',''))
                    self.close()
                    return
                if self.window:
                    self.window.runtime_status.set('正在完成本轮剩余推荐')
                    self.window.locate_button.configure(state='disabled')
                else:self.message.set('启动未完成：'+(error or banner or reason))
            elif packet is None:
                self.state.note_waiting(reason or 'WAITING_VISUAL_INPUT')
                if self.window:self.window.runtime_status.set('处理中' if reason=='DECISION_QUEUE_BUSY' else '等待下一次更新')
                else:self.message.set(banner)
            else:
                if self.window is None:self.show_window()
                self.admit(packet)
            if self.window:
                view=self.state.view()
                if view!=self.window.last_rendered_view:self.window.render(view)
                if self.source_trial:
                    from visual_backend import qpc_ns
                    displayed=self.state.result
                    received=displayed.work.stamp.received_ns if displayed and displayed.skill else 0
                    self.window.show_delivery_age(received,qpc_ns())
        except Exception as ex:
            diagnostics=getattr(self.root._root(),'diagnostics',None)
            if diagnostics:diagnostics.exception('recommendation_session_error',type(ex),ex,ex.__traceback__)
            self.reader_ending=('SESSION_ERROR',None,'','')
            self.state.stop('SESSION_ERROR:'+type(ex).__name__)
            try:
                if self.root.winfo_exists():self.root.withdraw()
            except tk.TclError:pass  # the child can already have been destroyed
            getattr(self.flow,'cleanup_root',self.root).after_idle(self.close)
            return
        self.after=self.root.after(10,self.pulse)
    def admit(self,p):
        if type(p.get('revision')) is not int or p['revision']<self.required_revision:
            self.state.clear_trinket()
            return
        source=(p.get('session'),p.get('revision'),p.get('generation'),p.get('sourceOrdinal'))
        source_trial=getattr(self,'source_trial',False)
        if not source_trial:
            if self.native_session is None:self.native_session=p.get('session')
            if type(self.native_session) is not str or p.get('session')!=self.native_session:raise ValueError('VISUAL_SESSION_CHANGED')
        if source==self.last_source:
            self.state.clear_trinket()
            return
        self.last_source=source
        if not source_trial and self.location_pending and location_ready(p,self.required_revision):
            self.location_pending=False
            self.window.set_location_complete(True)
            diagnostics=getattr(self.root._root(),'diagnostics',None)
            if diagnostics:diagnostics.event('recommendation_location_completed',revision=p['revision'],generation=p.get('generation'),ordinal=p.get('sourceOrdinal'))
        try:
            from visual_backend import qpc,FREQUENCY
            tick=qpc();admitted=tick*1_000_000_000//FREQUENCY
            received,native,recognized=frame_times(p,admitted,tick,FREQUENCY)
            binding=p.get('readerProfile')
            if source_trial:
                from reader_profile import check_packet_binding
                check_packet_binding(p,self.reader_binding)
                producer=p.get('session')
                if type(producer) is not str or not 1<=len(producer)<=128:
                    raise ValueError('READER_SOURCE_PRODUCER_SESSION_REQUIRED')
                if self.native_session is None:
                    self.evaluator.bind_reader_producer(producer)
                    self.native_session=producer
                elif producer!=self.native_session:
                    raise ValueError('VISUAL_SESSION_CHANGED')
                from reader_source import CURRENT_SCHEMA,CURRENT_SOURCE
                o=dict(schema=CURRENT_SCHEMA,source=CURRENT_SOURCE,
                    profile_identity=json.loads(self.profile.bundle_json)['candidate_identity'],
                    frame=dict(session=self.state.session,revision=p['revision'],
                               generation=p['generation'],ordinal=p['sourceOrdinal']),packet=p)
            elif type(binding) is dict and binding.get('profileId') in ('SHADOW-L18-SOURCES','DEMO-L6-SOURCES'):
                # The reviewed source replay is explicitly OFFLINE. Until a
                # separate desktop contract is admitted, never send these
                # packets into the old Shadow25 or Demo visible mapper.
                from reader_profile import check_binding
                check_binding(binding)
                raise ValueError('SOURCE_READER_ROUTE_NOT_ENABLED')
            else:o=map_facts(p,self.template.id)
        except ValueError as ex:
            self.input_issues[str(ex)[:100]]+=1
            self.state.note_waiting(str(ex))
            self.window.runtime_status.set('等待有效识别；保留上次推荐');return
        if source_trial and self.location_pending and location_ready(p,self.required_revision):
            self.location_pending=False
            self.window.set_location_complete(True)
        self.sequence+=1
        started=p.get('wakeTicks',0)
        started_ns=started*1_000_000_000//FREQUENCY if type(started) is int and started>0 else 0
        stamp=Stamp(self.state.session,self.state.clock,p['revision'],p['generation'],self.sequence,p['sourceOrdinal'],received,native,recognized,admitted,started_ns)
        work=self.state.offer(stamp,o)
        if work and not self.worker.submit(work):raise RuntimeError('UNEXPECTED_DECISION_BACKPRESSURE')
        if work:self.window.runtime_status.set('读取中 · 每500毫秒一轮')
    def after_display(self,outcome,rendered_ns):
        work=outcome.work;stamp=work.stamp;detail=json.loads(outcome.details_json)
        timing=detail['timing']
        row=dict(job=work.job,sequence=stamp.sequence,revision=stamp.revision,generation=stamp.generation,ordinal=stamp.ordinal,
                 roundStartedQpcNs=stamp.round_started_ns,receivedQpcNs=stamp.received_ns,nativeQpcNs=stamp.native_ns,
                 recognizedQpcNs=stamp.recognized_ns,admittedQpcNs=stamp.admitted_ns,
                 evaluationBeginQpcNs=timing['evaluationBeginQpcNs'],evaluationEndQpcNs=timing['evaluationEndQpcNs'],
                 renderedQpcNs=rendered_ns,skill=outcome.skill,**outcome.worker_timestamps())
        if len(self.timings)==self.timings.maxlen:self.timing_dropped+=1
        self.timings.append(row)
        self.current_log.record_display(outcome,rendered_ns)
        if self.current_log.error and getattr(self,'_reported_log_error',None)!=self.current_log.error:
            self._reported_log_error=self.current_log.error
            diagnostics=getattr(self.root._root(),'diagnostics',None)
            if diagnostics:diagnostics.event('recommendation_log_error',error=self.current_log.error,dropped=self.current_log.dropped)
        if rendered_ns-stamp.received_ns>=2_000_000_000:
            diagnostics=getattr(self.root._root(),'diagnostics',None)
            if diagnostics:diagnostics.event('pipeline_delay_observed',milliseconds=(rendered_ns-stamp.received_ns)/1e6,
                                             sequence=stamp.sequence,action='RECORDED_ONLY_NO_DROP')
    def relocate(self):
        self.state.invalidate('RELOCATING')
        self.worker.reset(self.state.fence)
        self.location_pending=True
        if self.window:
            self.window.set_location_complete(False)
            self.window.runtime_status.set('重新定位中；等待新画面')
        revision=self.backend.relocate()
        self.required_revision=revision if type(revision) is int else self.required_revision+1
    def close(self,on_done=None):
        if self.close_complete:return
        scheduler=getattr(self.flow,'cleanup_root',self.root)
        if not self.closed:
            self.closed=True;self.close_callback=on_done
            self.state.stop('SESSION_CLOSED')
            try:
                if self.after is not None:self.root.after_cancel(self.after);self.after=None
                if self.window:self.window.driver.stop('SESSION_CLOSED')
            except Exception as exc:
                self.cleanup_errors.append('关闭推荐窗：'+type(exc).__name__)
                try:self.root.withdraw()
                except tk.TclError:pass
            finally:
                self.worker.close(0)
                self.current_log.close()
        self.cleanup_errors.extend(request_close(self.backend))
        self.cleanup_errors=self.cleanup_errors[-8:]
        if self.cleanup_errors:
            notify=getattr(self.flow,'on_shutdown_error',None)
            if notify:notify('；'.join(self.cleanup_errors))
        if self.close_after is None:self._wait_closed(scheduler)

    def _wait_closed(self,scheduler):
        self.close_after=None
        try:ready=self.backend.closed()
        except Exception as exc:
            self.cleanup_errors.append('读取退出状态：'+type(exc).__name__)
            notify=getattr(self.flow,'on_shutdown_error',None)
            if notify:notify('；'.join(self.cleanup_errors[-8:]))
            return  # No false exit claim; an explicit Stop can retry.
        ready=ready and not self.worker.stats()['alive'] and not self.current_log.thread.is_alive()
        if not ready:
            self.close_after=scheduler.after(50,lambda:self._wait_closed(scheduler));return
        self.close_complete=True
        if self.close_callback:self.close_callback()
        elif self.root.winfo_exists():self.root.destroy()
