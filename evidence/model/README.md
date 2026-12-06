# 真实模型运行与同版兼容性

两种运行环境使用同一份程序、相同的 4 套原理图、输入提示、可选映射与独立验收。OpenAI 的 gpt-6.2-astra 通过 4/4，阿里 Qwen3-1.7B 在本机通过 3/4。每一例都重新调用实际模型。模型根据真实工程选择接口方案、引用物理脚或报告无解。运行后按同一芯片和接线校验。表内次数包含被要求纠正后再实际调用的次数。

| 工程 | 预期状态与选型 | OpenAI · Codex CLI | Qwen · Ollama 本地运行 |
|---|---|---|---|
| rev-a | ready I2C1_PB6_PB7 USART1_PA9_PA10 | 通过 | 通过（1 次） |
| rev-b | ready I2C1_PB8_PB9 USART1_PA9_PA10 | 通过 | 通过（1 次） |
| conflict | blocked | 通过 | 提案被拒绝（2 次） |
| usart2 | ready I2C1_PB8_PB9 USART2_PA2_PA3 | 通过 | 通过（1 次） |

实现指纹为 b2f10ebb4673f2ec7e11f69f4230c5f349aecd92113a37cfbec66778419a0f4f。程序对实际安装的读取器、芯片数据、固件和模型适配代码计算指纹。每份 JSON 保留模型名、运行环境版本、源页散列、提示、实际回复与验证结论。Qwen 运行时为 Ollama 0.32.15，精确标签 qwen3:1.7b，模型摘要 8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7，已核对 Ollama 公开分发清单。两种厂商按模型发行方标注，Ollama 提供本机推理环境。[Qwen 原厂模型卡](https://huggingface.co/Qwen/Qwen3-1.7B) · [本地模型标签](https://ollama.com/library/qwen3:1.7b)

冲突工程中，本地 1.7B 模型首答发现争用却仍填写了执行配置，第二次提案给出 ready，均被阻断。当前按官网同组完整通过的口径只统计 OpenAI 一家。保留这次未通过的真实原文和纠正记录，供复核。[对应运行记录](qwen3-1.7b/conflict.json)

## 复现

在根目录按 README 安装本项目。OpenAI 方式需已登录 Codex CLI 并有对应模型权限。本机 Qwen 方式需安装 Ollama、启动本机服务并先获取权重。默认地址为 127.0.0.1:11434，可用 BOARDBRINGUP_OLLAMA 指定其他本机服务端口。模型权重由 Ollama 管理，仓库只收录开源程序与测试输入输出。

    python tools/check_models.py --provider codex --model gpt-6.2-astra --out out/openai
    ollama pull qwen3:1.7b
    python tools/check_models.py --provider ollama --model qwen3:1.7b --out out/qwen

每次选用新的输出目录。模型初稿不合格时，工具最多要求纠正一次，把来源页上真实共享的 MCU 脚号和输出约定反馈给模型。校验器保留初稿和拒绝依据，最终不合格的提案会阻断生成。[早期实测失败样本](../development/qwen-conflict-before-feedback.json) · [Qwen 四份最终运行](qwen3-1.7b/) · [带用户保留约束的实测](../revision/)

OpenAI 方式会把选择的接口位号、引脚、网络名与页散列发给模型服务。这里的演示输入均为公开样例。本机 Qwen 在权重就绪后可在本机完成推理。复核 CI 不调用收费接口。历史答复只用于对照，应用执行入口从不读取这些档案作为运行结果。
