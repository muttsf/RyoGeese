"""Static setup templates. Import matches implemented rules, never executes APL."""
from dataclasses import dataclass
from app_support import IMPORTER,SKILLS
from session_template import by_id as session_by_id, SHADOW_ID, DEMONOLOGY_ID

@dataclass(frozen=True)
class Template:
    id: str=SHADOW_ID
    label: str='暗影牧师 · 虚空编织者 · BOSS单体'
    short_label: str='暗牧'
    skills: tuple=tuple(SKILLS)
    actor: str='priest'
    specialization: str='shadow'
    plugin_profile: str='shadow'
    layout: str='L16'
    active_resources: tuple=('C2',)
    reserved_resources: tuple=('C3',)

    @property
    def reader_enabled(self):return session_by_id(self.id).reader_enabled

    @property
    def picker_label(self):
        return self.short_label if self.reader_enabled else self.short_label+'（配置准备）'

    def importer(self):
        if self.id==DEMONOLOGY_ID:
            from demonology.profile import Importer
            return Importer()
        return IMPORTER.Importer()

    def validate_keys(self,values):return session_by_id(self.id).validate_keys(values)

    def button_spec(self):
        if self.id==DEMONOLOGY_ID:
            from demonology.bindings import BUTTONS,LABELS
            return BUTTONS,LABELS
        from keybindings import BUTTONS,BUTTON_LABELS
        return BUTTONS,BUTTON_LABELS

    def expand_keys(self,values):
        if self.id==DEMONOLOGY_ID:
            from demonology.bindings import expand
            return expand(values)
        from keybindings import expand_buttons
        return expand_buttons(values)

    def collapse_keys(self,values):
        if self.id==DEMONOLOGY_ID:
            from demonology.bindings import BUTTONS,validate
            keys=validate(values)
            return {k:keys[k] for k in BUTTONS},[]
        from keybindings import collapse_buttons
        return collapse_buttons(values)

    def description(self,preview):
        rows=[self.label,'角色：'+preview['character'],
              '游戏资料：'+(preview['versionProvided'] or '导出未提供build')]
        if self.id==SHADOW_ID:rows.append('套装：'+IMPORTER.tier_description(preview['tier']))
        else:rows.append('已匹配内置恶魔使徒单体方案；实战读取尚未开放。')
        rows.append('已读取 '+str(len(preview['equipment']))+' 个已穿装备槽位（不含背包）。')
        if preview['warnings']:rows+=['']+['• '+w for w in preview['warnings']]
        return '\n'.join(rows)

SHADOW=Template()
from demonology.model import SKILLS as DEMON_SKILLS
DEMONOLOGY=Template(id=DEMONOLOGY_ID,label='恶魔术 · 恶魔使徒 · 单体（准备中）',
    short_label='恶魔术',skills=tuple(DEMON_SKILLS),actor='warlock',specialization='demonology',
    plugin_profile='demonology',layout='DEMO-L5-BUFFS',reserved_resources=())
AVAILABLE=(SHADOW,DEMONOLOGY)

def by_id(template_id):
    for template in AVAILABLE:
        if template.id==template_id:return template
    raise ValueError('不受支持的配置模板。')

def select_template(text):
    actors=[];specs=[]
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith('#') or '=' not in line:continue
        key,value=(p.strip() for p in line.split('=',1))
        if key in IMPORTER.ACTORS:actors.append(key)
        if key=='spec':specs.append(value)
    if len(actors)==len(specs)==1:
        for template in AVAILABLE:
            if (actors[0],specs[0])==(template.actor,template.specialization):return template
    raise ValueError('请提供暗牧或恶魔术的单角色完整SIMC导出；其他专精尚未支持。')
