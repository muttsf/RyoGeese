<img src="app/assets/RyoGeese.png" alt="RyoGeese Logo" width="96">

# RyoGeese

[English](#english)

由手电加鞭制作的免费开源早期测试版。通过视觉识别读取独立的 Dash 插件显示的信息，在本机给出技能推荐。做这个工具的初衷很简单，我觉得魔兽世界自带的技能推荐还不够好用，希望大家都能轻松上手。个人认为尤其适合打团本，想把爆发留给某个阶段或目标时，点一下“暂缓爆发”就行。

本版支持浩劫恶魔猎手、暗牧（虚空编织者）和恶魔术（恶魔使徒）的首领单目标循环。推荐小窗显示当前建议的技能和对应按键。

**[下载软件](https://github.com/muttsf/RyoGeese/releases) · [公开版配套插件](https://github.com/muttsf/RyoGeese/releases/download/v0.1.0-beta.6/RyoGeese-Dash-dev22.zip) · [反馈问题](https://github.com/muttsf/RyoGeese/issues)**

当前公开测试版 **0.1.0-beta.6**。浩劫支持正式服 **12.1.7** 的角色导出，暗牧和恶魔术支持 **12.1.5、12.1.7** 的已适配导出。

喜欢这个项目的话，欢迎点个 **Star**，也欢迎通过 Issues 和 PR 一起改进。

## 循环来源与测试重点

单体循环参考 SimulationCraft 的优先级，再按 Dash 当次画面能提供的技能、资源和增益状态做决策。12.1.7 的训练假人对照使用玩家自己的天赋和装备。[SimC 对照版本](https://github.com/simulationcraft/simc/tree/b89849b9d6e8607f2e46528d11315661ddec1890)

导入自己的 SIMC 后，软件会核对专精、天赋、装备和套装，并按当前角色配置内置规则。循环由维护者验证后随软件发布，玩家可以使用自己的角色、装备和按键。

浩劫会结合怒气、变身状态和收割者战刃等技能的可用情况给出建议。暗牧根据狂乱、持续伤害与冷却选择下一招。恶魔术会看灵魂碎片、魔典替换状态、暴君冷却和小鬼数量。

三个专精都在正式服 **12.1.7.71319** 用无套装角色做过木桩测试。浩劫实测使用**奥达奇收割者，套装 0 件**。其他天赋和套装组合的实测覆盖仍有限，具体支持情况以导入结果为准。

欢迎重点反馈以下几方面的使用感受。

- 自己的实际 SIMC 能否正确核对，载入的配置是否符合预期。
- 技能顺序、持续伤害维持，以及怒气、狂乱和灵魂碎片的使用是否合理。
- 团本中暂缓爆发、为指定阶段或目标留爆发时，推荐是否符合预期。

反馈时请附天赋配置、发生时间和对应推荐日志，并删去不愿公开的个人信息。

## 下载与安装

第一次使用，需要分别安装**桌面软件**和**游戏插件**。

1. 打开[软件下载页](https://github.com/muttsf/RyoGeese/releases)，在附件 **Assets** 中下载名称以 **`x64-Setup.exe`** 结尾的安装包，运行并完成安装。普通用户不需要下载源码 ZIP。
2. 下载配套的 **`RyoGeese-Dash-dev22.zip`**。退出游戏，将压缩包中的 `MindBlastBox01` 文件夹放进正式服 `_retail_/Interface/AddOns/`。从旧版升级时也请更新插件，以便显示浩劫面板和计时信息。
3. 进入游戏并启用 Dash，确认整个插件面板可见。打开 RyoGeese，也可以双击软件安装目录中的 **`点我启动.exe`**。

桌面软件和游戏插件分别安装、更新。当前软件测试版**未作数字签名**。请从本项目发布页下载，页面同时提供源码和 `SHA256SUMS.txt` 校验文件。

## 第一次使用

先在游戏里用 [SimulationCraft 插件](https://github.com/simulationcraft/simc-addon) 输入 `/simc`，复制当前角色的完整导出，再从 RyoGeese 主页面顶部的下拉菜单选择专精。

### 浩劫恶魔猎手

选择“浩劫（测试版）”后会打开浩劫单目标页面。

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

三个专精分别保存上次的 SIMC 和按键。“导入SIMC”窗口里可以选择“载入上次”。更换天赋或装备后，请重新导入当前角色资料。

## 推荐小窗

- **技能名称与按键**显示当前收到的建议。未填写按键时，暗牧和恶魔术会显示“鼠标点击”，浩劫在极简模式下会显示技能名。
- 点击**暂缓爆发**或**恢复爆发**切换爆发推荐，右上角会显示当前状态。
- 点击**极简**切换为主要显示按键的小窗。双击小窗或按 `Esc` 返回标准模式。
- 移动插件或调整面板大小、字号后，点击**重新定位**。
- 点击**退出**关闭推荐小窗并结束本次推荐。

三个专精都每 500 毫秒安排一次取图。玩家在游戏中排队的下一次按键不会出现在当前画面里，连续按键时要给资源和冷却留出结算时间。

浩劫在怒气不超过 40 时，可能会提示“有碎片就吃”。出现“平砍等怒气”时，留意“优先吃碎片”的提示。工具根据怒气和当前推荐提醒你看一眼周围，是否有碎片要看游戏画面。

恶魔术在 2 碎片读狱火箭，以及自动爆发、暴君就绪时以 4 碎片读暗影箭，会在技能旁显示「只读一发」。黄字提醒连按风险，技能优先级照常计算。

## 可选的技能图标

本项目不附带游戏技能图片和网络音效。没有图标包时，技能名称与按键仍可正常使用，图标位置留空。

如果你已有符合规则的图标包，在主页面点击 **“导入图标包”**，选择 ZIP 文件即可，**无需解压或逐个设置**。在浩劫页面时先点击“返回职业选择”。更新时重新导入新包。

一个包可以包含多个专精的图标。图标包制作规则见 [ICON_IMPORT.txt](ICON_IMPORT.txt)。

## 电脑与游戏要求

| 项目 | 当前范围 |
| --- | --- |
| 游戏 | 正式服 90 级角色。浩劫支持 **12.1.7**，暗牧和恶魔术支持 **12.1.5 或 12.1.7**。具体天赋由导入检查确定。 |
| 系统与显卡实测 | **Windows 11 + NVIDIA RTX 5080**。 |
| 其他 NVIDIA 显卡 | **RTX 30 系及以上为理论兼容目标**，没有逐型号实机验证。 |
| AMD | AMD CPU 可以使用；**AMD 显卡暂不支持**。 |
| 内存与运行环境 | **8GB 内存没有实机兼容保证**；显卡驱动及微软 Visual C++ x64 运行库需满足程序要求。 |

**作者补充：**

后续会想办法制作A卡的支持但是目前无法保证且没有A卡可以测试。个人第一次制作采用成熟的CUDA库工具，后续会想办法支持，并承诺蓝宝石7900XTX是世界上最美的显卡。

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

RyoGeese is a free, open-source desktop tool by **手电加鞭**. It reads the separate Dash addon on screen and shows the recommended ability and keybind. This release supports Havoc Demon Hunter, Voidweaver Shadow Priest, and Diabolist Demonology Warlock on a single boss target.

Use Hold Burst to save major cooldowns for a particular raid phase or target.

**[Download desktop app](https://github.com/muttsf/RyoGeese/releases) · [Public release addon](https://github.com/muttsf/RyoGeese/releases/download/v0.1.0-beta.6/RyoGeese-Dash-dev22.zip) · [Report an issue](https://github.com/muttsf/RyoGeese/issues)**

Current public beta **0.1.0-beta.6**. Havoc supports retail **12.1.7** exports. Shadow and Demonology support compatible exports from **12.1.5 and 12.1.7**.

If you like this project, please consider giving it a **Star**. Issues and pull requests are welcome.

### Rotation sources and testing priorities

The single-target priorities adapt SimulationCraft to the cooldowns, buffs and resources visible in Dash. Dummy comparisons use a matching character profile and fight duration. [SimulationCraft reference](https://github.com/simulationcraft/simc/tree/b89849b9d6e8607f2e46528d11315661ddec1890)

RyoGeese checks your SIMC export for specialization, talents, equipment, and set bonuses, then configures the built-in rules for your character. Maintainers validate rotation changes and distribute them with software releases.

Havoc recommendations account for Fury, Metamorphosis, and the availability of abilities such as Reaver’s Glaive. Shadow tracks Insanity, damage over time, and cooldowns. Demonology tracks Soul Shards, Grimoire replacements, Tyrant cooldown, and Wild Imps.

All three specializations were tested against a training dummy on retail **12.1.7.71319** without tier set pieces. The Havoc test used **Aldrachi Reaver with zero set pieces**. Testing of other talent and set combinations is limited. The import check determines which profiles the app accepts.

Feedback on the following questions is especially helpful.

- Does importing your actual SIMC export select the expected configuration?
- Do the ability priorities, DoT maintenance, and use of Fury, Insanity, or Soul Shards make sense?
- Does Hold Burst behave as expected when saving cooldowns for a raid phase or target?

When reporting a problem, include your talent setup, the approximate time, and the relevant recommendation log. Remove any personal information you do not want to share.

### Download and installation

First-time users need to install both the **desktop app** and the **game addon** separately.

1. Open the [download page](https://github.com/muttsf/RyoGeese/releases). Under **Assets**, download the installer whose name ends in **`x64-Setup.exe`**, run it, and finish installation. Players do not need the source ZIP.
2. Download **`RyoGeese-Dash-dev22.zip`**. Exit the game and extract the `MindBlastBox01` folder into `_retail_/Interface/AddOns/`. If you are upgrading, update the addon as well to get the Havoc panel and timing information.
3. Launch the game, enable Dash, and keep its entire panel visible. Open RyoGeese, or double-click **`点我启动.exe`** in the application's installation folder.

The app and addon are installed and updated separately. This test release is **not digitally signed**. Download it from this project's release page, which also provides the corresponding source and `SHA256SUMS.txt`.

### First-time setup

In the game, enter `/simc` using the [SimulationCraft addon](https://github.com/simulationcraft/simc-addon) and copy your character’s full export. Select your specialization from the dropdown at the top of the main RyoGeese window. The button names below match the Chinese interface.

#### Havoc Demon Hunter

Choose “浩劫（测试版）” to open the Havoc setup page.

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

- The window displays the recommended **ability and keybind**. With a blank keybind, Shadow and Demonology show “鼠标点击” (“Mouse click”). Havoc shows the ability name in minimal mode.
- Click **“暂缓爆发”** (Hold Burst) or **“恢复爆发”** (Resume Burst) to change burst recommendations. The current state appears in the upper right.
- Click **“极简”** for a smaller window that focuses on the keybind. Double-click it or press `Esc` to return to the standard view.
- After moving Dash or changing its size or font size, click **“重新定位”** to locate it again.
- Click **“退出”** to close the recommendation window and end the session.

All three specializations sample the screen every 500 ms. Queued player inputs can precede the next visual update.

At 40 Fury or less, Havoc may show “有碎片就吃” (pick up a fragment if available). When waiting for Fury from auto-attacks, look for “优先吃碎片” (prioritize fragments). These reminders use Fury and the current recommendation. Check the ground in the game for nearby fragments.

Demonology displays 「只读一发」 (cast once) for Infernal Bolt at two shards, and for Shadow Bolt at four shards when automatic burst is on and Tyrant is ready.

### Optional ability icons

The project does not bundle game ability images or internet audio clips. Without an icon pack, ability names and keybinds still work, while the icon area stays blank.

If you have a compatible icon pack, click **“导入图标包”** on the main page and select the ZIP. From the Havoc page, first click “返回职业选择”. **No extraction or individual icon setup is required.** Import the new pack again when updating it.

A pack may contain icons for multiple specializations. See [ICON_IMPORT.txt](ICON_IMPORT.txt) for the pack format in Chinese.

### Hardware and game requirements

| Item | Current scope |
| --- | --- |
| Game | Level 90 on retail. Havoc supports **12.1.7**. Shadow and Demonology support **12.1.5 or 12.1.7**. The import check determines talent support. |
| Tested system and GPU | **Windows 11 + NVIDIA RTX 5080**. |
| Other NVIDIA GPUs | **RTX 30 series and newer are theoretical compatibility targets**, without testing on every model. |
| AMD | AMD CPUs can be used. **AMD GPUs are not currently supported.** |
| Memory and runtime environment | **There is no real-machine compatibility guarantee for 8GB RAM configurations.** The GPU driver and Microsoft Visual C++ x64 runtime must meet the application's requirements. |

**Author's note:** “I will try to add AMD GPU support, but I cannot guarantee it yet and do not have an AMD card for testing. This is my first software project, and I used mature CUDA libraries and tools. I will look for ways to support AMD in the future, and I hereby promise that the Sapphire 7900 XTX is the most beautiful graphics card in the world.”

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
