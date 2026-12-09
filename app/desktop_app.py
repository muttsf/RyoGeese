"""Desktop ownership and setup flow; the reviewed recommendation lane is reused."""
import hashlib
import json
import os
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace

from app_support import ROOT
from memory_store import MemoryStore
from templates import select_template,by_id
from profile_session import AppliedProfile
from main_window import MainWindow
from startup import Session, clear_stage
from recommendation_window import RecommendationWindow
from shutdown import request_close
from location_feedback import location_ready,location_issue
from reader_profile import source_context_policy_from_metadata
from strict_static import profile_action


def prepared_backend(root,*,reader_binding=None,source_reader_trial=None):
    # Only a user click reaches here. Import does not load GPU or capture.
    from visual_backend import VisualBackend
    backend=(VisualBackend(root) if source_reader_trial is None and reader_binding is None else
             VisualBackend(root,reader_binding=reader_binding,source_reader_trial=source_reader_trial))
    backend.panel.interval.set(500)
    backend.panel.duration.set(0)
    return backend


def locating_status(backend,packet,reason=''):
    issue=location_issue(packet)
    if issue:return issue
    panel=getattr(backend,'panel',None)
    check=getattr(panel,'preflight',None)
    if check is not None:
        done,total,_=getattr(check,'progress',(0,0,''))
        return '正在核验运行文件' + (f' {done}/{total}' if total else '…')
    if getattr(panel,'proc',None) is not None and not getattr(getattr(panel,'metrics',None),'ticks',0):
        return '正在初始化识别引擎…'
    if reason=='GAME_WINDOW_MINIMIZED':return '游戏已最小化，请恢复游戏窗口。'
    if reason=='NO_NEW_FRAME':return '等待游戏画面更新，请保持游戏可见。'
    if reason=='LOCATE_FAILED:LOCATOR_CANDIDATE_OVERFLOW':
        return '定位标记过多，请关闭遮挡 Dash 的窗口后重新定位。'
    if str(reason).startswith('LOCATE_FAILED:NO_UNIQUE_MARKERS:'):
        return '发现多组定位标记，请只保留一个完整的 Dash 面板。'
    if reason=='LOCATE_FAILED:NO_UNIQUE_MARKERS':
        return '未找到完整定位标记，请保持 Dash 四角可见。'
    return '正在查找 Dash 窗口…'


def reader_end_message(reason,error,banner,worker_reason=''):
    detail=' '.join(str(value or '') for value in (reason,error,banner,worker_reason))
    if 'READER_COMMAND_FAILED' in detail:
        return '读取器通信失败，本轮已停止。请重新定位插件。'
    if reason in ('DECISION_ERROR','DISPLAY_ERROR','SESSION_ERROR'):
        label={'DECISION_ERROR':'推荐计算','DISPLAY_ERROR':'推荐窗口','SESSION_ERROR':'本轮读取'}[reason]
        return label+'异常，本轮已停止。请查看报错日志。'
    if 'WARMUP_TIMEOUT' in detail:
        return '载入等待已超过120秒，本轮读取已停止。请让游戏和Dash保持显示后重新定位。'
    if 'GAME_WINDOW_NOT_READY_TIMEOUT' in detail or 'GAME_WINDOW_MINIMIZED' in detail:
        return '暂时无法取得游戏画面。请把游戏恢复到屏幕上，再点击定位插件。'
    if 'GAME_WINDOW_CLOSED_DURING_STARTUP' in detail:
        return '载入期间游戏窗口已关闭，请重新打开游戏后定位。'
    if 'GAME_WINDOW_CLOSED' in detail:
        return '游戏窗口已关闭，本次读取已结束。'
    if 'WINDOW_NOT_UNIQUE_EXACT_MATCH:0' in detail:
        return '没有找到可读取的魔兽世界窗口，请让游戏画面显示后定位。'
    return '本次读取已结束：'+(error or worker_reason or reason or banner)


class PreparedBackend:
    """Transfer an already user-started reader to the recommendation session."""
    def __init__(self,backend):self.backend=backend
    def start(self):
        begin=getattr(self.backend,'begin_recommendations',None)
        if begin:begin()
    def view(self):return self.backend.view()
    def relocate(self):return self.backend.relocate()
    def close(self):return self.backend.close()
    def abort(self):return self.backend.abort()
    def closed(self):return self.backend.closed()
    @property
    def panel(self):return getattr(self.backend,'panel',None)


class DesktopSession(Session):
    def __init__(self,owner,profile,keys,backend):
        self.owner=owner
        self.monitor=None
        child=tk.Toplevel(owner.root)
        self.child=child
        flow=SimpleNamespace(root=child,preview=False,short_validation=True,cleanup_root=owner.root,
                             debug_logs=owner.debug_logs,log_files=owner.log_files,
                             on_shutdown_error=owner.shutdown_error,
                             session_root=owner.session_root,
                             backend_factory=lambda root:PreparedBackend(backend))
        try:
            super().__init__(flow,profile,keys)
            self.cancel_button.configure(command=self.close)
            self.cancel_button.pack_forget()
            if owner.debug_logs:
                from session_monitor import TrialMonitor
                self.monitor=TrialMonitor(self,entry_point='DESKTOP_SETUP')
        except Exception:
            if getattr(self,'after',None) is not None:
                self.root.after_cancel(self.after)
            if hasattr(self,'state'):self.state.stop('CONSTRUCTION_FAILED')
            if hasattr(self,'worker'):self.worker.close(0)
            if hasattr(self,'current_log'):self.current_log.close()
            child.destroy()
            raise
        child.bind('<Destroy>',self._destroyed,add='+')

    def _destroyed(self,event):
        if event.widget is self.child and not self.closed:
            # TkDriver may already have removed its Toplevel. The owner survives.
            self.owner.root.after_idle(self.close)

    def render_failed(self):
        # Return from the child timer before disposing its Tcl commands.
        reason,_,detail=self.state.reason.partition(':')
        kind='DECISION_ERROR' if reason=='DECISION_ERROR' else 'DISPLAY_ERROR'
        self.reader_ending=(kind,None,'','')
        category=detail.partition(':')[0]
        self.owner.record('recommendation_pipeline_error',session=self.state.session,
            stage=kind,errorType=category if category.isidentifier() and len(category)<=64 else 'Unknown')
        self.child.withdraw()
        self.owner.root.after_idle(self.close)

    def show_window(self):
        clear_stage(self.root)
        self.window=RecommendationWindow(self.root,self.state,self.worker,
            on_locate=self.relocate,on_config=self.close,on_keys=None,on_close=self.close,
            specialization_name=self.template.label,template_id=self.template.id)
        self.window.driver.after_render=self.after_display
        self.window.driver.on_error=self.render_failed
        self.window.start()

    def close(self,on_done=None):
        if self.closed:return super().close()
        if self.monitor:self.monitor.stop()
        def completed():
            report=None
            try:
                if self.monitor:report=self.monitor.save()
                if self.current_log.error:self.owner.record('recommendation_log_error',error=self.current_log.error,dropped=self.current_log.dropped)
            except Exception as exc:
                report='读取已停止，验证摘要保存失败：'+str(exc)
            finally:
                if self.child.winfo_exists():self.child.destroy()
                self.owner.session_ended(self,report)
                if on_done:on_done()
        super().close(completed)


class DesktopApp:
    def __init__(self,root,memory=None,backend_factory=None,session_root=None,log_files=None,sound_player=None,debug_logs=False,
                 *,source_trial=False,source_store_directory=None,rotation_policy_version=None):
        if type(source_trial) is not bool:raise ValueError('EXPLICIT_SOURCE_TRIAL_FLAG_REQUIRED')
        from rotation_policy import validate_policy_version
        self.rotation_policy_version=validate_policy_version(rotation_policy_version)
        if self.rotation_policy_version is not None and not source_trial:
            raise ValueError('COMMON_ROTATION_REQUIRES_SOURCE_TRIAL')
        self.source_trial=source_trial
        self.root=root
        self.diagnostics=getattr(root,'diagnostics',None)
        from log_files import default_logs
        self.log_files=log_files or (self.diagnostics.logs if self.diagnostics else default_logs())
        self.sound_player=sound_player;self.debug_logs=debug_logs
        root.ryogeese_debug_logs=debug_logs
        self.memory=memory or MemoryStore()
        self.template=self.memory.template;self.pending_template=None
        self.source_store_directory=(Path(source_store_directory) if source_store_directory is not None
                                     else self.memory.directory/'source_trial')
        if source_trial:
            from strict_profile_store import CandidateStore
            self.source_store=CandidateStore(self.source_store_directory,self.template.id)
            self.source_expected_identity=None;self.source_expected_bundle=None
        self.factory=backend_factory or prepared_backend
        self.session_root=Path(session_root) if session_root else self.memory.directory/'sessions'
        self.importer=None if source_trial else self.template.importer()
        self.previous=None
        self.preview=None
        self.backend=None
        self.session=None
        self.minimum_revision=0
        self.located=False
        self.closing=False
        self.stopping=False
        self.after=None
        self.stop_after=None
        self.stop_errors=()
        self.policy=json.loads((ROOT/'runtime_metadata.json').read_text('utf-8'))
        from reader_profile import source_trial_preset_from_metadata
        self.source_trial_preset=source_trial_preset_from_metadata(self.policy)
        if 'sourceTrialPreset' in self.policy and not self.source_trial:
            raise ValueError('SOURCE_TRIAL_PRESET_REQUIRES_SOURCE_TRIAL')
        self.ui=MainWindow(root,self)
        from app_brand import apply_icon
        if not apply_icon(root):self.record('icon_load_failed')
        self.load_previous()
        self.after=root.after(100,self.poll)

    def change_template(self,template_id):
        target=by_id(template_id)
        if target.id==self.template.id:return True
        if self.session is not None or self.closing or self.stopping:return False
        if self.ui.simc_dialog is not None or self.ui.keys_dialog is not None:return False
        if self.backend is not None:
            self.pending_template=target
            self.ui.status.set('正在停止读取，稍后切换模板。')
            self.stop()
            return True
        self._apply_template(target)
        return True

    def _apply_template(self,target):
        self.template=target;self.memory=self.memory.for_template(target.id)
        self.importer=None if self.source_trial else target.importer()
        self.previous=None;self.preview=None;self.located=False
        self.minimum_revision=0
        if getattr(self,'source_trial',False):
            from strict_profile_store import CandidateStore
            self.source_store=CandidateStore(self.source_store_directory,target.id)
            self.source_expected_identity=None;self.source_expected_bundle=None
        self.ui.set_template(target)
        self.ui.locator_status.set('未载入')
        self.load_previous()

    def save_key_draft(self,keys):
        """Demo setup can be saved while its live reader remains unavailable."""
        keys=self.template.validate_keys(keys)
        if getattr(self,'source_trial',False):
            self._save_source_setup(keys)
            self.ui.status.set('测试配置与按键已保存。')
            return
        if self.template.reader_enabled:return
        if not self.preview or not self.preview['ready']:raise ValueError('请先核对当前模板的SIMC。')
        text=self.ui.get_text()
        if select_template(text).id!=self.template.id:raise ValueError('SIMC与当前模板不匹配。')
        try:previous=self.memory.load()
        except (ValueError,KeyError,TypeError):previous=None
        bundle=self.importer.build_bundle(self.preview,text,previous)
        self.memory.save_setup(bundle,keys)
        if self.memory.load()!=bundle or self.memory.load_keys()!=keys:raise ValueError('保存后的记录核对失败，请保留原文件。')
        self.previous=bundle
        self.ui.status.set('恶魔术SIMC和按键已保存；实战读取尚未开放。')

    @profile_action
    def saved_simc_text(self):
        if self.source_trial:
            record = self.source_store.load()
            return record['source_text'] if record else None
        record = self.memory.load()
        return record['sourceText'] if record else None

    def load_previous(self):
        if getattr(self,'source_trial',False):
            return self._load_source_previous()
        self.profile_edited()
        self.previous=None
        try:
            self.previous=self.memory.load()
            keys=self.memory.load_keys()
            if self.previous:
                self.ui.set_text(self.previous['sourceText'])
            buttons,conflicts=self.template.collapse_keys(keys)
            for skill,value in buttons.items():self.ui.key_vars[skill].set(value)
            self.ui.status.set('已载入上次记录。' if self.previous else '尚未开始。')
            if conflicts:self.ui.status.set('上次两种形态的按键不同，请重新填写共用按键：'+'、'.join(conflicts)+'。原记录保留。')
        except Exception as exc:
            self.previous=None
            self.ui.status.set('上次记录未载入；原文件保留，请重新导入：'+str(exc))
        self.update_controls()

    def profile_edited(self):
        if not hasattr(self,'ui'):return
        self.preview=None
        self.ui.confirmed.set(False)
        note=('双职业接线测试版；修改后需要重新核对，尚未完成20分钟循环对照。' if getattr(self,'source_trial',False) else
              '修改后需要重新核对；套装会自动识别。' if self.template.reader_enabled else '修改后需要重新核对；恶魔术当前仅用于配置准备。')
        self.ui.show_result('粘贴当前角色的 /simc 导出，再点击“核对SIMC”。\n'+note)
        self.update_controls()

    def keys_edited(self):
        if not hasattr(self,'ui'):return
        self.ui.confirmed.set(False)
        self.update_controls()

    def _confirm_backup(self,backup):
        dialog=self.ui.simc_dialog
        if dialog is None:return False
        from tkinter import messagebox
        return messagebox.askyesno('旧配置无法核对',
            '新 SIMC 已通过核对。是否将旧文件移到以下备份位置，再使用新配置？'
            '\n旧按键不会自动恢复，请重新核对。取消将保留原文件。\n\n'+str(backup),
            parent=dialog.window,default='no')

    @profile_action
    def check_profile(self,draft=None):
        if draft is None:
            self.preview=None
            self.ui.confirmed.set(False)
        try:
            text=self.ui.get_text() if draft is None else draft
            template=select_template(text)
            if template.id!=self.template.id:raise ValueError('这份SIMC属于'+template.short_label+'，请先切换上方模板。')
            if getattr(self,'source_trial',False):
                from strict_static import inspect_profile,tier_summary
                from strict_runtime_profile import build_source_trial_bundle,core_profile_from_bundle
                candidate=inspect_profile(text)
                if candidate['sets']['mode'] is None or candidate['sets']['other_active_set_ids']:
                    raise ValueError(tier_summary(candidate)+'，请核对当前穿戴的装备和完整 /simc 导出。')
                bundle=build_source_trial_bundle(candidate,
                    rotation_policy_version=self.rotation_policy_version,
                    source_trial_preset=self.source_trial_preset,
                    source_context_policy=source_context_policy_from_metadata(self.policy))
                core_profile_from_bundle(bundle)
                current,previous=self.source_store.load_for_import(self._confirm_backup if draft is not None else None)
                if draft is not None:self.ui.set_text(text)
                self.source_expected_identity=current['identity'] if current else None
                self.source_expected_bundle=previous['identity'] if previous else None
                self.preview=dict(ready=True,candidate=candidate)
                note=('常规单体版：精细省略项已固定；尚未完成20分钟循环对照。'
                      if self.rotation_policy_version is not None else
                      '循环简化和20分钟实测尚未完成；此版本用于读取与接线验证。')
                if candidate['toc'] == 120107:
                    note = '已读取 12.1.7 导出，已匹配新版 SimC 单体优先级和装备目录。'
                if 'rotation_policy' in bundle and bundle['rotation_policy']['action_families']:
                    note+='\n心灵震爆与替换形态共用一个按键，推荐合并显示；具体法术身份未知。'
                self.ui.show_result(self.template.short_label+' · 双职业测试版\n'
                    +tier_summary(candidate)+'\n'
                    '当前只支持已实现的单体方案；恶魔术非来源技能限已核零碎片费用配置。\n'
                    +note)
                self.ui.status.set('SIMC已核对，可保存按键并定位插件。')
                self.update_controls()
                return True
            p=self.importer.parse(text)
            self.preview=p
            self.ui.show_result(template.description(p))
            if not template.reader_enabled:self.ui.status.set('SIMC已核对，可填写并保存按键；恶魔术实战读取尚未开放。')
            else:self.ui.status.set('SIMC已核对。' if p['ready'] else '套装资料尚未识别完整；请保留这份SIMC供修正，暂不开始推荐。')
        except Exception as exc:
            issue=str(exc)
            if issue == 'UNVERIFIED_CLIENT_TREE_HASH' or 'profile tree hash changed' in issue:
                issue = '当前角色的天赋树与内置资料不同。请保留这次的 /simc 导出，待核对新版天赋。'
            if issue.startswith('ROTATION_POLICY_TALENT_UNSUPPORTED:'):
                issue='这个常规单体版本暂不支持 Mind Devourer、Thought Harvester 两项天赋。原配置已保留。'
            if draft is not None:
                self.ui.import_error='尚未采用这份配置\n\n'+issue
                return False
            self.preview=None
            self.ui.show_result('尚未采用这份配置\n\n'+issue)
            self.ui.status.set('核对未通过，原保存记录保留。')
        self.update_controls()

    def update_controls(self):
        if not hasattr(self,'ui'):return
        try:self.ui.get_keys();valid_keys=True
        except ValueError:valid_keys=False
        checked=bool(self.preview and self.preview['ready'])
        busy=self.session is not None or self.stopping or self.closing
        enabled=self._reader_allowed()
        allowed=self.policy.get('readingEnabled') is True and enabled
        self.ui.apply_step_locks(checked,self.located,valid_keys,busy,setup_only=not enabled)
        ready=checked and valid_keys and self.ui.keys_visited and self.ui.confirmed.get() and self.located and allowed and not busy
        self.ui.start_button.configure(state='normal' if ready else 'disabled',
            text=('开始测试' if getattr(self,'source_trial',False) else '开始推荐') if enabled else '实战尚未开放')
        self.ui.locate_button.configure(state='disabled' if busy or not checked or not allowed else 'normal',
                                        text='重新定位' if self.backend is not None else '定位插件')

    def locate(self):
        if self.closing or self.stopping or self.session is not None:return
        if not self._reader_allowed():
            self.ui.status.set('恶魔术可核对SIMC和保存按键；专用识别及实战数据仍在完善。')
            return
        if self.policy.get('readingEnabled') is not True:
            self.ui.status.set('当前版本尚未开放读取，请查看使用说明。')
            return
        self.located=False
        self.update_controls()
        try:
            self.record('locate_requested',newReader=self.backend is None)
            if self.backend is None:
                self.minimum_revision=0
                if getattr(self,'source_trial',False):
                    bundle=self._save_source_setup(self.ui.get_keys())
                    trial=bundle['source_reader']
                    self.backend=self.factory(self.root,reader_binding=trial['binding'],source_reader_trial=trial)
                else:self.backend=self.factory(self.root)
                self.backend.start()
            else:
                revision=self.backend.relocate()
                self.minimum_revision=revision if type(revision) is int else self.minimum_revision+1
            self.ui.locator_status.set(locating_status(self.backend,None))
        except Exception as exc:
            self.ui.locator_status.set('载入失败')
            self.ui.status.set('定位未完成：'+str(exc))
            self.stop()
        self.update_controls()

    def poll(self):
        self.after=None
        if self.closing:return
        if self.session is not None:
            # The session owns the reader and its own 10 ms display pump.
            self.after=self.root.after(100,self.poll)
            return
        if self.backend is not None and self.session is None and not self.stopping:
            try:
                packet,reason,terminal,error,banner=self.backend.view()
                was_located=self.located
                self.located=not terminal and location_ready(packet,self.minimum_revision)
                if terminal:
                    self.ui.locator_status.set('已停止')
                    self.ui.status.set(reader_end_message(reason,error,banner,(getattr(getattr(self.backend,'panel',None),'worker_stopped',None) or {}).get('reason','')))
                    self.stop()
                elif self.located:
                    if not was_located:self.record('locate_completed',revision=packet['revision'],
                        generation=packet.get('generation'),ordinal=packet.get('sourceOrdinal'))
                    self.ui.locator_status.set('完成')
                else:self.ui.locator_status.set(locating_status(self.backend,packet,reason))
            except Exception as exc:
                self.ui.locator_status.set('载入失败')
                self.ui.status.set('读取暂不可用：'+str(exc))
                self.stop()
        self.update_controls()
        self.after=self.root.after(100,self.poll)

    @profile_action
    def start(self):
        if self.closing or self.stopping or self.session is not None:return False
        constructing=False
        try:
            if not self._reader_allowed():raise ValueError('恶魔术实战读取尚未开放，当前仅可保存SIMC和按键。')
            if self.policy.get('readingEnabled') is not True:raise ValueError('当前版本未开放读取。')
            if self.backend is None:raise ValueError('请先点击定位插件。')
            packet,reason,terminal,error,banner=self.backend.view()
            if terminal or not location_ready(packet,self.minimum_revision):
                self.located=False
                raise ValueError('当前定位已失效，请等待新画面或重新定位。')
            if not self.ui.confirmed.get():raise ValueError('请确认当前SIMC、插件模板和按键。')
            if not self.ui.keys_visited:raise ValueError('请先打开第三步技能按键设置。')
            if not self.preview or not self.preview['ready']:raise ValueError('请先核对SIMC。')
            text=self.ui.get_text()
            if select_template(text).id!=self.template.id:raise ValueError('SIMC与当前模板不匹配，请重新核对。')
            keys=self.ui.get_keys()
            if getattr(self,'source_trial',False):
                from reader_profile import check_packet_binding
                from strict_runtime_profile import apply_source_trial_profile
                bundle=self._save_source_setup(keys)
                check_packet_binding(packet,bundle['source_reader']['binding'])
                backend_binding=getattr(self.backend,'reader_binding',None)
                if backend_binding!=bundle['source_reader']['binding']:
                    raise ValueError('SOURCE_TRIAL_BACKEND_BINDING_MISMATCH')
                profile=apply_source_trial_profile(bundle,1)
                self.record('source_trial_setup_saved_verified',template=self.template.id,
                    recordPath=str(self.source_store.path),candidateIdentity=bundle['candidate_identity'])
            else:
                # Use the same surviving-record basis as MemoryStore's recovery.
                try:previous=self.memory.load()
                except (ValueError,KeyError,TypeError):previous=None
                bundle=self.importer.build_bundle(self.preview,text,previous)
                self.memory.save_setup(bundle,keys)
                if self.memory.load_keys()!=keys or self.memory.load()!=bundle:
                    raise ValueError('保存后的记录核对失败，尚未开始推荐；请保留日志。')
                self.record('setup_saved_verified',template=self.template.id,recordPath=str(self.memory.path),sourceSHA256=bundle['sourceSHA256'],buttonCount=len(self.template.button_spec()[0]))
                self.previous=bundle
                payload=json.dumps(bundle,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
                profile=AppliedProfile(hashlib.sha256(payload.encode()).hexdigest(),1,payload)
            constructing=True
            self.session=DesktopSession(self,profile,keys,self.backend)
            if getattr(self.session,'reader_ending',None) is not None:
                # Failed during reader handoff. Its scheduled close returns to setup.
                self.ui.status.set(reader_end_message(*self.session.reader_ending))
                self.update_controls()
                return False
            self.record('recommendation_session_started',session=self.session.state.session,run=str(self.session.run))
            if not self.debug_logs:
                from start_sound import play_start_sound
                play_start_sound(self.record,player=self.sound_player)
            self.root.withdraw()
            self.update_controls()
            return True
        except Exception as exc:
            if constructing:self.stop()
            self.ui.status.set('未能开始：'+str(exc))
            self.update_controls()
            return False

    def _reader_allowed(self):
        return getattr(self,'source_trial',False) or self.template.reader_enabled

    def picker_label(self,template):
        return template.short_label+'（测试版）' if getattr(self,'source_trial',False) else template.picker_label

    @profile_action
    def _load_source_previous(self):
        self.profile_edited();self.previous=None
        try:
            candidate,bundle=self.source_store.load_pair()
            self.source_expected_identity=candidate['identity'] if candidate else None
            self.source_expected_bundle=bundle['identity'] if bundle else None
            if candidate:self.ui.set_text(candidate['source_text'])
            keys=bundle['keys'] if bundle else {skill:'' for skill in self.template.skills}
            buttons,conflicts=self.template.collapse_keys(keys)
            for skill,value in buttons.items():self.ui.key_vars[skill].set(value)
            self.previous=bundle
            self.ui.status.set('已载入测试配置，请重新核对SIMC。' if candidate else '双职业接线测试版：请导入SIMC。')
            if conflicts:self.ui.status.set('两种形态的按键不同，请重新填写共用按键；原记录保留。')
        except Exception as exc:
            self.ui.status.set('测试记录未载入，原文件保留：'+str(exc))
        self.update_controls()

    @profile_action
    def _save_source_setup(self,keys):
        from strict_runtime_profile import build_source_trial_bundle
        if not self.preview or not self.preview.get('ready') or 'candidate' not in self.preview:
            raise ValueError('请先核对当前SIMC。')
        candidate=self.preview['candidate']
        if candidate['source_text']!=self.ui.get_text():raise ValueError('SIMC已修改，请重新核对。')
        previous=self.source_store.load_bundle()
        mode=previous['mode'] if previous else 'auto'
        bundle=build_source_trial_bundle(candidate,self.template.validate_keys(keys),mode,
            rotation_policy_version=self.rotation_policy_version,
            source_trial_preset=self.source_trial_preset,
            source_context_policy=source_context_policy_from_metadata(self.policy))
        # A fully revalidated, unchanged setup needs no write. Keep the final
        # disk check below and the store's identity checks on every change.
        if (previous==bundle and bundle['candidate_identity']==self.source_expected_identity
                and bundle['identity']==self.source_expected_bundle):
            saved=previous
        else:
            saved=self.source_store.save_bundle(bundle,self.source_expected_identity,self.source_expected_bundle)
        if self.source_store.load_bundle()!=saved:raise ValueError('测试配置保存核对失败，原文件保留。')
        self.source_expected_identity=saved['candidate_identity'];self.source_expected_bundle=saved['identity']
        self.previous=saved
        return saved

    def session_ended(self,session,report):
        self.record('recommendation_session_ended',session=session.state.session,run=str(session.run),
                    reportSaved=isinstance(report,dict))
        if self.session is session:self.session=None
        self.backend=None
        self.located=False
        self.minimum_revision=0
        if not self.closing:self.root.deiconify()
        self.ui.confirmed.set(False)
        self.ui.locator_status.set('已停止')
        ending='本次读取已停止。'
        if session.reader_ending is not None:
            reason,error,banner,worker_reason=session.reader_ending
            ending=('本次定时测试已完成。' if not error and 'DURATION_COMPLETE' in (reason,worker_reason)
                    else reader_end_message(reason,error,banner,worker_reason))
        self.ui.status.set(ending+'SIMC和按键已保留，可通过“打开日志”查看本轮记录。')
        if isinstance(report,str):self.ui.status.set(report)
        self.update_controls()
        if self.closing:self.root.destroy()

    def stop(self):
        self.record('stop_requested',hasSession=self.session is not None,hasReader=self.backend is not None)
        self.located=False
        self.ui.locator_status.set('已停止')
        if self.session is not None:
            self.session.close()
            return
        if self.backend is None:return
        self.stopping=True
        backend=self.backend
        self.stop_errors=request_close(backend)
        if self.stop_errors:self.shutdown_error('；'.join(self.stop_errors))
        self.update_controls()
        def finished():
            self.stop_after=None
            try:ready=backend.closed()
            except Exception as exc:
                self.stop_errors=('读取退出状态：'+type(exc).__name__,)
                self.shutdown_error(self.stop_errors[0]);return
            if not ready:self.stop_after=self.root.after(50,finished);return
            if self.backend is backend:self.backend=None
            self.stopping=False
            self.stop_errors=()
            self.minimum_revision=0
            self.update_controls()
            if self.closing:self.root.destroy()
            elif self.pending_template is not None:
                template=self.pending_template;self.pending_template=None;self._apply_template(template)
        if self.stop_after is None:finished()

    def shutdown_error(self,message):
        self.record('shutdown_error',message=message)
        self.closing=False
        self.root.deiconify()
        if self.after is None:self.after=self.root.after(100,self.poll)
        self.ui.status.set('读取停止异常，请再次关闭窗口重试：'+message)
        self.update_controls()

    def close(self):
        self.record('window_close_requested')
        if self.closing:
            self.stop();return
        self.closing=True
        if self.after is not None:self.root.after_cancel(self.after);self.after=None
        if self.session is not None or self.backend is not None:self.stop()
        else:self.root.destroy()

    def open_manual(self):
        from app_brand import about
        about(self.root)

    def record(self,kind,**data):
        if self.diagnostics:self.diagnostics.event(kind,**data)

    def open_logs(self):
        path=self.log_files.directory
        try:path.mkdir(parents=True,exist_ok=True);os.startfile(path)
        except OSError as exc:self.ui.status.set('日志位置：'+str(path)+'；未能打开：'+str(exc))
