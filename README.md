<img src="app/assets/RyoGeese.png" alt="RyoGeese Logo" width="96">

# RyoGeese

[English](#english)

由手电加鞭制作的免费开源早期测试版。通过视觉识别读取独立的 Dash 插件显示的信息，在本机给出技能推荐。做这个工具的初衷很简单，我觉得魔兽世界自带的技能推荐还不够好用，希望大家都能轻松上手。个人认为尤其适合打团本，想把爆发留给某个阶段或目标时，点一下“暂缓爆发”就行。

**NVIDIA 和 AMD 显卡共用一个安装包。** RyoGeese 优先使用 NVIDIA 显卡和 CUDA，只有 AMD 显卡时自动使用 DirectML。**AMD 显卡目前为理论兼容，待实机验证。** 详见[显卡自检与测试说明](AMD_PREVIEW.md)。

复仇恶魔猎手（湮灭者）已通过单目标木桩测试。**痛苦和毁灭开放试用，仍待游戏内实测。** 八个专精的常规推荐窗口都支持上栏主动饰品提示。

增辉用三个格子提醒黑檀之力、火焰吐息和地壳激变的时机。湮灭、浩劫恶魔猎手、暗牧（虚空编织者）和恶魔术（恶魔使徒）继续提供单目标技能和按键推荐。

**[下载软件](https://github.com/muttsf/RyoGeese/releases) · [公开版配套插件](https://github.com/muttsf/RyoGeese/releases/download/v0.1.0-beta.9/RyoGeese-Dash-dev28.zip) · [反馈问题](https://github.com/muttsf/RyoGeese/issues)**

当前公开测试版 **0.1.0-beta.9**，配套 **Dash 1.52-DHT-dev.28**。复仇、痛苦、毁灭、增辉、湮灭和浩劫支持正式服 **12.1.7** 的完整角色导出。暗牧和恶魔术继续支持 **12.1.5、12.1.7** 的已适配导出。

喜欢这个项目的话，欢迎点个 **Star**，也欢迎通过 Issues 和 PR 一起改进。

## 循环来源与测试重点

单体循环参考 SimulationCraft 的优先级，再按 Dash 当次画面能提供的技能、资源和增益状态做决策。12.1.7 的训练假人对照使用玩家自己的天赋和装备。[SimC 对照版本](https://github.com/simulationcraft/simc/tree/b89849b9d6e8607f2e46528d11315661ddec1890)

导入自己的 SIMC 后，软件会核对专精、天赋、装备和套装，并按当前角色配置内置规则。循环由维护者验证后随软件发布，玩家可以使用自己的角色、装备和按键。

浩劫会结合怒气、变身状态和收割者战刃等技能的可用情况给出建议。暗牧根据狂乱、持续伤害与冷却选择下一招。恶魔术会看灵魂碎片、魔典替换状态、暴君冷却和小鬼数量。

浩劫、暗牧和恶魔术都在正式服 **12.1.7.71319** 用无套装角色做过木桩测试。浩劫实测使用**奥达奇收割者，套装 0 件**。其他天赋和套装组合的实测覆盖仍有限，具体支持情况以导入结果为准。

欢迎重点反馈以下几方面的使用感受。

- 自己的实际 SIMC 能否正确核对，载入的配置是否符合预期。
- 技能顺序、持续伤害维持，以及怒气、狂乱和灵魂碎片的使用是否合理。
- 团本中暂缓爆发、为指定阶段或目标留爆发时，推荐是否符合预期。

反馈时请附天赋配置、发生时间和对应推荐日志，并删去不愿公开的个人信息。

## 下载与安装

第一次使用，需要分别安装**桌面软件**和**游戏插件**。

1. 打开[软件下载页](https://github.com/muttsf/RyoGeese/releases)，在附件 **Assets** 中下载名称以 **`x64-Setup.exe`** 结尾的安装包，运行并完成安装。普通用户不需要下载源码 ZIP。
2. 下载配套的 **`RyoGeese-Dash-dev28.zip`**。退出游戏，将压缩包中的 `MindBlastBox01` 文件夹放进正式服 `_retail_/Interface/AddOns/`。已安装 dev28 的玩家可直接沿用。更早版本请更新到 dev28，以便读取饰品状态，并区分复仇角色存活脱战和死亡。
3. 使用 Radeon 显卡的玩家可先在安装目录双击 **`显卡自检.cmd`**。进入游戏并启用 Dash，确认整个面板可见，再打开 RyoGeese 或双击安装目录中的 **`点我启动.exe`**。

桌面软件和游戏插件分别安装、更新。当前软件测试版**未作数字签名**。请从本项目发布页下载，页面同时提供源码和 `SHA256SUMS.txt` 校验文件。

## 第一次使用

先在游戏里用 [SimulationCraft 插件](https://github.com/simulationcraft/simc-addon) 输入 `/simc`，复制当前角色的完整导出，再从 RyoGeese 主页面顶部的下拉菜单选择专精。

### 复仇、痛苦和毁灭

在游戏和 RyoGeese 中选好同一专精，点击“导入 SIMC”，粘贴完整导出。需要时可先点“复制推荐天赋”，在游戏中应用天赋后重新导出 `/simc`。填写常用技能按键，保持 Dash 面板完整可见，点击“定位并开始推荐”。

| 专精 | 支持的英雄天赋 | 建议先看什么 |
| --- | --- | --- |
| 复仇 | 湮灭者、奥达奇收割者 | 接怪前优先提示献祭光环。湮灭者会看怒气、残片和虚空陨落，合适时可提前打幽魂炸弹。 |
| 痛苦 | 灵魂收割者、地狱召唤者 | 先用单目标木桩检查持续伤害刷新和灵魂碎片消耗。 |
| 毁灭 | 地狱召唤者、恶魔使徒 | 先用单目标木桩检查技能替换和灵魂碎片消耗。 |

**复仇**可点“复制尖刺宏”，在游戏中创建宏并放到破裂的按键位置。暂缓爆发会保留烈火烙印和常规变身，免费变身仍可提示。邪能毁灭由玩家掌握。本次木桩测试使用湮灭者，团本承伤和换坦时机还需实际战斗验证。

**痛苦和毁灭**分别保存导出和按键。同一行的替换技能共用一个按键。先结束当前推荐，再切换专精。

### 唤魔师

在游戏里先切好专精，保持对应的 Dash 面板完整可见。桌面端选择“增辉”或“湮灭”，点击“导入 SIMC”，粘贴一名 90 级角色的完整 `/simc` 导出。软件自动识别专精和当前英雄天赋，无需另选预设。只粘贴天赋代码无法完成导入。更换天赋或装备后请重新导出并导入。

**增辉 · 实战提醒**（时空守卫、鳞长）

- 点击“开始提醒”。左侧大数字是身上黑檀的剩余时间，技能冷却另列。紫字是预告，继续打手里的技能。黑檀、火焰吐息或地壳激变亮框时，手里这招读完再接亮框的技能。
- 页面按天赋显示黑檀的补法。选了 Double-time 通常转好就开，其他配置通常在剩约 4～5 秒时补。蓄力看格子里的“蓄 1 档”或“瞬发满档”。
- “实战”会提醒先知先觉充能，队友由你选择。单人练习可在小窗切到“木桩”，查看自身先知先觉时间。想逐招练习，可退出小窗，点“切换到技能推荐”。

**湮灭 · 单体推荐**（鳞长、塑焰者）

- 可选“设置技能按键”，再点“定位并开始推荐”。释缚烈焰沿用狂龙之怒的按键，碧蓝横扫沿用碧蓝打击的按键。
- 看到“下一招”先准备，当前裂解读完再接。鳞长点出掠空扫射后，看到“回飞”就把下一招留给深呼吸，**不要再起一发裂解**。

**先试一轮单人木桩。** 增辉看一轮黑檀和两次蓄力的提示，湮灭看裂解期间能否预告下一招。若面板被遮挡或提示中断，先检查面板并重新定位。当前唤魔师实测以零套装的时空守卫增辉和鳞长湮灭单目标短测为主。提示日志记录画面和建议，不能证明实际按键或命中。队友增益覆盖、团本分工和多目标表现仍需另行验证。

### 浩劫恶魔猎手

选择“浩劫”后会打开浩劫单目标页面。

1. 点击“导入SIMC”，粘贴并确认，核对英雄天赋和套装件数。
2. 点击“设置技能按键”填写常用按键。刃舞和死亡横扫等共用一个按键的技能只填一次，也可以留空。
3. 保持游戏和浩劫 Dash 面板完整可见，点击“定位并开始推荐”。

点击“返回职业选择”可以回到主页面。

### 暗牧和恶魔术

按主页面的四个步骤从上到下操作，完成前一步后会解锁下一步。

| 步骤 | 操作 |
| --- | --- |
| **1 · 导入 SIMC** | 点击“导入SIMC”，粘贴并确认。软件会核对职业、天赋和装备，并载入已支持的循环。 |
| **2 · 定位插件** | 保持游戏和 Dash 面板完整可见，点击“定位插件”，等待显示完成。 |
| **3 · 技能定位** | 点击“设置技能按键”，填写你实际使用的按键，例如 `1`、`E`、`Shift+1`。按键可以部分填写，也可以全部留空。打开过设置即可继续。 |
| **4 · 开始** | 勾选“确认配置，准备开始”，点击“开始推荐”。首次载入需要等待，完成后会出现推荐小窗。 |

各专精分别保存上次的 SIMC 和按键。“导入SIMC”窗口里可以选择“载入上次”。更换天赋或装备后，请重新导入当前角色资料。

## 推荐小窗

**主动饰品**放在上栏（13 号位）。战斗中有可攻击目标，且 Dash 确认饰品可用时，常规推荐窗口会在技能图标旁显示“主动”。右键技能图标可复制 `/use 13` 宏。使用时机由你决定，暂缓爆发时提示会隐藏。

- **技能名称与按键**显示当前收到的建议。未填写按键时，暗牧和恶魔术会显示“鼠标点击”，浩劫在极简模式下会显示技能名。
- 点击**暂缓爆发**或**恢复爆发**切换爆发推荐，右上角会显示当前状态。
- 点击**极简**切换为主要显示按键的小窗。双击小窗或按 `Esc` 返回标准模式。
- 移动插件或调整面板大小、字号后，点击**重新定位**。
- 点击**退出**关闭推荐小窗并结束本次推荐。

软件每 500 毫秒安排一次取图。玩家在游戏中排队的下一次按键不会出现在当前画面里，连续按键时要给资源和冷却留出结算时间。

浩劫在怒气不超过 40 时，可能会提示“有碎片就吃”。出现“平砍等怒气”时，留意“优先吃碎片”的提示。工具根据怒气和当前推荐提醒你看一眼周围，是否有碎片要看游戏画面。

恶魔术在 2 碎片读狱火箭，以及自动爆发、暴君就绪时以 4 碎片读暗影箭，会在技能旁显示「只读一发」。黄字提醒连按风险，技能优先级照常计算。

## 可选的技能图标

本项目不附带游戏技能图片和网络音效。没有图标包时，技能名称与按键仍可正常使用，图标位置留空。

如果你已有符合规则的图标包，在主页面点击 **“导入图标包”**，选择 ZIP 文件即可，**无需解压或逐个设置**。当前在专精设置页时，先点击“返回职业选择”。更新时重新导入新包。

一个包可以包含多个专精的图标。图标包制作规则见 [ICON_IMPORT.txt](ICON_IMPORT.txt)。

## 电脑与游戏要求

| 项目 | 当前范围 |
| --- | --- |
| 游戏 | 正式服 90 级角色。复仇、痛苦、毁灭、增辉、湮灭和浩劫支持 **12.1.7**，暗牧和恶魔术支持 **12.1.5 或 12.1.7**。具体天赋由导入检查确定。 |
| 系统与显卡实测 | **Windows 11 + NVIDIA RTX 5080**。 |
| 其他 NVIDIA 显卡 | **RTX 30 系及以上为理论兼容目标**，没有逐型号实机验证。 |
| AMD | AMD 处理器可用。支持 DirectX 12 的 Radeon 显卡可试用 [DirectML](AMD_PREVIEW.md)，**理论兼容，待 AMD 实卡验证**。 |
| 内存与运行环境 | **8GB 内存没有实机兼容保证**；显卡驱动及微软 Visual C++ x64 运行库需满足程序要求。 |

**作者早期留言（保留原文）**

> 后续会想办法制作A卡的支持但是目前无法保证且没有A卡可以测试。个人第一次制作采用成熟的CUDA库工具，后续会想办法支持，并承诺蓝宝石7900XTX是世界上最美的显卡。

## 常见问题

**为什么新安装后还有上次的 SIMC？**<br>
角色资料和按键保存在本机用户目录，卸载时会保留，方便重新安装后继续使用。公开安装包不包含制作人的私人 SIMC、按键或日志。

**定位失败或移动了 Dash 怎么办？**<br>
确认游戏窗口和 Dash 面板完整可见，再点击“定位插件”或推荐小窗中的“重新定位”。调整位置、大小或字号后都需要重新定位。异常处理的具体范围见 [运行边界说明](app/运行边界说明.txt)。

**循环怎么更新？需要自己导入吗？**<br>
循环由维护者核对游戏补丁和 SimulationCraft 变化，验证后随软件版本发布。玩家下载新版软件即可，无需自行导入循环文件。当前不会在线自动更新循环。

**遇到问题怎么反馈？**<br>
点击主页面的“打开日志”，找到出问题时对应的“报错”或“推荐”记录，再到 [Issues](https://github.com/muttsf/RyoGeese/issues) 说明现象、软件版本、显卡型号和发生时间。提交日志前，请检查是否含有不愿公开的信息。

日志会分卷并清理已关闭的旧记录，约 **200MiB** 为清理目标。清理失败不会为了限制大小而阻塞推荐。

<details>
<summary>查看本机数据保存位置</summary>

- 复仇、痛苦和毁灭的 SIMC 与按键分别保存在 `%LOCALAPPDATA%\RyoGeese` 下的 `vengeance`、`affliction` 和 `destruction` 文件夹内。各文件名为 `setup.json`。
- 浩劫的 SIMC 与按键保存在 `%LOCALAPPDATA%\RyoGeese\havoc\setup.json`。
- 暗牧和恶魔术的 SIMC 与按键保存在 `%LOCALAPPDATA%\AiHekili\startup\source_trial\`。
- 报错与推荐日志保存在 `%LOCALAPPDATA%\RyoGeese\logs`。
- 导入的图标保存在 `%LOCALAPPDATA%\RyoGeese\icons`。

更新或卸载前，请退出主窗口和推荐小窗。插件设置由游戏单独保存。

</details>

## 开发与许可

欢迎提交 Issue 或 PR。建议一次处理一个问题，说明修改原因和验证结果。影响推荐、识别或安装流程的变更需要相应核验。

- [构建说明](BUILDING_PORTABLE.txt)：准备运行依赖、组装程序和构建安装器。当前需要自行提供清单匹配的依赖，尚无自动下载依赖的一键构建。
- [更新维护流程](MAINTENANCE.txt)：检查游戏补丁与 SIMC、验证并发布循环。
- `app/`：桌面界面、内置循环、视觉识别监督和参考资料。
- `native/`：独立 GPU 读取器源码；外部运行依赖的校验清单见 `DEPENDENCIES.json`。

自有源码采用 **GPL-3.0-only**；自有 GPU 读取器另有 NVIDIA／微软运行库附加许可。第三方组件保留各自许可，详见 [LICENSE](LICENSE)、[许可范围](LICENSING.md) 和 [第三方声明](app/notices/)。

---

## English

[返回中文 / Back to Chinese](#ryogeese)

RyoGeese is a free, open-source desktop tool by **手电加鞭**. It reads the separate Dash addon on screen and shows the recommended ability and keybind.

**One installer covers NVIDIA and AMD GPUs.** RyoGeese prefers NVIDIA with CUDA. On systems with only AMD GPUs, it selects DirectML automatically. **Radeon compatibility is theoretical pending tests on AMD hardware.** See the [graphics self-test and testing notes](AMD_PREVIEW.md#english).

Vengeance Demon Hunter (Annihilator) passed a single-target dummy test. **Affliction and Destruction are available for testing and still need in-game verification.** All eight specializations support the on-use trinket reminder in the standard recommendation window.

Augmentation Evoker keeps its three reminders for Ebon Might, Fire Breath, and Upheaval. Devastation Evoker, Havoc Demon Hunter, Voidweaver Shadow Priest, and Diabolist Demonology Warlock continue to offer single-target recommendations.

Use Hold Burst to save major cooldowns for a particular raid phase or target.

**[Download desktop app](https://github.com/muttsf/RyoGeese/releases) · [Public release addon](https://github.com/muttsf/RyoGeese/releases/download/v0.1.0-beta.9/RyoGeese-Dash-dev28.zip) · [Report an issue](https://github.com/muttsf/RyoGeese/issues)**

Public beta **0.1.0-beta.9** pairs with **Dash 1.52-DHT-dev.28**. Vengeance, Affliction, Destruction, Augmentation, Devastation, and Havoc support full retail **12.1.7** exports. Shadow and Demonology support compatible exports from **12.1.5 and 12.1.7**.

If you like this project, please consider giving it a **Star**. Issues and pull requests are welcome.

### Rotation sources and testing priorities

The single-target priorities adapt SimulationCraft to the cooldowns, buffs and resources visible in Dash. Dummy comparisons use a matching character profile and fight duration. [SimulationCraft reference](https://github.com/simulationcraft/simc/tree/b89849b9d6e8607f2e46528d11315661ddec1890)

RyoGeese checks your SIMC export for specialization, talents, equipment, and set bonuses, then configures the built-in rules for your character. Maintainers validate rotation changes and distribute them with software releases.

Havoc recommendations account for Fury, Metamorphosis, and the availability of abilities such as Reaver’s Glaive. Shadow tracks Insanity, damage over time, and cooldowns. Demonology tracks Soul Shards, Grimoire replacements, Tyrant cooldown, and Wild Imps.

Havoc, Shadow, and Demonology were tested against a training dummy on retail **12.1.7.71319** without tier set pieces. The Havoc test used **Aldrachi Reaver with zero set pieces**. Testing of other talent and set combinations is limited. The import check determines which profiles the app accepts.

Feedback on the following questions is especially helpful.

- Does importing your actual SIMC export select the expected configuration?
- Do the ability priorities, DoT maintenance, and use of Fury, Insanity, or Soul Shards make sense?
- Does Hold Burst behave as expected when saving cooldowns for a raid phase or target?

When reporting a problem, include your talent setup, the approximate time, and the relevant recommendation log. Remove any personal information you do not want to share.

### Download and installation

First-time users need to install both the **desktop app** and the **game addon** separately.

1. Open the [download page](https://github.com/muttsf/RyoGeese/releases). Under **Assets**, download the installer whose name ends in **`x64-Setup.exe`**, run it, and finish installation. Players do not need the source ZIP.
2. Download **`RyoGeese-Dash-dev28.zip`**. Exit the game and extract the `MindBlastBox01` folder into `_retail_/Interface/AddOns/`. If you already have dev28, keep it. Earlier versions need an update for the trinket reminder and for Vengeance to distinguish an out-of-combat player from a dead player.
3. If you use a Radeon GPU, first run **`显卡自检.cmd`** in the installation folder to check your setup. Launch the game, enable Dash, and keep the entire panel visible. Open RyoGeese or double-click **`点我启动.exe`** in the installation folder.

The app and addon are installed and updated separately. This test release is **not digitally signed**. Download it from this project's release page, which also provides the corresponding source and `SHA256SUMS.txt`.

### First-time setup

In the game, enter `/simc` using the [SimulationCraft addon](https://github.com/simulationcraft/simc-addon) and copy your character’s full export. Select your specialization from the dropdown at the top of the main RyoGeese window. The button names below match the Chinese interface.

#### Vengeance, Affliction, and Destruction

Choose the same specialization in the game and RyoGeese. Click “导入 SIMC” and paste the full export. To try a suggested build, use “复制推荐天赋”, apply it in the game, and export `/simc` again. Set your ability keys, keep the entire Dash panel visible, and click “定位并开始推荐”.

| Specialization | Hero talents | What to check first |
| --- | --- | --- |
| Vengeance | Annihilator, Aldrachi Reaver | The opening recommendation prioritizes Immolation Aura before the pull. Annihilator can recommend Spirit Bomb before reaching the fragment cap based on Fury, fragments, and Voidfall. |
| Affliction | Soul Harvester, Hellcaller | Check damage-over-time refreshes and Soul Shard spending on a single dummy. |
| Destruction | Hellcaller, Diabolist | Check ability replacements and Soul Shard spending on a single dummy. |

**Vengeance** offers a Demon Spikes macro through “复制尖刺宏”. Create the macro in the game and put it on your Fracture key. Hold Burst saves Fiery Brand and regular Metamorphosis. Free Metamorphosis can still appear. You decide when to use Fel Devastation. The dummy test used Annihilator. Raid mitigation and tank swaps still need live testing.

**Affliction and Destruction** save separate exports and keybinds. Replacements on the same row share a key. End the active session before switching specializations.

#### Evoker

Switch to the desired specialization in the game and keep its Dash panel fully visible. In RyoGeese, select “增辉” or “湮灭”, click “导入 SIMC”, and paste the full `/simc` export for one level 90 character. The app detects the specialization and active hero talents. A talent string alone is insufficient. Import a fresh export after changing talents or equipment.

**Augmentation reminders** (Chronowarden or Scalecommander)

- Click “开始提醒”. The large number on the left shows the time remaining on your Ebon Might buff. Its cooldown is shown separately. Keep casting during a purple preview. When Ebon Might, Fire Breath, or Upheaval lights up, finish your current cast and use the highlighted ability next.
- The setup page shows the refresh rule for your talents. With Double-time, generally refresh Ebon Might on cooldown. Other builds generally refresh with about 4–5 seconds left. Look for “蓄 1 档” (rank 1) or “瞬发满档” (instant maximum rank).
- “实战” tracks Prescience charges. Choose the recipient yourself. Switch the overlay to “木桩” for your own Prescience timer when practicing solo. For individual spell recommendations, close the overlay and click “切换到技能推荐”.

**Devastation single-target recommendations** (Scalecommander or Flameshaper)

- Optionally enter keybinds under “设置技能按键”, then click “定位并开始推荐”. Unbound Flame shares Dragonrage's key, and Azure Sweep shares Azure Strike's key.
- “下一招” previews your next ability. Finish your current Disintegrate. With Scalecommander's Strafing Run, “回飞” means use Deep Breath next. **Do not start another Disintegrate.**

**Start with a short solo dummy test.** For Augmentation, watch an Ebon Might cycle and both empower reminders. For Devastation, check the preview during Disintegrate. If the panel is obscured or reminders stop, check Dash and locate it again. Evoker testing has focused on short single-target sessions with zero tier pieces on Chronowarden Augmentation and Scalecommander Devastation. Logs record observations and recommendations. They cannot confirm keypresses or hits. Group buff coverage, raid assignments, and multi-target performance remain unverified.

#### Havoc Demon Hunter

Choose “浩劫” to open the Havoc setup page.

1. Click “导入SIMC”, paste your export, and confirm. Check your hero talents and equipped set piece count.
2. Click “设置技能按键” to enter your keybinds. Abilities that share a key, such as Blade Dance and Death Sweep, need only one entry. You can also leave the keys blank.
3. Keep the game and the full Havoc Dash panel visible and click “定位并开始推荐”.

Click “返回职业选择” to return to the main page.

#### Shadow Priest and Demonology Warlock

Follow the four cards from top to bottom. Completing a step unlocks the next one.

| Step | Action |
| --- | --- |
| **1 · Import SIMC** | Click “导入SIMC”, paste your export, and confirm. The app checks your specialization, talents, and equipment and loads a supported rotation. |
| **2 · Locate Dash** | Keep the game and entire Dash panel visible, click “定位插件”, and wait for completion. |
| **3 · Set ability keys** | Click “设置技能按键” and enter the keys you actually use, such as `1`, `E`, or `Shift+1`. You may leave some or all keys blank. Opening the settings is enough to continue. |
| **4 · Start** | Check “确认配置，准备开始”, then click “开始推荐”. Allow time for the initial load; the recommendation window appears when ready. |

The app stores SIMC exports and keybinds separately for each specialization. Choose “载入上次” in the import dialog to reuse your last export. Import a fresh export after changing talents or equipment.

### Recommendation window

Equip your **on-use trinket** in the upper slot (13). When you have an attackable target in combat and Dash confirms the trinket is ready, “主动” appears next to the ability icon in the standard window. Right-click the icon to copy the `/use 13` macro. You choose when to use it. Hold Burst hides this reminder.

- The window displays the recommended **ability and keybind**. With a blank keybind, Shadow and Demonology show “鼠标点击” (“Mouse click”). Havoc shows the ability name in minimal mode.
- Click **“暂缓爆发”** (Hold Burst) or **“恢复爆发”** (Resume Burst) to change burst recommendations. The current state appears in the upper right.
- Click **“极简”** for a smaller window that focuses on the keybind. Double-click it or press `Esc` to return to the standard view.
- After moving Dash or changing its size or font size, click **“重新定位”** to locate it again.
- Click **“退出”** to close the recommendation window and end the session.

The app schedules a screen sample every 500 ms. Queued player inputs can precede the next visual update.

At 40 Fury or less, Havoc may show “有碎片就吃” (pick up a fragment if available). When waiting for Fury from auto-attacks, look for “优先吃碎片” (prioritize fragments). These reminders use Fury and the current recommendation. Check the ground in the game for nearby fragments.

Demonology displays 「只读一发」 (cast once) for Infernal Bolt at two shards, and for Shadow Bolt at four shards when automatic burst is on and Tyrant is ready.

### Optional ability icons

The project does not bundle game ability images or internet audio clips. Without an icon pack, ability names and keybinds still work, while the icon area stays blank.

If you have a compatible icon pack, click **“导入图标包”** on the main page and select the ZIP. From a specialization setup page, first click “返回职业选择”. **No extraction or individual icon setup is required.** Import the new pack again when updating it.

A pack may contain icons for multiple specializations. See [ICON_IMPORT.txt](ICON_IMPORT.txt) for the pack format in Chinese.

### Hardware and game requirements

| Item | Current scope |
| --- | --- |
| Game | Level 90 on retail. Vengeance, Affliction, Destruction, Augmentation, Devastation, and Havoc support **12.1.7**. Shadow and Demonology support **12.1.5 or 12.1.7**. The import check determines talent support. |
| Tested system and GPU | **Windows 11 + NVIDIA RTX 5080**. |
| Other NVIDIA GPUs | **RTX 30 series and newer are theoretical compatibility targets**, without testing on every model. |
| AMD | AMD processors are supported. Radeon GPUs with DirectX 12 can try [DirectML](AMD_PREVIEW.md#english). **Compatibility is theoretical pending tests on AMD hardware.** |
| Memory and runtime environment | **There is no real-machine compatibility guarantee for 8GB RAM configurations.** The GPU driver and Microsoft Visual C++ x64 runtime must meet the application's requirements. |

**Earlier note from the author**  “I will try to add AMD GPU support, but I cannot guarantee it yet and do not have an AMD card for testing. This is my first software project, and I used mature CUDA libraries and tools. I will look for ways to support AMD in the future, and I hereby promise that the Sapphire 7900 XTX is the most beautiful graphics card in the world.”

### Frequently asked questions

**Why does a fresh installation still show my previous SIMC export?**<br>
Character data and keybinds are stored in your local user directory and intentionally retained during uninstallation. The public installer does not contain the author's private SIMC export, keybinds, or logs.

**What if locating Dash fails, or I move the panel?**<br>
Keep the game window and the entire Dash panel visible, then use “定位插件” or “重新定位”. Locate it again after changing its position, size, or font size. See [runtime boundaries](app/运行边界说明.txt) for details in Chinese.

**How are rotations updated? Do I need to import one myself?**<br>
Maintainers review game patches and SimulationCraft changes, validate updates, and release them with the software. Download the new app version to receive them. You do not import rotation files, and the current release does not update rotations automatically online.

**How do I report a problem?**<br>
Click “打开日志” on the main page and find the corresponding error or recommendation log. Open an [issue](https://github.com/muttsf/RyoGeese/issues) describing what happened, your app version, GPU model, and the time. Check logs for information you do not want to make public before uploading them.

Logs are rotated, and old closed log files are cleaned up with a target of approximately **200MiB**. A cleanup failure will not block recommendations to enforce that target.

<details>
<summary>Local data locations</summary>

- Vengeance, Affliction, and Destruction each store `setup.json` in their own `vengeance`, `affliction`, or `destruction` subfolder under `%LOCALAPPDATA%\RyoGeese`.
- Havoc stores its SIMC export and keybinds in `%LOCALAPPDATA%\RyoGeese\havoc\setup.json`.
- Shadow and Demonology store their SIMC exports and keybinds in `%LOCALAPPDATA%\AiHekili\startup\source_trial\`.
- Error and recommendation logs are in `%LOCALAPPDATA%\RyoGeese\logs`.
- Imported icons are in `%LOCALAPPDATA%\RyoGeese\icons`.

Exit both the main and recommendation windows before updating or uninstalling. The game stores addon settings separately.

</details>

### Development and licensing

Issues and pull requests are welcome. Keep changes focused and explain the reason and validation. Changes affecting recommendations, recognition, or installation need appropriate checks.

- [Build instructions](BUILDING_PORTABLE.txt): Prepare runtime dependencies, assemble the app, and build the installer. You currently need to supply dependencies matching the manifest; there is no one-click build with automatic dependency downloads.
- [Maintenance workflow](MAINTENANCE.txt): Review game patches and SIMC, validate changes, and release rotations.
- `app/`: Desktop UI, built-in rotation, visual recognition supervision, and reference data.
- `native/`: Independent GPU reader source. External runtime dependency hashes are listed in `DEPENDENCIES.json`.

Project-owned source is licensed under **GPL-3.0-only**. The project-owned GPU reader has an additional permission for NVIDIA and Microsoft runtimes. Third-party components retain their own licenses; see [LICENSE](LICENSE), [licensing scope](LICENSING.md), and [third-party notices](app/notices/).
