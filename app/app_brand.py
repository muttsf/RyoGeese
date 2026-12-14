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
        '不会执行导出中的自定义循环。唤魔师木桩测试可在本机计算个人基准。\n\n'
        '内置循环\n'
        '维护者参考固定 SIMC 版本实现、验证，随软件更新。\n'
        '玩家更换天赋或装备后，需要重新导入角色资料。\n\n'
        '首领单目标测试版\n'
        '浩劫、增辉和湮灭使用 12.1.7 导出。暗牧和恶魔术支持已适配的 12.1.5 与 12.1.7 导出。\n'
        '请在主窗口选择专精，配套使用 Dash dev24。\n\n'
        '木桩测试范围\n'
        '浩劫为奥达奇收割者，暗牧为虚空编织者，恶魔术为恶魔使徒。\n'
        '当前实测以无套装角色为主。其他配置以导入核对结果为准。\n'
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
