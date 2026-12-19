# 参赛表与演示材料

**作品名称**　嘉立创 EDA · STM32 改板固件适配助手

**申报类别**　AI Agent 赛道，第 7 方向「嵌入式开发 AI 助手」

**作品形式**　Codex Agent Skill，配套开源 CLI 与可独立复现的测试工程

**目标用户**　拿到改版原理图后，需要快速判断旧固件能否继续使用的嵌入式工程师

## 可填写的作品简介

输入两版嘉立创 EDA 工程，助手从原理图连线中恢复 MCU 与接口的物理端点，结合 ST 原厂引脚数据判断 I²C 与串口的复用。模型提出改版方案，独立验证器核对，随后生成板级补丁、编译 Cortex-M3 固件并从复位执行初始化。示例覆盖保持串口的 I²C 改脚、换串口后 APB/DMA/IRQ 联动，以及同脚争用。现场可替换工程、断开一根线，或拿编译成功的旧固件复核。首版限定 STM32F103C8T6、LQFP48 与复位 8 MHz 配置。

## 当前实测范围

OpenAI gpt-6.2-astra 首答 4/4，最终 4/4。阿里 Qwen3-1.7B 在本机首答 2/4，最终 4/4。每例至多纠正一次。以[四份公开工程的同版运行](../evidence/model/)为据。嘉立创专业版 4.1.126 原生网表共 34 个网络和 138 个物理端点，逐项比对零差异。[带串口约束的真实模型迁移](../evidence/continuity/)重编得到的 B 版固件与先前实板读回镜像摘要一致。[实板三段对照](../evidence/hardware/)已复现旧固件在改线后发送失败、B 版恢复显示的过程。B 版复位后，电脑收到了开机消息。连续 20 轮串口查询均收到主板就绪回复和 OLED 地址应答。本人在指导下完成换线和目视确认，独立第三方反馈待补。

## 随表链接

| 材料 | 链接 |
|---|---|
| 公开代码、安装、运行、预期结果、话题 | [GitHub 仓库](https://github.com/yangwei251003/jlceda-stm32-bringup) |
| 权重、核心目标、现状与缺口 | [目标验收表](https://github.com/yangwei251003/jlceda-stm32-bringup/blob/main/docs/acceptance.md) |
| 实板数据、串口逐轮收发和模型纠正 | [实测回放](https://yangwei251003.github.io/jlceda-stm32-bringup/bench.html) |
| 公开演示视频 | [网页播放器](https://yangwei251003.github.io/jlceda-stm32-bringup/) |
| 模型、输入输出和软件证据 | [原始记录](https://github.com/yangwei251003/jlceda-stm32-bringup/tree/main/evidence) |
| 可审查的持续开发与测试 | [提交历史](https://github.com/yangwei251003/jlceda-stm32-bringup/commits/main/) · [CI 结果](https://github.com/yangwei251003/jlceda-stm32-bringup/actions/workflows/reproduce.yml) |

**视频简介**　#嘉立创EDA AI生态热身赛　同一份固件换板后还能工作吗？从实际工程接线复现失配，再由模型修复。末段现场断开原理图线端，复核异常定位。当前录像验证了软件与 ARM 初始化，实板通信证据另见仓库 evidence/hardware。

本人办理报名、核对公开材料与最终提交。项目运行和验收状态以提交时所选的 Git 版本为准。硬件照片、其他用户反馈和社区数据以实际取得的结果填写。[实板步骤与分工](bench.md)
