# 嘉立创 EDA · STM32 改板固件适配助手

#嘉立创EDA AI生态热身赛

面向在硬件改版后接手固件的嵌入式工程师。给定嘉立创专业版工程和需要保留的接口，Agent 查找 STM32 实际接到哪根网络，检查引脚复用，生成板级固件修改，并用独立检查验证旧固件会在哪块板上失配。

**AI Agent 赛道，第 7 个参考方向「嵌入式开发 AI 助手」。** 本仓于 2026 年 12 月 6 日启动。首版面向 STM32F103C8T6、LQFP48、I²C1 和 USART1。首个提交记录目标，功能进度以随后的源码、用例和运行记录为准。

## 预定现场演示

1. 初版板用 PB6/PB7。读实际工程，生成并编译固件。
2. 新版板把 I²C1 挪到 PB8/PB9。先复现编译成功但映射错误，再生成修复并验证。
3. 两个外设同时锁在 PB6/PB7。给出冲突端点，保留工作固件。
4. 评委替换工程或篡改重映射设置，用同一入口重新检查。

[目标与评分表](docs/acceptance.md) · [开发与来源](docs/provenance.md) · [赛事官网](https://oshwhub.com/activities/ai-hardware-tool-ecosystem) · [官方灵感库](https://oshwhub.com/article/article_lmecuseu)
