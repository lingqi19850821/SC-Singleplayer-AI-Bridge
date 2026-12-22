# SC Singleplayer AI Bridge

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

**v69** · [Known issues](#known-issues) · [已知问题](#known-issues-zh-hans) · [已知問題](#known-issues-zh-hant)

> **Beta for original StarCraft 1.05 x86.** This repository includes the Python API, native bridge source and build and cleanup tools. Supply a host application, any required graphical interface and an AI model. Interfaces and behavior may change.
>
> **Beta 版，适用于原版 StarCraft 1.05 x86。** 仓库提供 Python API、原生桥接源码、构建和卸载工具。接入时请自备宿主程序、所需的图形界面和 AI 模型。接口和行为仍可能变动。
>
> **Beta 版，適用於原版 StarCraft 1.05 x86。** 儲存庫提供 Python API、原生橋接原始碼、建置與卸載工具。串接時請自備宿主程式、所需的圖形介面和 AI 模型。介面和行為仍可能變動。

<a name="english"></a>

## English

**SC Singleplayer AI Bridge** lets an external AI play original *StarCraft* 1.05 single-player missions. Your host connects the game and the model. The agent acts through the game's selection, command card and targeting rules. It receives the current view, its own roster, permitted alerts and information learned during play.

The project author uses [SC Singleplayer AI Bridge Client](https://github.com/lingqi19850821/SC-Singleplayer-AI-Bridge-Client) with this API. You can also build your own client.

```text
StarCraft 1.05 (x86) <--> Native Bridge DLL & Event Collector <--> Python API (Stage5 / ReadyRuntime / AutomaticInformation) <--> Your Host App & AI Agent
```

### Key features

- **Read the battlefield.** `observe_view` reports visible units, their sizes and effects. `own_units` includes your off-screen units. A worker gathering resources or constructing a building reports its work site. Clicks and box selection still use its actual body.
- **Manage production.** Check `larva_count` on each visible own Hatchery, Lair or Hive. Select one larva by mother, use the base's Select Larva button, or select larvae across the screen. Inspect an Egg for the current hatch target and progress. Each SCV reports its own repair state.
- **Learn from the HUD.** Hold a single selection with a stable panel for two seconds. The camera can move. Foreign panels teach visible stats. A normal own card completes capability learning. Temporary cards during burrowing or a power outage preserve learned abilities.
- **Act through the UI.** Select up to 12 units. Tickets bind commands to a session and the relevant controls. Camera moves, selection and orders share a minimum interval of 334 ms. Check the result and the next observation before acting again.
- **Plan construction.** Inspect `build_sites`, check a pending `placement_preview` and render a placement grid with `placement_raster`. A preview can change before the click.
- **Follow changes.** `AutomaticInformation` supplies snapshots and patches. Visible events include confirmed losses, spell graphics and HUD notices. An off-screen damage alert does not identify a hidden attacker. Scarabs have visible positions. Launched Interceptors use a 3×3 screen summary.
- **Keep role notes separate.** `ExperienceStore` keeps each role's episode and optional global notes apart from verified observations. The offline tool is [role_experience_cli.py](tools/role_experience_cli.py).

Read the [full trilingual feature overview](docs/FEATURES.md#english) for details.

### Let an AI help you integrate it

If you are unfamiliar with the setup or host wiring, ask your AI coding assistant to read **[AI_INTEGRATION_GUIDE.md](docs/AI_INTEGRATION_GUIDE.md)** first. That English operational guide is written specifically for AI agents and walks through environment checks, building, host integration, API calls, automatic information delivery, and clean shutdown.

### Requirements and build

Use Windows, 64-bit Python 3.12 and a complete 32-bit x86 TinyCC installation with headers and libraries. The Python API uses the standard library. Supply your own unmodified *StarCraft* 1.05 x86. MOD compatibility is unverified.

Select `StarCraft.exe` from a local drive using an absolute path under 260 characters. Spaces and Chinese folder names are supported. The explicit path takes precedence over `SCAPI_GAME_EXE`. The fallback is `D:/Starcraft/starcraft.exe`. If you move the game, select the executable again. `inspect_game_install(...).version_matches` is advisory.

**Build in the API folder you intend to keep.** The current source builds **v69 / ABI 27**. Some v63 builds share a label but lack newer fields or selection operations. Use the Python files, bridge, loaders and cleanup tools from one revision. Check the host against that revision. These pages describe the source in this checkout.

Replace the placeholder with the full path to `tcc.exe` and run this command from the repository root.

```powershell
python tools/build_native.py --tcc "<ABSOLUTE_PATH_TO_32_BIT_TCC>"
```

The build produces two identical DLL images and a separate loader bound to each DLL's full path.

```text
build/stage5/
  scapi_stage5_v69_selected_path.dll
  stage5_loader_v69_selected_path.exe
  scapi_stage5_v69_next_episode.dll
  stage5_loader_v69_next_episode.exe
```

The build refuses to overwrite a target. For a separate build use `--output-dir`. Default host discovery expects `build/stage5/`. If the host uses `build_episode_candidate` for later missions, keep the x86 compiler available through its `compiler` argument or `SCAPI_TCC`.

Use `--visible-phase-diagnostic` for the optional **v50 / ABI 28** diagnostic build. The verification in `tools/session_native_cleanup.py` covers **v69 / ABI 27** and recognized `v49` and `v51`–`v68` builds. The `v50` diagnostic build is outside its scope.

<a id="known-issues"></a>

### Known issues reported with v68

When used with Client 0.1.0-beta.6, Host can leave the game paused after a mid-mission cutscene. Operator may start a new wait immediately after a threat wakes it. Orders can arrive late or go to the wrong selected group. Interaction gave one unrelated reply, and Tactics can make repeated wait requests when new reports arrive. See the [Client notes and recovery steps](https://github.com/lingqi19850821/SC-Singleplayer-AI-Bridge-Client#known-issues) for the conditions observed during play.

For integrations, check the actual selected members before relying on their type. A successful command submission does not confirm that the intended group arrived. The `nydus_peer` field on an owned Nydus Canal identifies its connected end only.

### API entrypoints & documentation

```python
from scapi import Stage5, SelectionTicket, ButtonTicket, TargetTicket
from scapi.events import EventLog
from scapi.lifecycle import Lifecycle
from scapi.player_runtime import ReadyRuntime
from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
```

1. Have the host verify the game process and install its matching bridge once. If the installation result is unknown, inspect the current session before proceeding. Never load a second copy over a resident bridge.
2. Configure attention while the mailbox is idle and capture is stopped. Start capture and verify its handshake. Attach `Stage5(pid, ...)` with local storage paths. Check for warnings if the watcher that attempts to reset the cursor on game exit cannot start.
3. Follow the startup handshake, deliver context and Tips, then enable actions. Use `ReadyRuntime` for requests and `AutomaticInformation` for ongoing observations. The host handles delivery acknowledgments.
4. On stop, revoke control, drain pending events and verify restoration. Require `fully_withdrawn=True` before reporting a clean shutdown.

- [Trilingual feature overview](docs/FEATURES.md#english) — What the API sees, learns, and controls
- [API integration guide](docs/API.md) — Architecture layers, session handshake, action status codes, and host duties
- [Python interface reference](docs/API_REFERENCE.md) — Module index, constructors, and method signatures
- [AI integration guide](docs/AI_INTEGRATION_GUIDE.md) — End-to-end setup and runtime spec written for AI coding agents
- [Third-party sources and licenses](NOTICE.md) — Attribution and licensing details

### Acknowledgments

- **BWAPI** — upstream StarCraft technical reference, especially terrain/placement and VF4 flag semantics; see [NOTICE.md](NOTICE.md).
- [lingqi19850821](https://github.com/lingqi19850821) provided the concept, requirements, and product direction. The following models wrote all original project code under the developer’s guidance.
  - **GPT-6 Astra and GPT-6.1 Sol** — initial API design, core implementation, and standalone repository extraction.
  - **Gemini 4 Neon and Gemini 4 Carbon** — ongoing architecture stewardship, API feature evolution, and end-to-end engineering.
  - **GPT-6.2 Astra** — contributed to further development and maintenance of the game API and native bridge.
  - **GPT-6.3 Astra** — improved the delivery of game information and updated the API documentation.
  - **DeepSeek V4.1 Flash** — subagent collaboration for source audits, bounded implementation, and documentation.

### License

Project-authored code is licensed under [GNU AGPL-3.0-only](LICENSE). Third-party material retains its original copyright, license, and conditions; see [NOTICE.md](NOTICE.md). This license grants no rights to the *StarCraft* game, assets, or trademarks.

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

---

<a name="simplified-chinese"></a>

## 简体中文

**SC Singleplayer AI Bridge** 让外部 AI 游玩原版《星际争霸》1.05 单人任务。你提供宿主程序，连接游戏和模型。AI 通过游戏的选区、命令卡和目标选择进行操作，依据当前镜头、己方名单、允许获得的提醒和已学知识作判断。

[SC Singleplayer AI Bridge Client](https://github.com/lingqi19850821/SC-Singleplayer-AI-Bridge-Client) 是项目作者自用的客户端。你也可以用这个 API 开发自己的客户端。

```text
StarCraft 1.05 (x86) <--> 原生桥接 DLL 与事件采集器 <--> Python 接口 (Stage5 / ReadyRuntime / AutomaticInformation) <--> 你的宿主程序与 AI
```

### 核心特性

- **观察战场。** `observe_view` 提供屏内可见单位、尺寸和效果。`own_units` 也列出屏外己方单位。工人采集或施工时报告作业地点，点选和框选仍按工人实际所在位置判定。
- **安排生产。** 逐座查看屏内己方 Hatchery、Lair、Hive 的 `larva_count`。可以按母体单选幼虫、用基地的 Select Larva 按钮选一窝，或跨基地选择屏内幼虫。单选蛋可看当前孵化目标和进度。每名 SCV 独立报告维修状态。
- **从面板学习。** 保持单选且面板稳定两秒，期间可以移动镜头。非己方单位可学可见属性，补全能力需要己方常规命令卡。钻地或断电时的临时命令卡不会覆盖已学能力。
- **通过游戏界面操作。** 一次最多选 12 个单位。票据将操作绑定到当前会话和对应控件。移动镜头、选择和下令共用至少 334 毫秒的间隔。先核对回执和后续观察，再决定下一步。
- **规划建筑。** 用 `build_sites` 查选址，用 `placement_preview` 预览待放置的建筑，或用 `placement_raster` 渲染网格。实际点击前，选址条件仍可能变化。
- **接收变化。** `AutomaticInformation` 推送快照和增量，提供可确认的屏内阵亡、法术外观和界面提示。屏外受击警报不会揭示隐藏的攻击者。甲虫弹提供可见位置，出击舰载机按屏幕九宫格汇总。
- **分角色记经验。** `ExperienceStore` 按角色区分本局和可选的跨局笔记，笔记与 API 核实的事实分开保存。离线维护可用 [role_experience_cli.py](tools/role_experience_cli.py)。

更多细节请参阅[三语功能总览](docs/FEATURES.md#simplified-chinese)。

### 让 AI 帮你接入

如果你不熟悉环境配置或宿主开发，可以直接让你的 AI 编程助手先阅读 **[AI_INTEGRATION_GUIDE.md](docs/AI_INTEGRATION_GUIDE.md)**。这是一份专门写给 AI 助手阅读执行的英文实操规范，涵盖了环境检查、编译、注入、宿主接入、接口调用、自动信息投递与安全停机全流程。

### 环境与构建

需要 Windows、64 位 Python 3.12 和带头文件及库的 32 位 x86 TinyCC。Python API 只使用标准库。请自备原版 *StarCraft* 1.05 x86。MOD 兼容性未经确认。

选择本地盘符下的 `StarCraft.exe`，绝对路径短于 260 个字符，可含空格和中文。显式路径优先于 `SCAPI_GAME_EXE`，两者均未指定时使用 `D:/Starcraft/starcraft.exe`。移动游戏后重新选择一次 EXE 即可。`inspect_game_install(...).version_matches` 仅作版本提示。

**在最终使用的 API 目录中编译。** 当前源码构建 **v69 / ABI 27**。部分 v63 构建虽然同名，但可能缺少新字段或选择操作。请使用同一修订的 Python 文件、原生桥、加载器与清理工具，并核对宿主是否适配。本文描述本仓库当前源码。

在仓库根目录执行以下命令，将占位符替换为 `tcc.exe` 的完整路径。

```powershell
python tools/build_native.py --tcc "<ABSOLUTE_PATH_TO_32_BIT_TCC>"
```

编译生成两份内容相同的 DLL，各有一个绑定其完整路径的加载器。

```text
build/stage5/
  scapi_stage5_v69_selected_path.dll
  stage5_loader_v69_selected_path.exe
  scapi_stage5_v69_next_episode.dll
  stage5_loader_v69_next_episode.exe
```

构建工具拒绝覆盖现有目标。另行构建可指定 `--output-dir`，宿主默认在 `build/stage5/` 查找。若宿主通过 `build_episode_candidate` 准备后续关卡，请保留 x86 编译器，通过 `compiler` 参数或 `SCAPI_TCC` 指定。

使用 `--visible-phase-diagnostic` 可编译 **v50 / ABI 28** 诊断版。`tools/session_native_cleanup.py` 的还原核验支持 **v69 / ABI 27** 和已识别的 `v49`、`v51`–`v68` 版本。`v50` 诊断版不在核验范围内。

<a id="known-issues-zh-hans"></a>

### v68 实测已知问题

与 Client 0.1.0-beta.6 配套使用时，Host 可能在关卡中途剧情结束后停在暂停菜单。操作组收到威胁提醒后可能立即再次等待，命令也可能下得太晚或发给误选的队伍。实测还遇到交流组一次无关回复，以及战报密集时战术组反复申请待命。详见 [Client 已知问题和临时恢复办法](https://github.com/lingqi19850821/SC-Singleplayer-AI-Bridge-Client#known-issues-zh-hans)。

接入时，若命令依赖兵种，请先核对实际选中的单位。提交成功无法确认预期队伍已到达。己方坑道的 `nydus_peer` 只标识相连的另一端。

### API 入口与文档导航

```python
from scapi import Stage5, SelectionTicket, ButtonTicket, TargetTicket
from scapi.events import EventLog
from scapi.lifecycle import Lifecycle
from scapi.player_runtime import ReadyRuntime
from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
```

1. 宿主核对游戏进程并安装一次配套原生桥。安装结果不明时先核实当前会话。已有驻留桥时不要重复加载。
2. 在邮箱空闲、采集停止时配置观察时间。启动采集并确认握手成功，再用 `Stage5(pid, ...)` 连接并指定本地存储路径。退出监视器会在游戏进程结束时尝试恢复系统光标，若启动失败会给出警告。
3. 按启动握手流程投递上下文和 Tips，完成后再开放操作。用 `ReadyRuntime` 处理请求，用 `AutomaticInformation` 持续取得观察。宿主负责确认投递。
4. 停止时撤销控制权、收完待处理事件并核查还原结果。确认 `fully_withdrawn=True` 后再报告收尾完成。

- [三语功能总览](docs/FEATURES.md#simplified-chinese) —— 详细介绍 AI 能看到什么、学到什么、怎么操作
- [API 接入说明（英文）](docs/API.md) —— 架构分层、开局握手、返回状态码与宿主职责
- [Python 接口速查手册（英文）](docs/API_REFERENCE.md) —— 模块目录、类构造函数与方法签名
- [AI 助手接入指南（英文）](docs/AI_INTEGRATION_GUIDE.md) —— 专供外部 AI 编程助手阅读执行的端到端规范
- [第三方来源与开源声明（英文）](NOTICE.md) —— 开源协议与第三方参考说明

### 鸣谢

- **BWAPI** —— StarCraft 地形/放置与 VF4 标志语义的上游技术参考；见 [NOTICE.md](NOTICE.md)。
- 概念、需求和产品方向由 [lingqi19850821](https://github.com/lingqi19850821) 提供。全部原始项目代码由以下模型在开发者指导下编写。
  - **GPT-6 Astra、GPT-6.1 Sol** —— 初始 API 设计、核心实现与独立仓库抽取。
  - **Gemini 4 Neon、Gemini 4 Carbon** —— 持续架构指导、API 功能演进与端到端工程。
  - **GPT-6.2 Astra** —— 参与游戏 API 和原生桥的后续开发与维护。
  - **GPT-6.3 Astra** —— 改进游戏信息投递并更新 API 文档。
  - **DeepSeek V4.1 Flash** —— 子代理协作，用于源码审计、有界实现与文档。

### 许可

本项目原创代码采用 [GNU AGPL-3.0-only](LICENSE) 协议开源。第三方材料保留其原有版权、许可证及适用条款，详见 [NOTICE.md](NOTICE.md)。本许可证不授予《StarCraft》游戏本体、美术音频素材或相关商标的任何权利。

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

---

<a name="traditional-chinese"></a>

## 繁體中文

**SC Singleplayer AI Bridge** 讓外部 AI 遊玩原版《星海爭霸》1.05 單人任務。你提供主機端程式，連接遊戲和模型。AI 透過遊戲的選取範圍、指令卡和目標選取進行操作，依據目前畫面、己方名單、可取得的提醒與已學知識作判斷。

[SC Singleplayer AI Bridge Client](https://github.com/lingqi19850821/SC-Singleplayer-AI-Bridge-Client) 是專案作者自用的用戶端。你也可以用這個 API 開發自己的用戶端。

```text
StarCraft 1.05 (x86) <--> 原生橋接 DLL 與事件擷取器 <--> Python 介面 (Stage5 / ReadyRuntime / AutomaticInformation) <--> 你的宿主程式與 AI
```

### 核心特性

- **觀察戰場。** `observe_view` 提供畫面內可見的單位、尺寸和效果。`own_units` 也列出畫面外的己方單位。工人採集或施工時回報作業地點，點選和框選仍依工人的實際位置判定。
- **安排生產。** 逐座查看畫面內己方 Hatchery、Lair、Hive 的 `larva_count`。可依母體單選幼蟲、用基地的 Select Larva 按鈕選取整窩，或跨基地選取畫面內的幼蟲。單選蛋可看目前孵化目標與進度。每名 SCV 各自回報維修狀態。
- **從面板學習。** 維持單選且面板穩定兩秒，期間可以移動鏡頭。非己方單位可學習可見屬性，補全能力需要己方一般指令卡。鑽地或斷電時的臨時指令卡不會覆蓋已學能力。
- **透過遊戲介面操作。** 一次最多選取 12 個單位。票證將操作綁定至目前工作階段與對應控制項。移動鏡頭、選取與下令共用至少 334 毫秒的間隔。先核對回應和後續觀察，再決定下一步。
- **規劃建築。** 用 `build_sites` 查詢選址，用 `placement_preview` 預覽待放置的建築，或用 `placement_raster` 繪製網格。實際點選前，選址條件仍可能變化。
- **接收變化。** `AutomaticInformation` 推送快照和差異更新，提供可確認的畫面內陣亡、法術外觀和介面提示。畫面外受擊警報不會揭露隱藏的攻擊者。甲蟲彈提供可見位置，出擊艦載機依畫面九宮格彙整。
- **分角色記錄經驗。** `ExperienceStore` 依角色區分本局和選用的跨局筆記，筆記與 API 核實的事實分開保存。離線維護可用 [role_experience_cli.py](tools/role_experience_cli.py)。

更多細節請參閱[三語功能總覽](docs/FEATURES.md#traditional-chinese)。

### 讓 AI 幫你串接

如果你不熟悉環境設定或宿主開發，可以直接請你的 AI 程式設計助手先閱讀 **[AI_INTEGRATION_GUIDE.md](docs/AI_INTEGRATION_GUIDE.md)**。這是一份專門寫給 AI 助手閱讀執行的英文實作規範，涵蓋環境檢查、編譯、注入、宿主串接、介面呼叫、自動資訊投遞與安全停機全流程。

### 環境與建置

需要 Windows、64 位元 Python 3.12 及含標頭檔與程式庫的 32 位元 x86 TinyCC。Python API 僅使用標準函式庫。請自備原版 *StarCraft* 1.05 x86。MOD 相容性尚未確認。

選擇本機磁碟機上的 `StarCraft.exe`，絕對路徑須短於 260 個字元，可含空格和中文。明確指定的路徑優先於 `SCAPI_GAME_EXE`，兩者皆未指定時使用 `D:/Starcraft/starcraft.exe`。移動遊戲後再選一次 EXE 即可。`inspect_game_install(...).version_matches` 僅供版本提示。

**在最終使用的 API 目錄中建置。** 目前原始碼建置 **v69 / ABI 27**。部分 v63 版本雖然同名，但可能缺少新欄位或選取操作。請使用同一修訂版的 Python 檔案、原生橋接、載入器和清理工具，並確認主機端程式相容。本文說明此儲存庫目前的原始碼。

在儲存庫根目錄執行以下指令，將預留文字換成 `tcc.exe` 的完整路徑。

```powershell
python tools/build_native.py --tcc "<ABSOLUTE_PATH_TO_32_BIT_TCC>"
```

建置會產生兩份內容相同的 DLL，各有一個綁定其完整路徑的載入器。

```text
build/stage5/
  scapi_stage5_v69_selected_path.dll
  stage5_loader_v69_selected_path.exe
  scapi_stage5_v69_next_episode.dll
  stage5_loader_v69_next_episode.exe
```

建置工具拒絕覆寫現有目標。如需另外建置可指定 `--output-dir`，主機端預設在 `build/stage5/` 尋找。若主機端使用 `build_episode_candidate` 準備後續關卡，請保留 x86 編譯器，透過 `compiler` 參數或 `SCAPI_TCC` 指定。

使用 `--visible-phase-diagnostic` 可建置 **v50 / ABI 28** 診斷版。`tools/session_native_cleanup.py` 的還原驗證支援 **v69 / ABI 27** 和已識別的 `v49`、`v51`–`v68` 版本。`v50` 診斷版不在驗證範圍內。

<a id="known-issues-zh-hant"></a>

### v68 實測已知問題

搭配 Client 0.1.0-beta.6 時，Host 可能在關卡中途劇情結束後停在暫停選單。操作組收到威脅提醒後可能立即再次等待，命令也可能下得太晚或發給誤選的隊伍。實測還遇到交流組一次無關回覆，以及戰報密集時戰術組反覆申請待命。詳見 [Client 已知問題和暫時恢復方式](https://github.com/lingqi19850821/SC-Singleplayer-AI-Bridge-Client#known-issues-zh-hant)。

串接時，若命令取決於兵種，請先核對實際選取的單位。送出成功無法確認預期隊伍已抵達。己方坑道的 `nydus_peer` 只標示相連的另一端。

### API 入口與文件導覽

```python
from scapi import Stage5, SelectionTicket, ButtonTicket, TargetTicket
from scapi.events import EventLog
from scapi.lifecycle import Lifecycle
from scapi.player_runtime import ReadyRuntime
from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
```

1. 主機端核對遊戲處理程序並安裝一次配套原生橋接。安裝結果不明時先確認目前工作階段。已有常駐橋接時請勿重複載入。
2. 在信箱閒置、擷取停止時設定觀察時間。啟動擷取並確認交握成功，再用 `Stage5(pid, ...)` 連線並指定本機儲存路徑。結束監看程式會在遊戲程序結束時嘗試還原系統游標，若啟動失敗會發出警告。
3. 依啟動交握流程傳遞上下文與 Tips，完成後再開放操作。用 `ReadyRuntime` 處理請求，用 `AutomaticInformation` 持續取得觀察。主機端負責確認送達。
4. 停止時撤銷控制權、收完待處理事件並檢查還原結果。確認 `fully_withdrawn=True` 後再回報收尾完成。

- [三語功能總覽](docs/FEATURES.md#traditional-chinese) —— 詳細介紹 AI 能看到什麼、學到什麼、怎麼操作
- [API 串接說明（英文）](docs/API.md) —— 架構分層、開局交握、傳回狀態碼與宿主職責
- [Python 介面速查手冊（英文）](docs/API_REFERENCE.md) —— 模組目錄、類別建構子與方法簽章
- [AI 助手串接指南（英文）](docs/AI_INTEGRATION_GUIDE.md) —— 專供外部 AI 程式設計助手閱讀執行的端對端規範
- [第三方來源與開源聲明（英文）](NOTICE.md) —— 開源授權與第三方參考說明

### 鳴謝

- **BWAPI** —— StarCraft 地形/放置與 VF4 旗標語意的上游技術參考；見 [NOTICE.md](NOTICE.md)。
- 概念、需求和產品方向由 [lingqi19850821](https://github.com/lingqi19850821) 提供。全部原始專案程式碼由以下模型在開發者指導下撰寫。
  - **GPT-6 Astra、GPT-6.1 Sol** —— 初始 API 設計、核心實作與獨立儲存庫抽取。
  - **Gemini 4 Neon、Gemini 4 Carbon** —— 持續架構指導、API 功能演進與端到端工程。
  - **GPT-6.2 Astra** —— 參與遊戲 API 和原生橋的後續開發與維護。
  - **GPT-6.3 Astra** —— 改善遊戲資訊傳遞並更新 API 文件。
  - **DeepSeek V4.1 Flash** —— 子代理協作，用於原始碼審計、有界實作與文件。

### 授權

本專案原創程式碼採用 [GNU AGPL-3.0-only](LICENSE) 授權條款開源。第三方材料保留其原有著作權、授權條款與適用條件，詳見 [NOTICE.md](NOTICE.md)。本授權不授予《StarCraft》遊戲本體、美術音訊素材或相關商標的任何權利。

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)
