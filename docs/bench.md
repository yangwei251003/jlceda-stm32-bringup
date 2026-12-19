# 实板验证与参赛提交

## 第一次用开发板

先拔下所有 USB。只拿主板和下载器，保留原有接线拍照。看清主芯片完整丝印、下载器两排针的接线表和实际插头方向。通过两端标记逐根核对地线、时钟线、数据线及电源。不同下载器的供电脚可能是输出或电压参考，线色也不统一。确认单一供电方式后再上电。下载前先识别目标、确定原程序能否备份并取得覆盖许可。

下面的可选程序适用于 **STM32F103C8T6、LQFP48，PC13 接低电平点亮的板载限流灯**。先核对电路。只使用符合数据手册限制的板载灯，PC13 开漏、2 MHz、灌电流不超过 3 mA，无外接负载。生成器还检查所选原理图页的 U1 第 2 脚，已有网络时拒绝启用该模式。示例只画了接口，灯的连接来自开发板本身。普通构建保持 PC13 和 SysTick 的原有行为。[ST 数据手册第 33 页脚注 5](https://www.st.com/resource/en/datasheet/stm32f103c8.pdf#page=33)

在安装好的环境里运行下列命令可生成三个独立目录。命令只编译、模拟并写入新目录。第二、三条使用的 0x3C 是演示地址，实测时换成已核实的 7 位地址。带地址的版本只在每次启动时自动探测一次。

```sh
boardbringup build examples/rev-a/F103-rev-a.eprj3 --pc13-led --out out/lamp
boardbringup build examples/rev-a/F103-rev-a.eprj3 --pc13-led --probe-address 0x3c --out out/lamp-a
boardbringup migrate examples/rev-a/F103-rev-a.eprj3 examples/rev-b/F103-rev-b.eprj3 --pc13-led --probe-address 0x3c --out out/lamp-b
```

看标有 PC13 的灯。每组灯闪过后会有较长的停顿，从停顿后开始数。只在确认写入并读回对应试用程序后使用此表。

| 每组 | 说明 | 下一步 |
|---|---|---|
| 闪一下 | 只启用了灯，主循环在跑 | 断电后再接模块 |
| 连闪两下 | 指定地址有设备应答 | OLED 此时可以保持黑屏，程序仅检查地址应答 |
| 连闪三下 | 没有确认应答 | 断电检查接线、地址和上拉。可从串口区分 BOOT NACK 和 BOOT BUS ERROR |
| 只见 PWR 或节奏不同 | 还不能判断 | 先核对灯的位置、启动跳帽和固件读回记录 |

以 **已确认支持 3.3 V、信号上拉至 3.3 V** 的四针 I²C 小屏为例，按印字一根根找。每次换线前拔掉所有 USB，模块与主板一起断电。板上的 B6 即 PB6，G 即 GND。小屏标 SCK 时须先确认它是 I²C 时钟线。

| 小屏印字 | A 接线 | B 接线 |
|---|---|---|
| GND | G | 保持 |
| VDD | 3.3 | 保持 |
| SCK 或 SCL | B6 | B8 |
| SDA | B7 | B9 |

可以用同一块板模拟改版。先验证 A 固件配 A 接线，再仅挪两根信号线，保留 A 固件复测，最后换 B 固件复测。每轮用同一个地址，分别记录启动灯、固件读回和串口结果。若上拉随模块一起移走，原来的两脚可能浮空。总线错误和地址未应答要分开记。灯显示的是本次启动时的结果，后续串口查询独立进行。[ST 重映射表](https://www.st.com/resource/en/reference_manual/cd00171190.pdf#page=181)

软件回归在 Unicorn 中执行编译后的二进制，注入时钟节拍、DMA 和 I²C 状态，核对地址、串口消息和每次灯脚切换。实物试用按实际操作人、是否有指导和现场读数单独记录。[软件试验](../tests/test_led_profile.py)

## OLED 实物演示

适用范围为 128×64 SSD1306 兼容屏，单主机、独占 I²C1、有适当上拉。先确认供电、型号和地址。地址应答只能确认总线上有设备。此选项会向指定地址写入显示命令和数据，不能用它试探未知设备。默认模式及上文的 PC13 探测程序都不写入屏幕。显示模式独占 SysTick，和 PC13 模式互斥。

```sh
boardbringup build examples/rev-a/F103-rev-a.eprj3 --oled-ssd1306 0x3c --out out/oled-a
boardbringup migrate examples/rev-a/F103-rev-a.eprj3 examples/rev-b/F103-rev-b.eprj3 --oled-ssd1306 0x3c --out out/oled-b
```

1. 按上表接 A。使用 STM32CubeProgrammer 备份原程序，选择 A 目录里的固件，BIN 起始地址为 `0x08000000`。写入后校验、复位，再观察屏幕。以上两条生成命令本身不接触下载器。
2. 左侧的小机器人会眨眼，右侧计时每秒变化，底部应显示 `PB6 PB7 3C`。引脚来自工程生成的 `board_config.h`。地址来自用户的 7 位参数。计时基于内部时钟，仅用于观察主循环。
3. 断电后改为 B 接线，保留 A 固件记录失配，再刷 B。底部应变为 `PB8 PB9 3C`。A、B 共用应用代码。[查看三阶段实测数据、固件读回指纹和发送缓存](../evidence/hardware/)。
4. 长测时用 `arm-none-eabi-nm -n firmware.elf` 找到本次构建的 `oled_status`。在 SWD 的 Hot Plug 模式读 5 个连续 32 位字，分别为成功帧数、累计失败次数、运行毫秒、最近失败时的 SR1、当前传输阶段。错误后帧数恢复增长说明通信已恢复。显示是否正常需另看实物，SWD 读取的 `sent` 是主板发送缓存。不要把读取外设 SR1/SR2 当作无副作用的监控。

应用启动后把 I²C1 从板级初始 100 kHz 调到 50 kHz，正常只更新变化的列。出错后临时将本工程选中的时钟和数据脚切为开漏，尝试用最多 9 个时钟释放数据线，发出停止条件，恢复引脚复用并重置外设。约半秒后重新初始化并整屏重绘。持续接触不良或供电中断仍需断电排查。这个模式会占用串口轮询时间，串口吞吐请用普通固件验证。

[SSD1306 数据手册，页寻址和电荷泵](https://cdn-shop.adafruit.com/datasheets/SSD1306.pdf) · [NXP I²C 规范，3.1.16 Bus clear](https://www.nxp.com/docs/en/user-guide/UM10204.pdf) · [ST ES096，2.8.4–2.8.5](https://www.st.com/resource/en/errata_sheet/es096-stm32f101x8b-stm32f102x8b-and-stm32f103x8b-mediumdensity-device-limitations-stmicroelectronics.pdf) · [编译后二进制的中途故障注入测试](../tests/test_oled.py)

## 实板验收

1. 根据照片确认完整器件、板卡电压、接口可达性和下载器类型。若非 C8T6/LQFP48，先为实际器件补充 ST 依据、启动与链接配置和回归，再决定是否烧录。
2. 提供该板准确的接线表，用户断电接下载器和模块。使用 3.3 V 逻辑、共地并确认单一电源方案。串口适配器的 RX 接 MCU_TX，TX 接 MCU_RX。I²C 使用适合该板的上拉和已知 7 位地址。下载器是否带虚拟串口以实际型号为准。
3. 用户确认指定目标可以覆盖固件后，Codex 可用识别出的调试工具执行烧录和读回，记录探针、芯片身份、ELF 散列与复位后的串口输出。接线、换线、上电和必要的物理操作由用户完成。
4. UART 按 115200 8N1 使用。复位会主动输出启动消息，输入问号应收到 `F103 READY`。在已确认的从机上发送 `Pxx` 探测指定十六进制地址，记录 ACK 和断开该从机后的 NACK 或相应总线错误。若只有板和下载器，可先验 SWD/启动；串口或 I²C 只在配件支持时记录。
5. 对应复测 A 固件 + A 接线、A 固件 + B 接线、B 固件 + B 接线。保存每次输入、固件散列、接线和原始串口日志。有逻辑分析仪时可再记录引脚、地址、时钟和 ACK 位。换线前先断电。

## 串口启动和连续查询

B 版使用 USART1。先断电，接好支持 3.3 V 逻辑的 USB 转串口模块。模块 RXD 接主板 A9，TXD 接 A10，GND 接 G。保持屏幕接在 B8、B9，转串口模块的电源脚不接主板。保持原有单路主板供电。主板启动后接入 USB 串口，关闭占用该端口的软件。

在 Windows PowerShell 中执行以下示例。请用系统枚举出的实际端口和刚刚读回核对过的镜像，输出文件名需未被使用。

```powershell
.\.venv\Scripts\python -m pip install -e ".[verify,bench]"
.\.venv\Scripts\python -m serial.tools.list_ports -v
.\.venv\Scripts\python tools/bench_serial.py --port COM7 --image out/oled-b/firmware.bin --address 0x3c --expect ACK --wait-boot --rounds 20 --out out/bench/uart-b.json
```

看到 `Listening` 后，在 15 秒内按一次主板复位键或用下载器执行一次软复位。脚本只监听和查询，不会复位或刷写。期望收到启动消息、20 轮 `F103 READY` 与 `ACK`，最后输出 `completed_rounds=20` 和 `passed=true`。若只想立即查一次，省略 `--wait-boot --rounds 20`。

缺少启动消息、超时、收到错误的应答或总线故障时，本次不通过并停止后续轮次。采集器保存本机收到的字节和所选 BIN 指纹，另行核对实际 Flash。分享前检查日志中有无无关输出。参见[本次实测](../evidence/hardware/#b-版串口复测)。

采集器的开发回归包含协议测试和 Linux 伪终端测试。现有视频仅含软件执行。实板演示记录见仓库，公开图片和日志只使用与演示有关、获准公开的内容。

## 本人办理与评审材料

| 时点 | 所需动作 | 产物 |
|---|---|---|
| 报名前 | 本人按活动页手动安装并打开最新版专业版，把官方 CLI 练习提示交给 Agent。Codex 可接着执行和留存输出。当前项目已实际接入 .eprj3。 | 本机 CLI 练习记录 |
| 立项 | 本人用本人嘉立创账号报名，核对身份、作品名称和目标。每人限一次、限一个项目和一个赛道。 | 第 7 方向立项信息、公开仓库、目标验收表 |
| 项目迭代 | Codex 推进代码、反证、模型记录、文档和演示。实际使用者可按 README 独立复现、反馈耗时与卡点；同意公开后附原反馈。 | Git 历史、CI、现场换输入的录像、真实用户反馈 |
| 正式提交 | 用户核对目标达成、仓库和视频可公开访问，填表并最终提交。代码与视频均保留赛事话题。 | 公开仓库、中文 README、目标表、可访问视频、模型与测试证明 |

报名立项与作品提交期为 2026 年 12 月 3 日至 2027 年 2 月 12 日。赛事对报名、入围和获奖作最终决定。[活动流程与参赛须知](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)
