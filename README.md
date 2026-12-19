# 嘉立创 EDA · STM32 改板固件适配助手

#嘉立创EDA AI生态热身赛

改版前后，STM32 固件也许都能编译，但总线会出现在不同的管脚。给助手两版嘉立创 EDA 专业版工程，它沿原理图查到 MCU 物理脚号，核对 ST 原厂复用表，生成新的板级配置和固件。把旧固件放到新版接线下复核，即可看到失配的具体引脚。

**AI Agent 赛道，第 7 方向「嵌入式开发 AI 助手」。** 初版支持 STM32F103C8T6、LQFP48、复位后的 8 MHz HSI、I²C1 和 USART1/2。在当前范例里，传感器和调试口分别接 J1 和 J2。工程副本可以改线，可以换位号，也可以换输入目录。读图、求解和生成均不依赖示例名。

[查看实板与模型交互回放](https://yangwei251003.github.io/jlceda-stm32-bringup/bench.html) · [播放 76 秒实操](https://yangwei251003.github.io/jlceda-stm32-bringup/) · [立项目标与评分](docs/acceptance.md) · [真实模型记录](evidence/model/) · [公开 CI](https://github.com/yangwei251003/jlceda-stm32-bringup/actions/workflows/reproduce.yml) · [实板验证安排](docs/bench.md) · [独立试用任务卡](docs/tryout.md)

[![从新版原理图生成板级改动后，ARM 初始化通过 23 项检查](docs/media/poster.jpg)](https://yangwei251003.github.io/jlceda-stm32-bringup/)

**第一次接开发板？** 可以先留空外设，用板载 PC13 灯确认启动，再接四线 I²C 模块。可选试用程序用闪灯次数报告上电时的应答。先核对板型、指示灯电路和供电，构建命令只生成文件。[从断电检查开始](docs/bench.md#第一次用开发板)

**[实板对照结果](evidence/hardware/)**　把同一块板的 OLED 从 PB6/7 移到 PB8/9，旧固件成功发送 0 帧，累计失败增至 27 次。刷入 B 版后，计时恢复，在启动后 144 秒时已完成 898 帧，累计失败 0 次。两版应用源码相同。B 版还通过了[串口开机与 20 轮双向查询](evidence/hardware/#b-版串口复测)。

**想直接看画面？** [OLED 实物演示](docs/bench.md#oled-实物演示)可生成带眨眼机器人、计时器和实际引脚名的固件。使用单独的 128×64 SSD1306 兼容屏，显式指定地址。临时通信故障后，固件会尝试释放总线并重绘。

## 评委快速复核

- **先看失配**。打开 [实板记录](https://yangwei251003.github.io/jlceda-stm32-bringup/bench.html)，在“只换线”和“更新固件”间切换。解压包可直接打开 `docs/bench.html`，拖动采样条或自选串口轮次。页面读取存档，不会连接实物。
- **再查输入**。安装后执行 `python tools/native_netlist.py --replay evidence/native`，重读四份工程和嘉立创专业版独立导出的网表，逐项核对 34 个网络、138 个端点。支持[重新导出](evidence/native/)。
- **核对固件**。模型在锁定 UART 引脚后重新编译的 OLED 固件与 B 版原板读回的 3,167 字节镜像摘要一致。[实测记录和复验命令](evidence/continuity/)
- **自行出题**。无需硬件或编译器，有 Python 和 Node.js 即可按[试用任务卡](docs/tryout.md)运行 `python tools/tryout.py --out out/trial-01`。可改变目标工程或锁定条件，先记录预期再运行。

## 安装

需要 Python 3.10 或以上、Node.js 18 或以上，编译需要 `arm-none-eabi-gcc` 和 `arm-none-eabi-objcopy` 在 PATH 中。Windows 可使用 STM32CubeCLT 随附的 GNU 工具，或安装 Arm GNU Toolchain 的 AArch32 bare-metal 版本。Ubuntu 安装 `gcc-arm-none-eabi binutils-arm-none-eabi`。依赖安装完成后，确定性验证可离线运行。[ST 工具链](https://www.st.com/en/development-tools/stm32cubeclt.html) · [Arm 工具链](https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads)

Windows PowerShell，在任意可写目录执行

```powershell
git clone https://github.com/yangwei251003/jlceda-stm32-bringup.git
cd jlceda-stm32-bringup
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[verify]"
.\.venv\Scripts\python tools\review.py --out out\review-1
```

Linux 或 macOS，在克隆目录执行

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[verify]'
python tools/review.py --out out/review-1
```

输出目录须为新路径，复测可换成 `out/review-2`。一键复现会编译三份 ARM 固件，执行冲突反例和现场断线，用 `review.json` 汇总；`events.jsonl` 按顺序保存真实命令与结果。加 `--step` 可以逐步演示，加 `--model 模型标识` 会在改板环节发起一次新模型请求。演示和测试都不会连接下载器。

## 四个可独立运行的案例

以下使用 `boardbringup` 命令。Windows 未激活虚拟环境时，使用 `.\.venv\Scripts\boardbringup.exe` 代替命令名。保留每个 .eprj3 同目录下的 sch 子目录，内含真实原理图、符号和线段。

| 场景 | 运行命令 | 判断依据与预期 |
|---|---|---|
| A 板首次生成 | `boardbringup build examples/rev-a/F103-rev-a.eprj3 --out out/A` | J1.1/2 到 U1.42/43，即 PB6/PB7。USART1 用 PA9/PA10。退出 0，产生可链接、可执行验证的 ELF。 |
| B 板只改 I²C | `boardbringup migrate examples/rev-a/F103-rev-a.eprj3 examples/rev-b/F103-rev-b.eprj3 --out out/B` | U1.45/46 为 PB8/PB9。板级头文件中 AFIO 重映射位和两个 I²C 引脚发生变化。应用源码散列相同，23 项执行检查通过。 |
| 双接口争用 | `boardbringup plan examples/conflict/F103-conflict.eprj3` | J1.1 与 J2.1 同占 U1.42，另两脚同占 U1.43。退出 1。对同一输入执行 build 或 migrate 会阻断写出。 |
| 更换串口外设 | `boardbringup migrate examples/rev-a/F103-rev-a.eprj3 examples/usart2/F103-usart2.eprj3 --out out/U` | UART 移到 PA2/PA3，经 APB1、DMA1 通道 7、IRQ 38。固件重新链接并通过寄存器、IRQ 向量和 GPIO 核查。 |

额外反证直接使用 A 板的 ELF

```sh
boardbringup verify examples/rev-b/F103-rev-b.eprj3 out/A/firmware.elf
python -m unittest discover -s tests -v
```

第一条应返回 1，指出 AFIO 的实际 I²C 引脚为 PB6/PB7，新板要求 PB8/PB9。第二条的回归还包括重新编译一个人为改坏的固件、断开真实线端、改变工程中的 MCU 型号和保护已有输出目录。工具的退出码为 0 成功、1 工程约束或固件验证失败、2 输入或工具链不足。

## 使用 Agent Skill 与真实模型

在 Codex 中打开本仓库，新会话可使用项目内的 [stm32-board-bringup Skill](.agents/skills/stm32-board-bringup/SKILL.md)。例如输入「比较 examples 下的 rev-a 和 rev-b，保留传感器和调试口，用旧固件复现故障，再输出补丁和可复验的固件」。模型可以调用 inspect、plan、migrate、verify。

需要留下可独立核查的真实模型提案时，安装并登录 OpenAI Codex CLI，然后执行以下命令。选择当前账号有权使用的模型。若 codex 不在 PATH，可把环境变量 `BOARDBRINGUP_CODEX` 指向其可执行文件。

```sh
boardbringup plan examples/rev-b/F103-rev-b.eprj3 --model gpt-6.2-astra
python tools/check_models.py --model gpt-6.2-astra --out out/model-1
```

第二条对四份工程分别调用实际模型。OpenAI gpt-6.2-astra 首答 4/4，最终 4/4。阿里 Qwen3-1.7B 在本机首答 2/4，最终 4/4。每份工程都提供同样的六种外设组合和三类阻断原因。模型按实际端点选择代号并列出四个脚号，程序根据 ST 器件表及工程连接独立复核。验证不通过时，工具反馈角色和接线差异，最多纠正一次。仍然失败就阻断生成。模型原文、程序生成的中文说明和拒绝依据分开记录。默认离线入口可在无模型账号的 CI 上复核。统计基于本次公开样例实测，重跑时模型可能给出不同回答。[逐案运行记录](evidence/model/)

### 保留用户指定的约束

同一份 USART2 变体在允许换串口时可迁移。若产品要求继续使用 USART1，在 A/B 对比命令加上 `--keep uart-instance`，模型会同时看到旧板接线、新板接线及锁定条件，可行性随之改变。还可锁住 `uart-pins` 或 `i2c-pins`。合法的 B 板改脚继续通过，UART 改成 USART2 的工程则报告是哪项约束阻止写出。[两次带约束的真实模型结果](evidence/revision/)

```sh
boardbringup migrate examples/rev-a/F103-rev-a.eprj3 examples/usart2/F103-usart2.eprj3 --keep uart-instance --model gpt-6.2-astra --out out/locked
```

## 在自己的原理图上使用

例子采用文件夹格式的 .eprj3 和嵌入符号的 .esch2。用 `boardbringup inspect 工程.eprj3` 查找 MCU、连接器和网络。默认端点不同可通过 `--contract` 指定 JSON，例如 `{"mcu":"U4","scl":"J8.3","sda":"J8.4","tx":"J9.1","rx":"J9.2"}`。多页工程用 `--sheet Schematic1/P1` 选择同时包含这些接口和 MCU 的页。更新记录按工程逻辑时钟解析，保留原始来源行。单页之间的跨页追线、镜像元件、整文档删除日志与其他型号需单独核实。

本版的固件迁移针对随仓的裸机 BSP。导出的 board_config.h、migration.patch、ELF、BIN、源数据指纹、编译记录及寄存器检查结果位于输出目录。外部 HAL、RTOS 或不同系统时钟的项目需要适配初始化和重新验证。模拟器执行真实 ARM 指令，外设地址用内存承载，现有报告能说明固件写了哪些寄存器。本次 OLED 实物验证覆盖两种接线及错位对照。已测 B 版串口收发，未测物理总线波形。

工程脚号对照使用 ST 原厂 XML，AFIO、时钟、DMA 和中断设置依据器件手册。原理解算使用嘉立创开源工程库和实际保存的线段。本仓自编代码采用 MIT，第三方代码与数据各自保留许可。[来源与旧资产说明](docs/provenance.md) · [工具与工程格式](https://github.com/easyeda/easyeda-client-cli) · [官方灵感库](https://oshwhub.com/article/article_lmecuseu)
