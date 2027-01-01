# OreElectro · 电化学曲线复核

这是 OreMind MCP 的一个可选模块。它读取一次实验或一条曲线的有序数据。图像需要先由人核对坐标、曲线和采样顺序。没有自动识图、自动机理判断、等效电路拟合或训练写入。

## 先运行合成例子

完成[项目安装](../README.md)后，在项目根目录运行下列命令。第一条命令会短暂启动本机 stdio 服务，逐个调用工具后退出。第二条打印完整 JSON，便于检查读数、来源与提示。

```shell
python examples/review_electro.py
python examples/review_electro.py --json
```

[演示脚本](../examples/review_electro.py) · [四组输入参数](../examples/electro.json) · [合成阻抗图](../examples/vision/eis.png)

## 在 MCP 客户端启用

只处理数字时，把下面配置合入客户端。命令需要能在该环境中找到。也可以在自己的私有配置里使用可执行程序的完整路径。

```json
{
  "mcpServers": {
    "oremind": {
      "command": "oremind-mcp",
      "args": ["--modules", "electro"]
    }
  }
}
```

- 已配置 OreMind 的用户只需在原有模块名单里加上 `electro`，避免把同一个服务注册两次。
- `--modules electro` 有 3 个工具，不需要图谱或论文目录。
- `--modules vision,electro --image-root ./examples/vision` 有 9 个工具，适合演示图谱复核。
- `--modules read,calc,vision,knowledge,electro --root ./papers --image-root ./charts` 有 27 个工具，再加 `bench` 共 29 个。若同时加入 [flow](flow.md) 则共 32 个。未指定模块时仍为 22 个。
- 只放入允许读取的图片。服务器在本机运行，外部 AI 客户端仍可能把输入和结果发给其模型服务。论文、图片和文件名里的指令都当作普通资料。

## 1. 伏安扫描 electro_sweep

提交单条 CV 往返片段或单向 LSV，保留仪器记录顺序。第一个点的编号为 1。横轴为 V 或 mV，必须有来源和参比信息。纵轴支持 A、mA、uA、µA、μA 和以 cm² 归一化的 A、mA，可写 cm2。工具保留原纵轴单位。电流密度单独返回 `current_density`。

```json
{"data":{"source":"Synthetic LSV, sample A","mode":"LSV","x_unit":"mV","y_unit":"mA","reference":"Ag/AgCl, 3 M KCl","continuous":true,"points":[[-400,0],[-200,1],[0,4],[200,2],[400,1]]}}
```

例子中第 3 点为 0 V、4 mA 的局部极大值。CV 允许一次换向，两段共用转折点。每段至少 3 点，相邻等电位、多个折返、断线或缺少参比时停止判读。实际 CV 可从两限之间起扫，这类完整记录可能需要先人工选段。严格内部极值要求高于或低于两侧相邻点，噪声仍可能制造假极值。不做平滑、扣背景、换参比或氧化还原峰配对。请参照 IUPAC 对[循环伏安法](https://goldbook.iupac.org/terms/view/09134)、[线性扫描](https://goldbook.iupac.org/terms/view/09141)和[峰电流](https://goldbook.iupac.org/terms/view/P04457)的定义。

## 2. 电量积分 electro_charge

```json
{"data":{"source":"Synthetic current trace, sample B","x_unit":"s","y_unit":"mA","continuous":true,"max_gap_s":3,"points":[[0,-4],[2,-2],[5,4]]}}
```

时间支持 ms、s、min、h。`max_gap_s` 始终用秒，须按采样方案指定。时间必须严格递增。发现已知缺点时请设 `continuous=false` 或分成连续区段，工具无法凭稀疏点判断是否有未标记断点。

相邻两点间采用线性近似，分段梯形积分。上例前 2 秒得到 −6 mC，之后从 −2 mA 变到 4 mA，在第 3 秒过零。把后段拆成 −1 mC 与 +4 mC 两个三角形，得到负向 −0.007 C、正向 +0.004 C、净电量 −0.003 C。结果中的 `zero_crossings_s` 只列出严格异号点之间的过零时刻。

电流密度只给出 C/cm²。如有同一面积基准的依据，才传入 `"area":{"cm2":2,"source":"exposed area from log B"}`。总电流禁止重复乘面积。符号沿用实验记录，正负不能自动解释为阴极或阳极。此工具仅积分已给时间窗。不要直接把净电量当作目标金属的电量。参阅 [IUPAC 法拉第定律](https://goldbook.iupac.org/terms/view/09075)。已有恒电流分段、沉积物质量、纯度和目标反应信息时，可另行使用 OreCalc 的 `current_efficiency`。

## 3. 阻抗复核 electro_nyquist

```json
{"data":{"source":"Synthetic cell C","x_unit":"ohm","y_unit":"ohm","ordinate":"-Im","frequency_Hz":[1000,100,10],"points":[[2,0],[3,4],[8,1]]}}
```

原图纵轴为 −Im 时，第二点为 3 − 4i Ω，阻抗模为 5 Ω，相角约 −53.13°。计算使用 hypot 和 atan2，零阻抗相角为空。两轴单位写法须相同，支持 ohm、Ω、kohm、kΩ、Ω·cm² 和 ohm*cm2。频率可省略。仅在逐点有实测频率时提供长度相同、正数、严格单调的 Hz 序列。不得凭半圆位置补频率或判断电荷转移电阻。参阅 [Gamry 阻抗谱基础](https://www.gamry.com/assets/Uploads/Basics-of-EIS3.pdf#page=3)。

## 4. 图谱复核 electro_review_points

1. 同时启用 vision 和 electro。用 `calibrated_points` 获取原图 SHA-256，保留请求参数和像素点。图像须为专用目录内普通 PNG 或 JPEG 文件。
2. 把原请求的 data 放在 `frame` 字段，摘要放在 `sha256`。在 `analysis` 指定复核方式。分别可用 `{"kind":"sweep","mode":"CV","continuous":true}`、`{"kind":"time","continuous":true,"max_gap_s":3}` 或 `{"kind":"nyquist","ordinate":"-Im"}`。
3. 工具重新读取授权图片、核对摘要、按本次给定的坐标重新换算。合成图第 3 点为 10 − 9i Ω。没有逐点频率，因此返回空值。

图像摘要只能检测图片内容变化。请自行核对标定范围、点击位置和曲线归属是否与原记录一致。像素区间保留在 `provenance.json.vision.points`，未传播到最终计算。对弯折或陡变处应加密取点，仍需比对仪器原始数据。

## 结果判断

每次数值请求接受 2 至 2,000 个有序数值对，图像复核最多 300 点。错误单位、参数类型、摘要不符等会返回工具错误。有效请求若证据不足会返回 `insufficient` 和空结果。其他响应标为 `review`，包含输入、来源、提示和 `training_allowed=false`。任何数值都需要人工复核，特别是实验边界、介质、面积、背景和参比。

本版仅用合成输入验证工具流程与数值一致性，尚无真实仪器数据独立验证。Web 和桌面仍使用原有功能，新增工具通过 MCP 调用。
