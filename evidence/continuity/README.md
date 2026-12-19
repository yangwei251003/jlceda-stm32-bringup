# 模型重新生成的固件与实板镜像是否一致

在两份公开工程上重新调用 OpenAI 模型，要求保留原 UART 引脚，生成 SSD1306 演示固件。使用 Arm GNU 14.3.1 时，所得 3,167 字节 BIN 的 SHA-256 与先前 B 版烧录读回和串口采集选择的镜像指纹一致。只比较固件有效长度。首次实板操作使用确定性配置，本次重新调用模型和交叉编译，没有再次烧写。

| 环节 | 可以检查的记录 |
|---|---|
| 读取新、旧工程并保留 TX/RX | [首测](model-run.json) · [第五版](model-v5.json) · [第六版](model-v6.json) · [第七版](model-v7.json) · [第八版](model-v8.json) · [第九版](model-v9.json)，六次 build.json、verify.json 和补丁逐字节一致 |
| 生成代码 | [三个变更宏](migration.patch) · [编译参数、应用和镜像摘要](build.json) |
| 从复位执行新 ELF | [ARM 启动检查](verify.json) |
| 与板上读回、串口记录交叉检查 | [原始烧录记录](../hardware/builds.json) · [20 轮收发](../hardware/uart-b.json) |
| 反例 | [改用 USART2 却要求保留 USART1](locked.json)，返回 blocked，未写出固件 |

## 从头复验

按首页安装，使用有权限的 Codex CLI 账号。以下命令实际请求模型，仅发送公开样例的工程要点。第一个命令生成新目录，第二个命令重新执行校验并从硬盘计算当前 BIN 和应用源码散列，最后一个命令预期退出 1。

```sh
boardbringup migrate examples/rev-a/F103-rev-a.eprj3 examples/rev-b/F103-rev-b.eprj3 --keep uart-pins --oled-ssd1306 0x3c --model gpt-6.2-astra --out out/fresh-oled
python tools/check_image.py out/fresh-oled
boardbringup migrate examples/rev-a/F103-rev-a.eprj3 examples/usart2/F103-usart2.eprj3 --keep uart-instance --model gpt-6.2-astra --out out/locked
```

不同编译器或版本可能生成不同机器码。检查器会如实报告镜像不匹配，请分别查看启动验证和编译参数。无模型账号也能运行 `python -m unittest discover -s tests -p test_choices.py -v` 对照存档和故意篡改的指纹。复查存档不计作新推理或新烧录。
