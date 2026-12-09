"""Optional bindings: two replacement pairs share buttons, decisions stay distinct.

SPDX-License-Identifier: GPL-3.0-only
"""
from .model import SKILLS

ALIASES = {"infernal_bolt": "shadow_bolt", "ruination": "hand_of_guldan"}
BUTTONS = tuple(k for k in SKILLS if k not in ALIASES)
LABELS = dict(SKILLS, shadow_bolt="暗影箭／狱火箭", hand_of_guldan="古尔丹之手／陨灭")


def validate(values):
    if type(values) is not dict or set(values) != set(SKILLS):
        raise ValueError("恶魔术按键模板不完整或混入其他专精技能。")
    result = {}
    for key, value in values.items():
        if type(value) is not str or len(value.strip()) > 24 or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("按键最多24个字符，不能含控制字符。")
        result[key] = value.strip()
    for alias, base in ALIASES.items():
        if result[alias].casefold() != result[base].casefold():
            raise ValueError("同一个替换按键不能填写两种不同按键。")
    return result


def expand(values):
    if type(values) is not dict or set(values) != set(BUTTONS):
        raise ValueError("恶魔术按钮模板不完整。")
    return validate({skill: values[ALIASES.get(skill, skill)] for skill in SKILLS})
