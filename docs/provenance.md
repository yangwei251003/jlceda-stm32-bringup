# 开发记录与资产来源

2026 年 12 月 6 日在赛期内新建本仓库。最早提交先记录使用场景、验收目标和边界，随后公开提交工程读取、模型及固件实作、反证测试、原厂数据复核与演示。GitHub 可查逐次提交的真实时间。[提交历史](https://github.com/yangwei251003/jlceda-stm32-bringup/commits/main/)

| 赛前项目 | 实际复用的经验 | 本仓新做的工作 |
|---|---|---|
| [STM32 AI Mentor](https://github.com/yangwei251003/stm32-ai-mentor) | 器件身份核对、分阶段编译和证据记录 | 新的改板目标、Agent 工作流、真实 EDA 输入、生成器与回归。学习课程和个人学习数据未纳入。 |
| [EasyEDA 本地 Bridge 适配器](https://github.com/yangwei251003/easyeda-local-mcp-adapter) | 了解工程读取与本机连接的边界 | 本作从可公开分发的文件夹工程直接读取数据，普通 CI 可重跑。 |
| [Active Inspection](https://github.com/yangwei251003/active-inspection) | 以独立端点表反向核验 | 新建四份原理图输入、错误固件与断线变体、ARM 初始化寄存器验证器。 |

## 一手依据与来源

- 四份接口工程由本仓 [build_examples.py](../tools/build_examples.py) 生成，含完整原理图、J1/J2/J3、芯片脚号、上拉及示意去耦。用固定提交的 [嘉立创开源构建器](https://github.com/easyeda/easyeda-eprj3-skill/tree/acb1ed3a8c25cd4365cff95198885e46902b054d) 真实写出，各工程分别通过构建器的源规格与落盘线段网表核查。工程用途为固件接口演示，未设计 PCB 或完成制造签核。自动生成的封装名中 L/W 表示图形外框。读取器第三方源码保留 [上游说明与 MIT 许可](../boardbringup/_eda/vendor/NOTICE.md)。
- 嘉立创工程以逻辑时钟记录改线。应用先根据记录种类、标识、ticket 和 client 解析当前有效记录，再交给几何读取器。遇到无法消解的记录或整文档删除会报出输入不足。[官方工程格式](https://github.com/easyeda/easyeda-client-cli/blob/main/easyeda-format.md)
- 芯片身份和外设能力以 [STM32F103C8 官方资料](https://www.st.com/en/microcontrollers-microprocessors/stm32f103c8.html)、[DS5319 引脚定义](https://www.st.com/resource/en/datasheet/stm32f103c8.pdf) 和 [ST 的可机读引脚文件](../boardbringup/_st/NOTICE.md) 为据。ST 文件保留原始字节和 BSD-3-Clause 许可。U1.42/43、45/46、30/31、12/13 均分别与 ST XML 核对。
- AFIO_MAPR、USART1/2 的时钟门控与中断向量、DMA1 发送请求通道、I²C 100 kHz 配置分别查 [RM0008](https://www.st.com/resource/en/reference_manual/rm0008-stm32f103xx-advanced-armbased-32bit-mcus-stmicroelectronics.pdf) 的 GPIO AFIO 重映射、RCC、DMA 请求映射、I²C、USART 章节，以及 [ST CMSIS 器件头文件](https://github.com/STMicroelectronics/cmsis-device-f1/blob/master/Include/stm32f103xb.h) 的 IRQn 和外设基地址。
- 编译由 GNU Arm 工具链完成。执行验证使用 [Unicorn](https://github.com/unicorn-engine/unicorn) 和 [pyelftools](https://github.com/eliben/pyelftools)。仓库代码自带启动文件和教学用驱动，编译器和模拟器以安装依赖提供。发布源码遵循 MIT，第三方文件保留各自许可。

## 独立复核

在嘉立创 EDA 专业版 4.1.126 实际打开四份工程并[导出 Protel 2 网表](../evidence/native/)，与独立读取器逐个比对网络和端点。随后对照[重新请求模型生成的 B 版固件与此前实板镜像](../evidence/continuity/)。网表、固件、实板和用户体验分别记录。

## 重建工程

克隆上述固定提交的嘉立创构建器，运行 `python tools/build_examples.py --sdk 构建器目录 --out 新目录`。构建器会给新建工程分配新 UUID 与时间，重建后比较连接关系和期望脚号。仓内已放入四套工程，普通用户复现无需重建。

[赛事规则与评审](https://oshwhub.com/activities/ai-hardware-tool-ecosystem) · [灵感库](https://oshwhub.com/article/article_lmecuseu)
