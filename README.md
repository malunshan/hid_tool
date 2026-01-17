# HID 工具

基于 Python 的简单 HID 读写脚本（使用 hidapi）。

## 安装

```bash
pip install hidapi PySide6
```

> 仅命令行使用可只安装 `hidapi`，图形界面需要额外安装 `PySide6`。

## 图形界面（Qt）

```bash
python qt_hid_tool.py
```

功能：
- 刷新并选择 HID 设备后点击 Connect 连接。
- 可选填写 Report ID（留空则不前置）。
- Payload 支持 Hex（默认，允许空格和 `0x` 前缀）或 UTF-8 文本两种模式。
- Send 按钮写入；Read once 按钮按指定 Report length 和 Timeout 读一次。
- 日志区域显示发送/读取/超时信息。

提示：若设备要求报告 ID，请在 Report ID 中填入（如需要 0 也要写 0）。

## 用法

列出设备：

```bash
python hid_tool.py list
```

读取数据（示例：指定 VID/PID，读取 8 字节，重复 10 次）：

```bash
python hid_tool.py --vid 0x1234 --pid 0x5678 read --report-length 8 --count 10 --timeout 1000
```

写入数据（示例：发送十六进制字符串，报告 ID=0）：

```bash
python hid_tool.py --vid 0x1234 --pid 0x5678 write --report-id 0 --data "00ffa1"
```

通过设备路径打开（绕过 VID/PID）：

```bash
python hid_tool.py --path "\\\\?\\hid#vid_1234&pid_5678..." read --report-length 64
```

参数说明：
- `--vid` / `--pid`：设备 VID/PID（支持十六进制或十进制）。
- `--path`：设备路径，若提供则忽略 VID/PID。
- `--serial`：可选序列号过滤。
- `--nonblocking`：非阻塞模式（读将立即返回，可能得到空数据）。
- `read` 子命令：`--report-length` 报告长度，`--timeout` 超时（毫秒），`--count` 次数，`--interval` 间隔（秒）。
- `write` 子命令：`--data` 十六进制字符串，`--file` 从文件发送，`--report-id` 可选报告 ID 前缀。

提示：某些设备要求报告 ID，即使为 0 也需要在首字节填入 0；如果写入失败，可尝试设置 `--report-id 0` 并调整负载长度为报告长度。
