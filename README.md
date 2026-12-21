# Wuthering Waves Rotation Forge

Windows 单轮时间轴编辑器，支持自定义三人阵容、拖拽编排、按键映射、方案导入导出、前台 HID 记录与 Flipper Zero 官方 BadUSB TXT 导出。全程本地处理，不访问游戏进程。默认时序待实测，程序无法判断命中、技能高亮或资源是否充足。

**[下载 Windows x64 免安装版](https://github.com/VulnDreamer/Wuthering-Waves-Rotation-Forge/releases/download/v1.1.0/RotationForge.exe)** · [SHA-256](https://github.com/VulnDreamer/Wuthering-Waves-Rotation-Forge/releases/download/v1.1.0/RotationForge.exe.sha256) · [版本说明](https://github.com/VulnDreamer/Wuthering-Waves-Rotation-Forge/releases/tag/v1.1.0)

![主窗口，选择动作并按毫秒调整时间](reports/desktop.png)

## Windows 快速开始

1. 将 `RotationForge.exe` 放在可写目录并双击。单文件版内置 Python、Tk 和两队参数，不需要安装。当前版本未签名，运行前可用 `Get-FileHash .\RotationForge.exe -Algorithm SHA256` 核对发布页校验值。
2. 从左上角选择方案，或点击「新建」。点表格行或时间轴色块，在右侧调整按压和释放后的等待时间。按 Enter、点击「应用时间」或换行即可保存。星号表示该行时长与原模板不同。
3. 点右上方输入模式按钮可切换键鼠或纯键盘。初次设备测试建议用纯键盘，J、K 分别替代左右键。「增益窗口核对」只比较输入间隔和参考时长。
4. 点击「导出 TXT」或按 Ctrl+E。程序先应用正在编辑的值，再生成带时间戳的独立文件并回读校验。「打开数据目录」可以看到 `exports`、`logs` 和 `settings.json`。默认保存在 EXE 旁的 `RotationForgeData`，目录不可写时改用 `%LOCALAPPDATA%\RotationForgeData`。
5. 点击「HID 输入测试」。保持测试窗口在前台，鼠标留在画布上。按 F8 后再手动确认 Flipper 执行。**在设备上按 Stop 才能停止输出，Esc 只结束记录。** USB 鼠标中止有残留风险，请先阅读下方停止说明。
6. 录制结束后关闭测试窗口，点击「校准最近记录」。也可以点击「导入日志校准」使用以前保存的完整记录。确认预览后点「应用校准」，再次导出 TXT。仅导入或取消不会应用校准结果。

## 自定义阵容和动作

### 建立方案

点击「新建」，输入名称、三个不同的角色名和起手槽位。可以从空白时间轴开始，也可以复制当前方案的动作和映射。新建方案会出现在左上角列表中。「阵容与起手」可再次修改。

在同一组角色间调整槽位时，换人动作跟随角色。假设原来 1 号莉莉、2 号锁暝、3 号心，将心移到 1 号并把莉莉移到 3 号后，原先切心用的 3 会变成 1。用箭头调整顺序时起手角色也会跟随。手动输入姓名后请检查起手槽位。若更换成员，原有换人动作按槽位保留，动作名称和观察说明不会自动改写。

![调整三人槽位和起手](reports/lineup.png)

### 调整动作

- 选中一行后点「添加动作」，新行插入其后。空白方案直接添加第一行。支持点按、长按、组合键、换人、纯等待。编辑已有行可修改动作名称、类型、原始按键、时间和观察条件。
- 按住行拖动到目标位置的绿色插入线后松开。拖到列表边缘可以滚动。也可以使用上移、下移或 Alt+↑、Alt+↓。Delete 删除选中行，Ctrl+Z 撤销。编号随动作保留，实际执行顺序以行位置为准。
- 每次变动都会重算后续的起点和在场角色。移动到另一段时，普通动作属于新位置所在的角色。若产生重复切入当前角色的动作，底部会标出编号。空白、只有等待或存在重复切人的草稿可以保存，修正后才能测试和导出 TXT。
- 自定义单轮可以结束在任意角色。改变模板的动作结构后，原有角色增益窗口不再直接套用。此时可查看出场顺序。角色名称和动作说明由用户提供，程序不会推断游戏机制。

![插入组合键动作](reports/action.png)

### 映射与共享

「按键映射」可为普攻、闪避、技能、换人槽位及方案已经使用的其他按键指定输出。原始键仅映射一次。纯键盘模式随后把鼠标左、右键转成 J、K。表格「实际输入」、记录器和导出的脚本使用相同结果。三个槽位的输出必须互不重复，普通动作不能占用这些键。组合内的多个原始键也不能映射到同一个输出。

![按键映射](reports/mapping.png)

| 用途 | 操作 |
|---|---|
| 保存可编辑方案 | 点击「保存方案」或按 Ctrl+S，保存为 `.wwrf.json`。默认目录为 `RotationForgeData/plans` |
| 导入其他方案 | 点击「导入方案」选择 JSON，校验通过后生成独立副本。重名不会覆盖已有方案 |
| 导出设备文件 | 点击「导出 TXT」或按 Ctrl+E。TXT 只供设备执行，无法完整还原阵容和映射 |
| 清理本机列表 | 「移除方案」只移除选中的自建方案，需确认。已单独保存的文件不受影响 |

程序自动保存本机方案列表。将新版 EXE 放到旧版所在目录即可沿用原数据。识别到 v1.0.0 设置时，第一次写入新版格式前会在数据目录保留 `settings-时间戳.bak`。旧程序不能直接读取新版列表。回退时请先另存新版方案，再使用备份恢复旧设置。

方案文件保存原始按键、映射、输入模式、槽位、起手和动作参数。导入仅解析结构化字段，不读取任意脚本指令。导入后请先检查实际输出和时长，再在独立窗口验证。

## 日志校准

![校准预览，合成样本用于演示按压和间隔变化](reports/calibration.png)

可选本项目同一轮的 `events.csv`、`comparison.csv` 或 `summary.json`。选择摘要会读取同目录原始事件。存在摘要时会核对阵容、输入模式和 TXT 哈希。单独导入 CSV 时无法核实日志来源，请自行确认版本。合成和模拟记录带有单独标识。

| 方式 | 用途 | 计算方法 |
|---|---|---|
| 采用实测节奏 | 复现一轮人工输入的速度 | 按压取松开减去按下，等待取下次按下减去本次松开 |
| 反向补偿误差 | 同一脚本多次测得稳定的设备偏差后微调 | 新值等于两倍原值减去本次实测值，按压和等待分别计算 |

时间取最接近的整数毫秒。首个输入前的等待和最后一次松开后的等待无法从日志分离，保留原值。拒绝错序、漏按、多按、按键未释放、跨动作重叠和越界的样本。原始事件里按住时的重复按下会被忽略。组合键以最后一个键按下至第一个键松开作为共同按压时长，后等从最后一个键松开算起。没有共同按压区间时不应用校准。校准针对按键时序，不能推算角色动作帧或抵消随机卡顿。

## 内置阵容

| 阵容与槽位顺序 | 手动起始角色 | 计划时长 | 交付物 |
|---|---|---:|---|
| 1 莉莉、2 锁暝、3 心 | 莉莉 | 26.800 秒 | [TXT](output/lily.txt) · [时间表](output/lily.md) · [CSV](output/lily.csv) · [修改参数](profiles/lily.csv) |
| 1 爱弥斯、2 达妮娅、3 千咲 | 千咲 | 30.560 秒 | [TXT](output/aemeath.txt) · [时间表](output/aemeath.md) · [CSV](output/aemeath.csv) · [修改参数](profiles/aemeath.csv) |

采用资料中的角色名「锁暝」。两套脚本均在手动确认后执行一轮，最后切回起始角色。第二队的计划包含开头约 4 秒的观察时间。手动确认前的等待不计入总时长。

[角色机制与手法出处](docs/mechanics.md) · [官方固件核对及中止限制](docs/firmware.md) · [测试报告](reports/验收.md) · [文件校验清单](SHA256SUMS)

## 源码运行与构建

运行图形界面可执行 `python -X utf8 desktop.py`。在 Windows x64 上使用 Python 3.13 和 PowerShell 执行 `.\build_windows.ps1`，会在项目的 `.venv` 中安装固定构建依赖、运行单元测试并输出 `dist/RotationForge.exe` 及校验文件。首次构建需要下载依赖。`.\dist\RotationForge.exe --self-test` 在临时目录内用合成事件复验打包结果，短暂打开测试窗口。仅在桌面可用时运行。

图形层见 [desktop.py](desktop.py)、[dialogs.py](dialogs.py) 和 [ui_kit.py](ui_kit.py)，方案结构与导入校验见 [schemes.py](schemes.py) 和 [方案测试](test_schemes.py)，设置和校准见 [studio.py](studio.py)，窗口自检见 [desktop_check.py](desktop_check.py)，回归测试见 [test_studio.py](test_studio.py)。

### 命令行与离线回放

使用 Python 3.10 或更新版本。生成器和模拟器只用标准库。窗口另需 Python 自带的 Tkinter。以下命令在解压后的项目根目录执行，无须管理员权限。`check` 会核对交付文件，`build` 会覆盖同名生成文件。

```powershell
python -X utf8 forge.py check
python -X utf8 forge.py simulate
python -X utf8 forge.py simulate lily --realtime
python -X utf8 -m unittest -v
```

`simulate` 逐行回读选定的 TXT，用虚拟时钟比较输入。`--realtime` 改为按间隔实际等待，按 Ctrl+C 可中止。两种模式都只在进程内部处理事件。程序不向系统发送按键，不启动游戏，也不访问游戏进程、内存、反作弊组件或设备身份设置。

## 先了解停止方式

**外接设备输出要在 Flipper 上停止。** 运行中按设备中键 Stop，已暂停时选 End。Pause 可能继续保持按键。看到 Press to continue 时中键会开始输出。电脑上的 Esc 只结束测试记录，不能中止设备。

官方 1.5.1 的 USB 批量释放对鼠标存在掩码问题。中途停止时可能保留鼠标按下状态。优先使用下面的纯键盘模式。若中断后未收到松开，先断开 USB，确认主机和设备的输入状态已恢复，再进行其他操作。详见[源码与恢复步骤](docs/firmware.md#中止和释放)。

## 使用本地输入测试器

```powershell
python -X utf8 forge.py build --keyboard-only
python -X utf8 forge.py listen lily --keyboard-only
```

1. 不接设备也可用普通键盘试录。窗口获得焦点后按 F8，按下并松开 J，再按 Esc。检查 `logs` 下新生成的目录。每个窗口只接收一轮，下一次请重新执行监听命令。
2. 测试设备时，先在隔离的本机测试环境中关闭其他输入目标。将 `keyboard/lily.txt` 放入 Flipper 存储卡的 `badusb` 目录。纯键盘模式仅将左、右键替换为 J、K。电脑和设备均使用美式英文布局。
3. 用 USB 连接并选定脚本。设备已连接后选 Run，停在 Press to continue。把鼠标放在测试画布中央，保持接收窗口在前台。按电脑 F8 开始记录，然后在设备上确认继续。不要切换应用。
4. 设备正常结束后，窗口会在计划时间已到、按压数量足够、全部松开且静默至少 500 ms 时自动保存。无首个输入超过 60 秒、首个输入后的剩余计划时长超出 5 秒、失焦、最小化、关闭或达到事件上限也会结束记录。若设备仍在输出，先在设备上停止。
5. 键鼠版用 `python -X utf8 forge.py listen lily` 配 `output/lily.txt`。换队时把命令与设备文件中的 `lily` 同时换为 `aemeath`。不要混用不同参数、模式或不同队伍的文件。

![本项目的接收窗口，使用合成事件演示](reports/listener.png)

窗口通过 Tk 记录前台键盘与画布上的鼠标事件。只记录当前计划涉及的按键，忽略其他键。它无法区分物理键盘和外接 HID 的来源。测试时不要同时用其他设备输入。图中条形代表计划按压，光标按首个事件对齐。界面的顺序提示按已按次数推进，最终比对以日志为准。

## 修改时序

`profiles` 是输入，`output` 是生成结果。用 UTF-8 文本编辑器修改配置 CSV，可分别修改每行的 `hold_ms` 和 `wait_ms`。开始时刻由前面各行的按住时长和后等时长累加，纯等待只增加 `wait_ms`。换人行的角色名填目标角色。

```powershell
python -X utf8 forge.py build
python -X utf8 forge.py build lily --set L09.hold_ms=3250 --set L09.wait_ms=360
python -X utf8 forge.py simulate lily --set L09.hold_ms=3250 --set L09.wait_ms=360
python -X utf8 forge.py listen lily --set L09.hold_ms=3250 --set L09.wait_ms=360
```

上例只覆盖本次命令的参数，不改源 CSV。普通输出在 `output`，命令行调参默认在 `tuned`，纯键盘模式默认在 `keyboard`。`--out 目录` 可改路径。校验、回放和监听时需传入与生成时相同的选项。时间表下方会重新核算关键增益的输入间隔。达到参考时长时命令行会告警，实际生效仍需观察。

| kind | input 示例 | 处理方式 |
|---|---|---|
| `tap` | `e` 或 `LEFTCLICK` | 显式按住，等 `hold_ms` 后松开 |
| `hold` | `LEFTCLICK` 或 `e` | 由配置指定长按时间，不预设游戏阈值 |
| `combo` | `SHIFT+w` | 从左到右按下，共同保持，逆序释放 |
| `swap` | `2` | 按指定槽位键并校验目标角色 |
| `wait` | 空 | `hold_ms` 填 0，`wait_ms` 为正数 |

示例组合行可在自定义配置中替换同一角色的普通动作。它仅用于验证组合输入，未加入两队的默认手法。

```csv
L01,莉莉,combo,SHIFT+w,180,240,组合输入实验,待实测
```

动作编号采用一个大写字母加 2–3 位数字且不能重复。允许小写英文字母、数字 0–9（其中 1–3 预留为槽位）、`SHIFT`、`SPACE`、`LEFTCLICK` 和 `RIGHTCLICK`。槽位只用于换人。单轮最多 100 行、180 秒，同时最多保持 5 个键。单键或组合按住 1–10000 ms，释放后等待 0–30000 ms。这些是本项目的验证范围。未提供直接拼接任意指令的接口。

## 看懂日志

每次运行生成带 UTC 时间的目录，`--logs 目录` 可改根目录。`virtual`、`sleep`、`window` 和 `window_synthetic` 分别代表虚拟时钟、本机定时等待、前台窗口和自动化窗口测试。

- `events.csv` 保存每次按下和松开的相对时间，窗口模式从 F8 计时。`summary.json` 的 `armed_utc` 记录本次起点，`script_sha256` 标识比对用的 TXT。
- `comparison.csv` 按动作和按键列出计划时刻、观测时刻、按压时长及偏差。窗口用第一对匹配的按下事件求 `alignment_offset_ms`，按下或松开偏差等于观测时间减去对齐量再减计划时间。正值表示晚，负值表示早。时长偏差等于实际按住时长减计划时长。
- `summary.json` 中的 `missing`、`extra`、`open_keys` 分别表示漏按、多按及未收到松开的键。`anomalies` 保留重复按下和孤立松开。`exact_edge_order` 比较完整的键名与按下、松开顺序，不校验毫秒误差。
- 比对先按同键配对，后按顺序和时间匹配。相邻同键、首个事件丢失或严重错位时可能有多种对应关系，应回看原始事件。窗口无法单独测量设备确认到首个按键的绝对延迟。测量含操作系统排队和 Tk 调度时间。

## 源码

[forge.py](forge.py) 提供命令行，[rotation.py](rotation.py) 读取参数并生成和校验脚本，[measure.py](measure.py) 执行模拟、对齐和导出，[listener.py](listener.py) 接收前台事件。[test_forge.py](test_forge.py) 和 [verify_window.py](verify_window.py) 分别验证核心逻辑与窗口。窗口测试会短暂打开本项目窗口并获取焦点，仅向自身控件发送合成事件。可选截图参数只在 Windows 下使用，需要 Pillow。
