"""Client export headers supported by the desktop importers."""
import re

RELEASE_TOC = {'12.1.5': '120105', '12.1.7': '120107'}
HEADER_ERROR = '请粘贴一份完整的 SIMC 导出，版本需为 12.1.5（TOC 120105）或 12.1.7（TOC 120107），并包含数字构建号。'


def export_header(text):
    headers = [line.strip() for line in text.lstrip('\ufeff').splitlines()
               if re.match(r'#\s*WoW\b', line.strip())]
    if len(headers) != 1:
        raise ValueError(HEADER_ERROR)
    match = re.fullmatch(r'#\s*WoW\s+([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+),\s*TOC\s+([0-9]+)', headers[0])
    if not match or RELEASE_TOC.get(match[1].rsplit('.', 1)[0]) != match[2]:
        raise ValueError(HEADER_ERROR)
    return match[1], int(match[2])
