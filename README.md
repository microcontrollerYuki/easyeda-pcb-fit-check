# PCB 改版装配兼容性检查工具

**#嘉立创EDA AI生态热身赛**

工具生态赛道参赛项目。PCB 改版后，安装孔或板边接口的偏移可能让新版 PCB 无法沿用已经定型的外壳或治具。本工具读取嘉立创 EDA 专业版 `.eprj3` 工程中的 PCB 数据，依据同一装配原点、方向和毫米单位，对照外壳或治具的尺寸及公差进行二维检查。

首版覆盖单块 PCB、顶层朝向 Y 最小板边的 `TYPE-C-31-M-12` 接口和一份固定装配基准。报告给出通过、超差或无法核验的结果，并标明对应孔位、器件位号和偏差量。

## 运行装配检查

准备 Python 3.12，进入仓库根目录执行下面的命令。工具使用 Python 标准库，输出 JSON 报告。

```text
python fit_check.py examples/fit-check-baseline/fit-check-baseline.eprj3 examples/fixture.json
python fit_check.py examples/fit-check-hole-shifted/fit-check-hole-shifted.eprj3 examples/fixture.json
python fit_check.py examples/fit-check-connector-shifted/fit-check-connector-shifted.eprj3 examples/fixture.json
```

| 案例 | 退出码 | 预期结果 |
| --- | --- | --- |
| 基准样板 | `0` | `pass`，安装孔和接口检查均通过 |
| H2 偏移样板 | `1` | `fail`，H2 偏移 0.80 mm，超过 0.20 mm 公差 |
| J1 偏移样板 | `1` | `fail`，J1 右侧越界约 0.47 mm，见 `connector.overhang_mm.right` |

工程或尺寸不足以核验时返回 `incomplete`，退出码为 `2`。

## 样板和装配基准

三个工程都用嘉立创 EDA 专业版 4.1.126 创建并重开复核。板框为 40 × 25 mm，左下角是装配原点，顶视图 X 向右、Y 向上。H1、H2 是以焊盘编号标记的 Ø3.2 mm 独立圆形非金属化孔。J1 使用 `C165948` 的顶层封装。 [立创封装和器件资料](https://jlcpcb.com/partdetail/C165948)

| 样板 | H1 中心（mm） | H2 中心（mm） | J1 锚点（mm） | J1 角度 |
| --- | --- | --- | --- | --- |
| 基准样板 | (5.00, 20.00) | (35.00, 20.00) | (20.00, 3.81) | 0° |
| H2 偏移样板 | (5.00, 20.00) | (35.80, 20.00) | (20.00, 3.81) | 0° |
| J1 偏移样板 | (5.00, 20.00) | (35.00, 20.00) | (21.00, 3.81) | 0° |

上表取 EDA 重开后的读回值，保留两位小数。修改样板时，沿用同一装配原点和孔编号。尺寸表将开口设为 X=15–25 mm，J1 锚点的 Y 坐标设为 3.81 mm，前后允许偏差为 0.20 mm。工具核对接口朝向，把 8.94 mm 宽的外壳投影到 X 轴，并报告哪一侧越界和越界距离。 [尺寸表](examples/fixture.json) · [连接器机械图](https://www.hestore.hu/prod_getfile.php?id=21618#page=2)

## 目标验收表

| 目标 | 验收案例 | 预期结果 | 状态 |
| --- | --- | --- | --- |
| 读取真实工程的孔位与接口 | 在基准样板读回 H1、H2 和 J1 | 关键坐标和 J1 角度与 EDA 读回一致 | 已验证 |
| 检测安装孔偏移 | 将基准样板的一个安装孔移出公差范围 | 报告孔位、实际偏差和允许公差 | 已验证 |
| 检测板边接口错位 | 将基准样板的 J1 向右移动 1 mm | 报告 J1 右侧越界约 0.47 mm | 已验证 |

## 开发计划

按 [参赛周计划](Docs/参赛周计划.md) 推进，目标在 2027 年 1 月 31 日完成可提交版本。 [赛事官网](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)
