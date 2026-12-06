# 76 秒实操的原始软件证据

[公开播放器](https://yangwei251003.github.io/jlceda-stm32-bringup/) · [现场演示命令](../../tools/review.py)

| 工件 | 可查内容 |
|---|---|
| [events.jsonl](events.jsonl) 与 [review.json](review.json) | 这次从运行时记录的相对时间、命令、输出与收尾统计。review 中含事件文件的 SHA-256。 |
| [old-image-on-B.json](old-image-on-B.json) | 已在 A 板验证的同一 ELF 遇到 B 板要求时，AFIO 反解仍为 PB6/PB7，PB8/9 的 GPIO 模式错误，旧脚被意外占用，共四项失败。 |
| [A-to-B.patch](A-to-B.patch) | I²C 改板只修改重映射及两个 GPIO 宏。 |
| [B-execution.json](B-execution.json) 与 [USART2-execution.json](USART2-execution.json) | 从 ARM 复位向量执行至应用入口后的 23 个对照项、19 次寄存器写入、ELF 和输入页散列。 |

实操按六步执行，一次摄录了从公开工程读取到现场在副本断线的全过程。模型等待段叠加的四行输入取自本次生成的 source.json。软件版本在后续提交中继续演进，模型档案按当前实现重新跑同一组用例。复现命令会生成新的 ELF、原始输入与迁移记录。不同 GCC 版本可产生不同的二进制，核对同次读取的散列和可观察结果。

录像为 1280 × 720、25 fps，带简体中文字幕及微软晓晓服务端合成旁白。动作声来自 [Kenney Interface Sounds](https://kenney.nl/assets/interface-sounds)（CC0）。检查覆盖整段视频音频解码、六段定位、字幕和公开播放器播放。片中软件验证范围到寄存器初始化，实板结果后续单列。
