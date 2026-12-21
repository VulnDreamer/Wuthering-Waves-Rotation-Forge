# Flipper Zero 官方固件核对

核对日期为 2026-12-21（UTC）。目标为 [官方 1.5.1](https://github.com/flipperdevices/flipperzero-firmware/releases/tag/1.5.1)，Git 提交 `9e810dc399e027e48ce07751df72168abbb19065`。只针对 USB 和美式英文布局。依据包括[官方 BadUSB 使用说明](https://docs.flipper.net/zero/bad-usb)、[官方指令文档](https://developer.flipper.net/flipperzero/doxygen/badusb_file_format.html)和以下固定版本源码。已做静态核对和独立回读，尚未在实体设备上运行。

## 指令范围

- [BadUsbScriptFormat.md，Script file format、Delay 和 Key hold and release，L9–78](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/documentation/file_formats/BadUsbScriptFormat.md#L9-L78) 允许 TXT、CRLF、毫秒延时及最多同时保持 5 个键。本项目在这个上限中也计入鼠标和修饰键。
- [同一文档，Wait for button press 和 Mouse Commands，L158–192](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/documentation/file_formats/BadUsbScriptFormat.md#L158-L192) 规定等待人工按键，也允许保持鼠标按键。脚本仅含 `REM`、`WAIT_FOR_BUTTON_PRESS`、`HOLD`、`DELAY` 和 `RELEASE`。无字符串输入、设备标识设置、循环、鼠标移动或系统命令。
- [ducky_script_commands.c，ducky_fnc_delay，L12–25](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/applications/main/bad_usb/helpers/ducky_script_commands.c#L12-L25) 要求正延时。等待为 0 时省略整条指令。
- [ducky_fnc_hold 和 ducky_fnc_release，L125–184](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/applications/main/bad_usb/helpers/ducky_script_commands.c#L125-L184) 区分鼠标和键盘。没有保持键时直接 `RELEASE` 会报错。本项目跟踪具体键并逆序释放，禁止只靠末尾的清理指令补救。
- [ducky_script_keycodes.c，ducky_mouse_keys，L106–115](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/applications/main/bad_usb/helpers/ducky_script_keycodes.c#L106-L115) 确认 `LEFTCLICK` 和 `RIGHTCLICK`。[ducky_script.c，ducky_get_keycode，L51–68](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/applications/main/bad_usb/helpers/ducky_script.c#L51-L68) 按布局转换单字符。组合键按顺序逐个按下，设备逐条发送，不能保证同时到达主机。
- 生成文件使用无 BOM 的 ASCII 和 CRLF。人类可读的中文说明留在配套时间表。解析器仅验证本项目的指令子集。它不模拟固件调度、报告传输、硬件断连或实际布局。

## 中止和释放

[bad_usb_view.c，L50–74](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/applications/main/bad_usb/views/bad_usb_view.c#L50-L74) 列出了中键含义。设备已连接后再选 Run，可避免排队到连接时执行。若出现 Will run，先用 Cancel 取消。看到 Press to continue 时尚无按键按下，此时中键会启动，不要用它取消。放弃时用返回键离开脚本。

[ducky_script.c，L501–574](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/applications/main/bad_usb/helpers/ducky_script.c#L501-L574) 的运行分支在 Stop、断开、错误和正常结束时调用 `release_all`。Pause 分支没有调用它。已暂停时用 End，参见[同文件 L575–590](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/applications/main/bad_usb/helpers/ducky_script.c#L575-L590)。

**USB 鼠标中途停止有残留风险。** [bad_usb_hid.c，L60–80](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/applications/main/bad_usb/helpers/bad_usb_hid.c#L60-L80) 的批量释放路径传给鼠标的掩码是 0。[furi_hal_usb_hid.c，L314–338](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/targets/f7/furi_hal/furi_hal_usb_hid.c#L314-L338) 清零键盘报告，对鼠标则仅清除掩码指定的按键位。掩码为 0 时已按下的位会保留。这是源码层面的判断，主机最终状态待实机验证。

1. 先用 `--keyboard-only` 生成无鼠标的实验版本。确认接收窗口能识别实际键后再测试鼠标。
2. 运行中需要中止时，在 Flipper 选择 Stop。测试器继续保持前台，检查最后一组松开事件。停止记录后查看 `open_keys`。
3. 若仍有按键按住或设备无响应，断开 USB，保持独立测试环境，确认主机已复位。必要时在断开状态下重启设备，并在空白接收窗口重新检查按下与松开。异常未消除时不要切入其他应用或继续回放。
4. Esc、失焦、退出窗口和超时只控制本地记录。电脑端没有设备控制通道。记录未闭合时保留空白的释放时间，不虚构松开事件。

## 文件指纹

下表是从官方标签读取的原始文件 SHA-256，路径均相对 `flipperdevices/flipperzero-firmware`。

| 路径 | SHA-256 |
|---|---|
| `documentation/file_formats/BadUsbScriptFormat.md` | `9b76be5c683a84dc7ccfb9cd3950c2861863a6942adfe39712145ea54641a513` |
| `applications/main/bad_usb/helpers/ducky_script_commands.c` | `3e03076359a0168d845e6c875a443ea4cfd37fa89f01199597f4d579fe480dca` |
| `applications/main/bad_usb/helpers/ducky_script_keycodes.c` | `664a97320a9be52e77b275e992eb4bdf4bd932279a3d7ecfd653ccf1877febaa` |
| `applications/main/bad_usb/helpers/ducky_script.c` | `652272ab29bdba38c634bf39e2579b9496b03ee2a2a3cd6aedbce4f333e7e61a` |
| `applications/main/bad_usb/views/bad_usb_view.c` | `1d06834cb8885fa40a833358ba4158477d699a281ba4eaf072ac33865936d5f7` |
| `applications/main/bad_usb/helpers/bad_usb_hid.c` | `e81fcf155455cadc4bb7d52a0691c8060d6a500691a56f0230945bcb2f7a7756` |
| `targets/f7/furi_hal/furi_hal_usb_hid.c` | `7fcd7be558e4403386a557d4578be54670880841c5424bcf3544c06644100621` |
