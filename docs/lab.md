# OreLab · 试验设计与数据分析

OreLab 在 OreMind MCP 内按需开启，只接受结构化参数。它不读取私人目录，不执行实验，不写入训练库。所有示例均为合成教学数据，药剂和水平仅用于演示。

## 运行一次完整示例

按[项目说明](../README.md)安装后，在项目根目录运行。第二种方式会在终端打印包含输入和来源的完整 JSON。

```shell
python examples/review_lab.py
python examples/review_lab.py --json
```

[演示脚本](../examples/review_lab.py) · [全部请求参数](../examples/lab.json)

已有 OreMind 配置时，在原来的模块名单中增加 lab。也可单独启用下列配置。

```json
{"mcpServers":{"oremind":{"command":"oremind-mcp","args":["--modules","lab"]}}}
```

只启用 lab 有 4 个工具，无需文件夹。默认组合仍有 22 个。启用 read、calc、vision、knowledge、electro、flow、lab 共 34 个，再启用 bench 共 36 个。

## 1. 用 lab_design 生成试验表

先给出批准的试验水平和固定条件。以下参数生成 3 种用量、每种 3 个独立试验单元的建议执行顺序。

```json
{
  "data": {
    "study": "Synthetic dose B",
    "design": "one_factor",
    "factors": [{"name": "PAX", "unit": "g/t", "levels": [10, 20, 30]}],
    "replicates": 3,
    "seed": 37,
    "controls": "Synthetic ore B, pH 9, same grinding and dry basis."
  }
}
```

| 设计 | 因素和水平 | 每次完整重复的组合数 |
|---|---|---:|
| one_factor | 1 个因素，2 至 16 个水平 | 水平数 |
| L4 | 2 至 3 个因素，各 2 个水平 | 4 |
| L8 | 3 至 7 个因素，各 2 个水平 | 8 |
| L9 | 2 至 4 个因素，各 3 个水平 | 9 |

同一因素的水平需统一用数值或类别。无量纲可填 1。每个组合允许 1 至 32 次独立试验，总次数最多 256。正交表的每两列中，各水平组合出现的次数相同。L8 优先使用三个独立列。L9 前两列为 0、1、2 的全组合，后两列依次为两列之和、第一列加两倍第二列，分别取模 3。行序和列序不必与其他软件的同名表一致。

随机种子 seed 只改变建议执行顺序。T01-R02 表示第一个组合的第二次独立试验。请保留当时生成的表格、种子和条件，切勿按执行顺序猜编号。已有试验只有与该设计及各行条件完全对应时才能使用。

## 2. 把实际结果填回原行

保存上面的 data 作为 plan。在 lab_design 返回的每个 runs 条目上增加 unit_id、source 和 metrics。下列为第一组合的一次试验示例。order、treatment 和 replicate 三项可直接沿用，若省略仍会核对编号和条件。

```json
{
  "study": "Synthetic dose B",
  "id": "T01-R01",
  "unit_id": "B-01",
  "settings": {"PAX": 10},
  "factor_units": {"PAX": "g/t"},
  "source": "Synthetic example B, trial 1",
  "metrics": {
    "Cu recovery": {"unit": "%", "readings": [71, 73]},
    "Cu grade": {"unit": "%", "readings": [24]}
  }
}
```

同一份试样的两次测量 71 和 73 先平均为 72，只算一个试验单元。重新制样、独立完成一次试验才能使用新的 unit_id。程序检查 ID 唯一性，实际独立性仍由研究者核实。缺项应保留 null。缺失选定指标、少行或缺读数时暂停分析。重复编号、条件错配、单位冲突或非法百分数会返回工具错误。

指标 kind 可选 recovery、yield、grade 或 other。回收率和产率用 %，品位支持 %、g/t 或 mg/kg。other 用于其他连续指标，需自行确认物理范围。方向 max 表示越大越好，min 表示越小越好。

## 3. 用 lab_range 看主要变化

提交 plan、runs 及一个 response，参数格式见[示例中的 lab_range](../examples/lab.json)。以每个试验单元的平均读数为一个值，计算每个因素各水平的试验数、和、均值及极差。极差等于最高水平均值减最低水平均值，平局完整保留。

合成 L9 示例中 PAX 的铜回收率极差为 5 个百分点，pH 和时间均为 2，MIBC 为 0。极差描述给定水平跨度内的均值变化。把各列偏好水平拼起来可能得到未做过的组合，应安排确认试验。正交设计存在交互作用与主效应混杂的可能，参见 [NIST 正交设计概述](https://itl.nist.gov/div898/handbook/pri/section5/pri56.htm)。

## 4. 用 lab_anova 分解变异

在上一步参数中加入 independent，只有独立试验单元得到确认才填 true。计算总平方和、主效应平方和、组合内纯误差及剩余处理间变异（失拟项）。分母使用同一组合内独立重复的纯误差均方。未确认独立性、无重复误差自由度或纯误差为零时，返回 insufficient，保留描述性分解，F 与 p_raw 留空。空列不被当作纯误差。

单因素教学组的 9 次试验得出处理平方和 168、纯误差平方和 24，F(2, 6) = 21，原始右尾概率 0.001953125。L9 教学组每个组合只做一次，因此不提供显著性检验。p_raw 低于浮点表示范围时会留空并提示。

使用前请核实试验独立性、误差近似正态和方差齐性。原始 p 值未做多重比较校正。模块不提供事后两两检验，不自动判断某个水平最优。实现与验证参考 [NIST 试验设计术语](https://itl.nist.gov/div898/handbook/pri/section7/pri7.htm)、[F 分布](https://www.itl.nist.gov/div898/handbook/eda/section3/eda3665.htm)、[不完全 Beta 函数](https://dlmf.nist.gov/8.17)及 [SiRstv 数值基准](https://www.itl.nist.gov/div898/strd/anova/SiRstv.html)。

## 5. 用 lab_compare 同时看品位与回收率

提交 plan、runs 和 2 至 8 个 criteria。每个指标指定方向，可设置包含端点的 minimum、maximum。默认先按各组合的均值检查门槛，再保留没有被其他合格方案全面超过的组合。若另一方案所有指标都不差且至少一个更好，则当前方案被支配。工具给出对应编号和未满足的门槛，不自动设权重。

| PAX 用量 | 平均铜回收率 | 平均铜品位 | 铜品位均值至少 20% 时 |
|---|---:|---:|---|
| 10 g/t | 74% | 23% | 保留，品位更高 |
| 20 g/t | 82% | 21% | 保留，回收率更高 |
| 30 g/t | 84% | 19% | 未达到品位门槛 |

保留的方案仅在已测范围内比较，均值达标不保证每个试验单元达标。看重经济性时应另行核对药耗、计价规则及不确定性。

每个指标可单独设置 `"scope":"mean"`（默认）或 `"scope":"each_run"`。例如品位门槛为 20%，三次独立试验分别为 19%、21%、23%，均值 21% 通过，逐次要求则排除这一组。两种设置都会列出 `outside_runs`。同一份样品的技术重复先取均值，不能增加独立试验次数。筛选后的方案仍按组合均值比较。

如需保留原始试验、复核记录和修订历史，可使用 [OreData](data.md) 的本机导入。

## 数据范围

本版只支持单一平衡计划。未建模区组、连续时间效应、交互作用或缺失数据。结果仅供人工复核。客户端如连接外部 AI 服务，提交前应核实实验原始数据与来源信息能否共享。
