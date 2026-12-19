---
name: stm32-board-bringup
description: 从嘉立创 EDA 专业版 .eprj3 原理图追踪 STM32F103C8T6 接口，迁移 I²C 与调试串口的板级固件，定位改板后仍能编译的错误。
---

用户给出一版或两版工程时，先辨认哪块是旧板、哪块是目标板，找到 MCU 位号以及传感器 SCL/SDA、调试口 MCU_TX/MCU_RX 的物理端点。示例接线约定为 U1、J1.1/J1.2、J2.1/J2.2。其他原理图用 JSON 的 mcu、scl、sda、tx、rx 五个字段指定，命令传 `--contract 文件`。多页索引用 `--sheet 原理图/页` 指向承载这些连线的同一页。

先运行 `boardbringup inspect 工程.eprj3`，再运行 `boardbringup plan 工程.eprj3`。依据手册对每个端点核查封装脚号、GPIO 名及网络，考虑 SWD 保留和两接口同时工作。核实模型建议时可用 `--model 模型标识` 获取本次新提案；远程供应商会收到所选接口的位号、GPIO、物理脚、器件、工程页与 ST 数据的散列和保留要求。公开样例适合直接验证。资料不足时报告缺少的页、位号或封装证据，资源冲突时列出两个接口和争用引脚。

确认可行后用 `boardbringup migrate 旧板.eprj3 新板.eprj3 --out 新目录`。只有一版板用 `boardbringup build 工程.eprj3 --out 新目录`。这两个入口支持同一 `--model` 选项。用户明确要求保留原串口实例、UART 引脚或 I²C 引脚时，可将 `--keep uart-instance`、`--keep uart-pins` 或 `--keep i2c-pins` 添加到 migrate。模型接收旧板端点和约束，同一版板在允许换串口与锁定原串口时可能得到不同结论。检查 migration.patch、应用源码散列、ELF 和 verify.json。对旧 ELF 另跑 `boardbringup verify 新板.eprj3 旧板固件.elf`，用失败项解释原固件会失配的位置。实板证据要求有型号、接线和设备实际输出；本工具默认执行到 ARM 固件初始化完成。用户请求接板时单独确定目标和烧录范围。

当前支持 STM32F103C8T6 的 LQFP48 单页工程、8 MHz 复位 HSI、I²C1 和 USART1/2 的已列映射。用户有自定义 HAL 或 RTOS 应用时，以板级补丁和端点表指导集成，在目标工程单独编译验证。

新手接板时先参照 docs/bench.md，按丝印逐端核对，断电换线。确认低电平点亮、有限流的 PC13 板载灯后，build 或 migrate 可加 --pc13-led 单独验证启动，再加 --probe-address 指定单个已核实的 7 位地址。灯每组单闪表示仅验证启动，双闪表示有地址应答，三闪表示未确认应答。上电、烧录及实物观察分步进行，构建或仿真不能替代实测。

若用户重视证据，请列出已校验的四个「连接器端点 → MCU 物理脚 → GPIO」和保留条件。模型选择来自六种外设组合与三类阻断原因。校验失败时保留拒绝原因，最多一次纠正。完整材料不足时停止生成，不能换用演示档案冒充模型输出。本机可指定 `--provider ollama --model qwen3:1.7b`。主办方或用户复验公开样例时，可执行 `python tools/native_netlist.py --replay evidence/native`。仅在实际运行 --live 后标注为当次编辑器导出。B 版 OLED 镜像逐项核验见 evidence/continuity/README.md。
