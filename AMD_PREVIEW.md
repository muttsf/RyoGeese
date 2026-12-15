# RyoGeese · AMD 显卡测试说明

[English](#english) · [返回使用说明](README.md)

**AMD Radeon 显卡目前为理论兼容，待实卡验证。** [RyoGeese 0.1.0-beta.9](https://github.com/muttsf/RyoGeese/releases) 的 Windows x64 安装包同时包含 CUDA 和 DirectML。检测到 NVIDIA 显卡时优先使用 CUDA，只有 AMD 显卡时自动使用 DirectML。安装一个版本即可。

## 如何测试

1. 在 Windows 11 x64 上使用支持 DirectX 12 的 Radeon 驱动并安装微软 Visual C++ x64 运行库。安装 RyoGeese。游戏插件单独安装，已有 Dash 1.52-DHT-dev.28 可继续使用。
2. 在安装目录双击 **`显卡自检.cmd`**，无需启动游戏。看最后一条 `OFFLINE_ADAPTER_CHECK`，确认 `success` 为 `true`，`adapter` 为目标显卡，只有 AMD 显卡时 `backend` 应为 `DirectML`。自检使用合成图案和随包模型，检查图像复制和文字识别。
3. 自检通过后启动游戏，让整个 Dash 面板保持可见。双击 **`点我启动.exe`**，选择专精并导入完整的 `/simc`。建议先打几分钟单体木桩。首次识别可能超过一秒，稳定后观察提示是否持续刷新。切换目标后检查旧状态是否消失，再试一次重新定位。

若自检失败或推荐停止刷新，请在[问题反馈](https://github.com/muttsf/RyoGeese/issues)中附显卡型号、驱动版本、专精、发生时间和自检结果。上传前请检查日志，避免公开个人角色资料。

## 已验证的范围

本机为 Windows 11 和 NVIDIA RTX 5080。已在这台机器上通过 DirectML 读取八个专精的离线样本，并与 CUDA 对照。Radeon 的游戏窗口采集、驱动差异、混合显卡选择、游戏帧率和长时间稳定性仍待实测。此前的复仇湮灭者已通过单目标木桩测试，痛苦和毁灭术士仍待游戏内实测。

## 实现与构建

DirectML 路径用 Windows Graphics Capture 和 Direct3D 11 采集窗口。定位后只将面板区域复制到本机内存，按纹理行距逐行读取。处理器执行定位、预处理和解码，[ONNX Runtime DirectML](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html) 在选定显卡上执行文字识别。程序按所选 DXGI 设备序号初始化 DirectML，采用顺序执行并关闭内存模式优化。仍按 500 毫秒间隔采样，无法确认的读数保留为未知。

将 `Microsoft.ML.OnnxRuntime.DirectML 1.23.0` 中 `runtimes/win-x64/native/` 下的两份 DLL 和 `Microsoft.AI.DirectML 1.15.4` 中的 `bin/x64-win/DirectML.dll` 放入依赖目录的 `runtime/directml/`。按[构建说明](BUILDING_PORTABLE.txt)将两包根目录的许可文件和第三方声明放到 `runtime/directml/notices/`。[DEPENDENCIES.json](DEPENDENCIES.json) 统一记录所有运行库和读取器文件的 SHA-256。默认打包命令同时包含两个后端和显卡自检。详见[构建记录](BUILD_RECORD.txt)。

## English

[Back to the user guide](README.md#english)

**AMD Radeon compatibility is theoretical pending tests on AMD hardware.** The [RyoGeese 0.1.0-beta.9](https://github.com/muttsf/RyoGeese/releases) installer for Windows x64 includes both CUDA and DirectML. The app prefers NVIDIA with CUDA when available and selects DirectML automatically on AMD-only systems. Install the app once.

### How to test

1. On Windows 11 x64, install a DirectX 12 capable Radeon driver and the Microsoft Visual C++ x64 runtime. Install RyoGeese and the game addon separately. Keep Dash 1.52-DHT-dev.28 if you already have it.
2. Double-click **`显卡自检.cmd`** in the installation folder. The game can stay closed. In the final `OFFLINE_ADAPTER_CHECK` line, look for `success` set to `true`, the expected GPU in `adapter` and `DirectML` in `backend` on AMD-only systems. This check tests image transfers and recognition with a synthetic image and the bundled model.
3. After a successful check, start the game and keep the full Dash panel visible. Double-click **`点我启动.exe`**, select your specialization and import your full `/simc` export. Try a single target dummy for a few minutes. The first read may take more than a second. Watch for regular updates after startup, switch targets to check that old values clear, then try locating the panel again.

If the check fails or recommendations stop updating, [report an issue](https://github.com/muttsf/RyoGeese/issues) with the GPU model, driver version, specialization, time and self-test result. Remove any personal information before posting logs.

### Test coverage

Offline samples for eight specializations were read through DirectML and compared with CUDA on Windows 11 with an NVIDIA RTX 5080. Radeon game capture, driver differences, multi-GPU selection, game frame rates and long sessions still need testing. Annihilator Vengeance previously passed a single-target dummy test. Affliction and Destruction still need in-game testing.

### Implementation and build

The DirectML path captures the window through Windows Graphics Capture and Direct3D 11. Once the app locates the panel, it copies just that region into local memory, respecting the texture row pitch. The processor locates the panel, prepares the image and decodes the result. [ONNX Runtime DirectML](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html) runs text recognition on the selected GPU using the DXGI adapter index, sequential execution and disabled memory pattern optimization. The sampling interval remains 500 ms. Unconfirmed readings stay unknown.

Copy the two DLLs from `runtimes/win-x64/native/` in `Microsoft.ML.OnnxRuntime.DirectML 1.23.0` and `bin/x64-win/DirectML.dll` from `Microsoft.AI.DirectML 1.15.4` into `runtime/directml/` under the dependency directory. Follow the [build guide](BUILDING_PORTABLE.txt) to place license files and third-party notices from both package roots in `runtime/directml/notices/`. [DEPENDENCIES.json](DEPENDENCIES.json) records SHA-256 digests for both runtimes and the reader. The default build includes both backends and the graphics self-test. See the [build record](BUILD_RECORD.txt) for details.
