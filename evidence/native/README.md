# 嘉立创 EDA 专业版独立复核

在 Windows 桌面版 4.1.126 的本地工程模式下，通过配套 CLI 创建独立后台会话。逐一打开 examples 中工程的临时副本，确认工程、原理图和图页身份，等待图页加载和源数据同步。调用 `eda.sch_ManufactureData.getNetlistFile` 导出 Protel 2 网表。关闭本次会话后校验工程索引和源页未变。保存原始导出文本（保留 CRLF 与行尾空格）及 [逐项指纹](report.json)。

| 输入 | 编辑器网络 | 物理端点 | 两种读取结果的差异 |
|---|---:|---:|---:|
| [A](rev-a.net) | 9 | 35 | 0 |
| [B](rev-b.net) | 9 | 35 | 0 |
| [USART2](usart2.net) | 9 | 35 | 0 |
| [争用](conflict.net) | 7 | 33 | 0 |

每个网络按名称比对全部「位号.脚号」，与记录顺序无关。争用例中两组角色共用物理脚，两种工具均能读出同样的接线。**读取一致不代表电路可用**，固件决策仍需拒绝争用。范围限本仓库单页工程及其命名网络，未执行生产可制造性验证。

## 复核

按仓库首页安装后，在根目录执行。第一条无需启动桌面软件，会重新解析四份工程、重算散列，并对照原始导出。第二条故意改掉 CLK 脚号、互换 TX/RX 和制造重复端点，测试检查器能否识别。

```sh
python tools/native_netlist.py --replay evidence/native
python -m unittest discover -s tests -p test_native_netlist.py -v
```

若已安装同版专业版桌面端，启用本地工程目录并能运行 `lceda-pro doctor`，可另行实导。每次选择尚不存在的输出目录。仅使用四份公开样例，在客户端工程路径下创建临时副本，运行结束后清理。无需连接开发板。

```sh
python tools/native_netlist.py --live out/native-fresh
python tools/native_netlist.py --replay out/native-fresh
```

四行末尾应为 `[]`，即无网络差异。其他编辑器版本导出顺序可能变化，应比较解析后的端点集合。CI 只重读存档，不代表 CI 运行了桌面软件。[导出脚本](../../tools/native_export.js) · [读取与比较](../../tools/native_netlist.py)
