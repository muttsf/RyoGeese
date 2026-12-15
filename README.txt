RyoGeese 0.1.0-beta.9

NVIDIA 和 AMD 显卡共用一个安装包。RyoGeese 优先使用 NVIDIA 显卡和 CUDA，只有 AMD 显卡时自动使用 DirectML。
AMD 显卡目前为理论兼容，待实卡验证。建议先在安装目录双击“显卡自检.cmd”，通过后再进游戏测试。详见 AMD_PREVIEW.md。

配套插件为 Dash 1.52-DHT-dev.28。退出游戏，将 RyoGeese-Dash-dev28.zip 里的 MindBlastBox01 文件夹放进正式服 _retail_/Interface/AddOns/。已安装 dev28 可继续使用，更早版本请更新到 dev28。

保持 Dash 面板完整可见。切换到要使用的专精，输入 /simc，将一名 90 级角色的完整导出粘贴到桌面端。复仇、痛苦、毁灭、增辉、湮灭和浩劫支持正式服 12.1.7。暗牧和恶魔术继续支持已适配的 12.1.5 和 12.1.7 导出。

复仇已通过湮灭者单目标木桩测试。可复制推荐天赋和尖刺宏。暂缓爆发会保留烈火烙印和常规变身，免费变身仍可提示。邪能毁灭由你掌握。
痛苦和毁灭现开放单目标推荐，仍待游戏内实测。两个专精分别保存导出和按键，切换前请先结束推荐。
增辉选“开始提醒”，亮框后读完手里的技能再接。湮灭选“定位并开始推荐”，看到“回飞”就留下一招给深呼吸，别再起一发裂解。

主动饰品放在上栏（13 号位）。战斗中有可攻击目标，饰品就绪时常规推荐窗口会提示“主动”。右键技能图标可复制 /use 13 宏，暂缓爆发会隐藏提示。
建议先试单人木桩，确认提示和专精对应。操作由玩家完成，组队效果仍需实测。

完整使用说明见 README.md，许可见 LICENSE 和 LICENSING.md。
构建步骤见 BUILDING_PORTABLE.txt，工具版本和测试记录见 BUILD_RECORD.txt。

English

One installer covers NVIDIA and AMD GPUs. RyoGeese prefers NVIDIA with CUDA and automatically selects DirectML on AMD-only systems. Radeon compatibility is theoretical pending tests on AMD hardware. Run 显卡自检.cmd in the installation folder before trying it in game. See AMD_PREVIEW.md.

The companion addon is Dash 1.52-DHT-dev.28. Keep dev28 if already installed. Otherwise, exit the game and extract MindBlastBox01 from RyoGeese-Dash-dev28.zip into _retail_/Interface/AddOns/.

Keep Dash fully visible and import the complete /simc export for your current level 90 character and specialization. Vengeance, Affliction, Destruction, Augmentation, Devastation and Havoc use retail 12.1.7. Shadow and Demonology accept supported 12.1.5 and 12.1.7 exports.

Annihilator Vengeance passed a single-target dummy test. You can copy the recommended talents and the Demon Spikes macro. Hold Burst saves Fiery Brand and regular Metamorphosis. Free Metamorphosis can still appear. You decide when to use Fel Devastation.
Affliction and Destruction still need in-game testing. Stop recommendations before switching between them. Each specialization saves its own export and keybinds.
For Augmentation, click “开始提醒” and finish your current cast before following a highlighted reminder. For Devastation, click “定位并开始推荐”. When “回飞” appears, use Deep Breath next and hold off on a new Disintegrate.

Equip your on-use trinket in the upper slot (13). In combat with an attackable target, “主动” appears in the standard window when the item is ready. Right-click the ability icon to copy the /use 13 macro. Hold Burst hides this reminder.
Try a solo target dummy first and use the recommended abilities manually. Group performance still needs testing.

See README.md for instructions, LICENSE and LICENSING.md for licensing, BUILDING_PORTABLE.txt for build steps and BUILD_RECORD.txt for test history.
