"""Editable branding only; no recommendation policy."""
from pathlib import Path
from tkinter import messagebox

def about(root):
    from release_info import read_release
    release=read_release()
    messagebox.showinfo('RyoGeese 使用说明',
        f'RyoGeese {release.version}\n\n'
        'SIMC 导入\n'
        '核对当前角色、天赋和已穿装备，匹配内置方案。\n'
        '不会执行导出中的自定义循环，也不会在后台跑完整模拟。\n\n'
        '内置循环\n'
        '维护者参考固定 SIMC 版本实现、验证，随软件更新。\n'
        '玩家更换天赋或装备后，需要重新导入角色资料。\n\n'
        '本开发分支\n'
        '旧暗牧入口保留；恶魔术仅配置准备，尚未开放实战。\n'
        '新双职业循环尚未启用，约20分钟实际对照尚未完成。\n\n'
        '天赋与套装\n'
        '暗牧限虚空编织者已实现分支；恶魔术限内置恶魔使徒方案。\n'
        '新循环候选仅支持未激活套装效果的已核配置。\n'
        '识别套装部件，不代表已支持两件或四件效果。\n\n'
        '适用场景为 BOSS 单目标；推荐由玩家操作施放。\n'
        f'本软件由手电加鞭制作，免费开源：{release.download_url}',
        parent=root)


def apply_icon(root):
    try:
        from tkinter import PhotoImage
        assets=Path(__file__).resolve().parent/'assets'
        root._ryogeese_icon=PhotoImage(master=root,file=str(assets/'RyoGeese.png'))
        root.iconphoto(True,root._ryogeese_icon)
        root.iconbitmap(default=str(assets/'RyoGeese.ico'))
        root.iconbitmap(str(assets/'RyoGeese.ico'))
        return True
    except Exception:return False
