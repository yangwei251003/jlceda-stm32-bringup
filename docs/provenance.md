# 开发记录与资产来源

2026-12-06 在赛期内建立新的参赛仓库，由仓库维护者与 Codex 协作开发。沿用 Git 的实际提交时间记录问题、实现及复核结果。

| 赛前参考 | 来源 | 新作中的关系 |
|---|---|---|
| STM32 AI Mentor | [原仓库](https://github.com/yangwei251003/stm32-ai-mentor) | 参考硬件身份、分阶段验收和证据记录的方法 |
| EasyEDA 本地 Bridge 适配器 | [原仓库](https://github.com/yangwei251003/easyeda-local-mcp-adapter) | 参考本地连接经验。比赛的工程输入和运行证据在本仓收集 |
| Active Inspection | [原仓库](https://github.com/yangwei251003/active-inspection) | 参考独立端点表与原生网表交叉核对的方法 |

工程文件格式依据[嘉立创官方 CLI 文档](https://prodocs.lceda.cn/cn/api/guide/cli.html)。STM32 引脚和复用依据 [STM32F103C8 器件资料](https://www.st.com/en/microcontrollers-microprocessors/stm32f103c8.html) 与 [RM0008](https://www.st.com/resource/en/reference_manual/rm0008-stm32f103xx-advanced-armbased-32bit-mcus-stmicroelectronics.pdf)。第三方素材的具体版本和许可随实际接入补录。
