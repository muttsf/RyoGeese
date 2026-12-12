"""Evaluate the bundled single-target Havoc list only against one observed Dash frame."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import math
import operator
import re

# Restricted grammar for the checked-in list. No user expressions are executed.
TOKEN = re.compile(r'(?:[a-z][a-z0-9_.]*|[0-9]+(?:\.[0-9]+)?|<=|>=|!=|[!&|<>=*()])')
PREC = {'|':1,'&':2,'=':3,'!=':3,'<':3,'<=':3,'>':3,'>=':3,'*':4}
OPS = {'=':operator.eq,'!=':operator.ne,'<':operator.lt,'<=':operator.le,
       '>':operator.gt,'>=':operator.ge,'*':operator.mul}
BURST = {'metamorphosis','the_hunt'}
NAMES = {
    'immolation_aura':'献祭光环','consuming_fire':'吞噬之焰','metamorphosis':'恶魔变形',
    'the_hunt':'恶魔追击','vengeful_retreat':'复仇回避','reavers_glaive':'收割者战刃',
    'annihilation':'毁灭','essence_break':'精华破碎','death_sweep':'死亡横扫',
    'abyssal_gaze':'深渊凝视','eye_beam':'眼棱','felblade':'邪能之刃',
    'blade_dance':'刃舞','chaos_strike':'混乱打击',
}
def compile_condition(text):
    tokens = TOKEN.findall(text)
    if ''.join(tokens) != text:
        raise ValueError('Invalid bundled Havoc expression: '+text)
    position = 0
    def expression(minimum=0):
        nonlocal position
        if position >= len(tokens):
            raise ValueError('Incomplete Havoc expression')
        token=tokens[position]
        position+=1
        if token=='!':
            left=('!',expression(5))
        elif token=='(':
            left=expression()
            if position==len(tokens) or tokens[position]!=')':
                raise ValueError('Unclosed Havoc expression')
            position+=1
        elif token[0].isdigit():
            left=float(token)
        elif token[0].isalpha():
            left=token
        else:
            raise ValueError('Expected Havoc operand')
        while position<len(tokens) and PREC.get(tokens[position],-1)>=minimum:
            op=tokens[position]
            position+=1
            left=(op,left,expression(PREC[op]+1))
        return left
    result=expression()
    if position!=len(tokens):
        raise ValueError('Extra Havoc expression tokens')
    return result

def read_condition(node,lookup):
    if isinstance(node,float):
        return node
    if isinstance(node,str):
        value=lookup(node)
        return value if type(value) in (bool,int,float) and math.isfinite(value) else None
    op=node[0]
    left=read_condition(node[1],lookup)
    if op=='!':
        return None if left is None else not left
    if op=='&' and left is not None and not left:
        return False
    if op=='|' and left:
        return True
    right=read_condition(node[2],lookup)
    if op=='&' and right is not None and not right:
        return False
    if op=='|' and right:
        return True
    if left is None or right is None:
        return None
    if op in ('&','|'):
        return bool(left and right) if op=='&' else bool(left or right)
    return OPS[op](left,right)

@dataclass(frozen=True)
class Rule:
    skill: str
    when: object
    off_gcd: bool

@lru_cache(maxsize=1)
def rules():
    result=[]
    for line in Path(__file__).with_name('single_target.apl').read_text('utf8').splitlines():
        if not line or line.startswith('#'):continue
        skill,*options=line.split(',')
        if skill not in NAMES:raise ValueError('Unmapped skill '+skill)
        condition=next((o[3:] for o in options if o.startswith('if=')),'1')
        result.append(Rule(skill,compile_condition(condition),'use_off_gcd=1' in options))
    return tuple(result)

@dataclass(frozen=True)
class Answer:
    skill: str = ''
    auxiliary: str = ''
    rule: int = 0
    detail: str = ''
    preview: str = ''
    wait_status: str = ''

def fragment_hint(facts, answer):
    """Advisory only. Dash reports Fury but cannot see fragments on the ground."""
    fury = facts.get('fury')
    if (type(fury) is not int or not 0 <= fury <= 40
            or facts.get('player.input_context') != 1
            or facts.get('target.attackable') is not True
            or facts.get('player.channeling') is not False
            or answer.skill == 'metamorphosis' or answer.auxiliary == 'vengeful_retreat'
            or answer.preview == 'eye_beam'):
        return ''
    if answer.wait_status == '平砍等怒气':
        return '优先吃碎片'
    return '有碎片就吃'


def decide(profile,facts,buttons,*,hold=False):
    if facts.get('target.attackable') is not True:
        return Answer(detail='请选择可攻击的目标')
    def lookup(name):
        if name.startswith('talent.'):
            return name[7:] in profile.talents
        if name.startswith('hero_tree.'):
            return name[10:]==profile.hero
        if name=='active_enemies':return 1
        if name.startswith('action.') and name.endswith('.demonsurge_available'):
            if (profile.hero != 'felscarred' or 'demonsurge' not in profile.talents
                    or facts.get('buff.metamorphosis.up') is False):
                return False
        if profile.hero!='aldrachi_reaver' and name in ('buff.reavers_glaive.up','buff.rending_strike.up','buff.glaive_flurry.up','debuff.reavers_mark.stack'):
            return 0
        if name.endswith('.down'):
            value=lookup(name[:-5]+'.up')
            return None if value is None else not value
        return facts.get(name)
    primary=''
    primary_rule=0
    uncertain=''
    auxiliary=''
    gcd_running=(facts.get('gcd.remains') or 0)>0
    for index,rule in enumerate(rules(),1):
        if (primary or uncertain) and not rule.off_gcd:continue
        if hold and (rule.skill in BURST or rule.off_gcd):continue
        skill=rule.skill
        # Retreat cannot be acted on during Eye Beam. Recheck it when channeling ends.
        if skill=='vengeful_retreat' and facts.get('player.channeling') is True:continue
        # The Glaive button and the separate override indicator must not disagree.
        # An unreadable indicator alone does not invalidate a confirmed override.
        if skill=='reavers_glaive' and (profile.hero!='aldrachi_reaver'
                or facts.get('buff.reavers_glaive.up') is False):
            continue
        if skill=='immolation_aura' and (buttons.get('consuming_fire') is True
                or (buttons.get('consuming_fire') is None and facts.get('consuming_fire.usable') is True)):
            skill='consuming_fire'
        # The Eye Beam row also covers its visible transformed button if the
        # simulator's private per-ability Demonsurge flags are unavailable.
        if skill=="eye_beam" and buttons.get("abyssal_gaze") is True:
            if (lookup('action.death_sweep.demonsurge_available')
                    or lookup('action.annihilation.demonsurge_available')):
                continue
            skill="abyssal_gaze"
        ready=buttons.get(skill)
        if ready is False:continue
        condition=read_condition(rule.when,lookup)
        if ready is None:
            if (not rule.off_gcd and facts.get(skill+'.usable') is True
                    and (condition or (condition is None and profile.hero=='aldrachi_reaver'))):
                uncertain=skill
            continue
        if not condition:continue
        if rule.off_gcd:
            if not auxiliary:auxiliary=skill
        else:
            primary,primary_rule=skill,index
        # SimC can run its off-GCD list while the foreground action waits for the GCD.
        if primary and (auxiliary or not gcd_running):break
    if uncertain:
        return Answer(auxiliary=auxiliary,wait_status=NAMES[uncertain]+'冷却未读清')
    if primary or auxiliary:
        return Answer(primary,auxiliary,primary_rule)
    # A preview never competes with a current action or fills an unidentified cell.
    if None in buttons.values() or facts.get('player.channeling') is not False:
        return Answer()
    # The 12.1.7 Havoc leap starts a 120s cooldown and Chaotic Transformation
    # resets Eye Beam and Blade Dance before the landing lockout ends.
    if (profile.hero=='aldrachi_reaver' and 'chaotic_transformation' in profile.talents
            and facts.get('buff.metamorphosis.up') is True
            and facts.get('cooldown.metamorphosis.remains') in (119,120)
            and facts.get('cooldown.eye_beam.up') is True and facts.get('eye_beam.usable') is False
            and facts.get('cooldown.blade_dance.up') is True and (facts.get('gcd.remains') or 0)>0
            and (facts.get('fury') or 0)>=30 and all(v is False for v in buttons.values())):
        return Answer(preview='eye_beam',detail='落地亮起后按')
    fury=facts.get('fury')
    no_main_button=all(ready is False for skill,ready in buttons.items() if skill!='vengeful_retreat')
    wait_status='平砍等怒气' if fury is not None and fury<40 and no_main_button else ''
    countdown=facts.get('felblade.countdown')
    if facts.get('felblade.usable') is True and countdown is not None and 0<=countdown<=2:
        return Answer(wait_status=wait_status or '保持近战',preview='felblade',detail='稍后打邪能之刃')
    return Answer(wait_status=wait_status)

