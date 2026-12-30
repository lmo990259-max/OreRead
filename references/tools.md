# OreMind 工具手册

服务按参数注册工具，不自动调用其他 MCP 或 Skill。默认 22 个。仅当 read 和 calc 同时启用时，才注册联合复核工具。

## OreBench · 可选的合成核验

显式启用 `--modules bench` 或在模块列表中加入 bench。两个工具均只接受默认数据集名 `synthetic-products-v1`，可以省略参数。前者检查随包输入，后者返回汇总数值。

- `bench_validate` 读取内置 PDF 与合成参考，核对来源摘要、范围与字段。
- `bench_report` 按产品、条件、组分、指标、单位和口径做完整匹配，返回命中数、精确率、召回率和 F1。工具不读取用户提供的答案文件。

独立的本地 Web 入口为 `oremind-web`。通过 `--data` 指定本机资料目录。Web 导入文件会保存在该目录，MCP 不自动获得此目录的权限。

## OreRead · 论文与基础平衡

| 工具 | 用途 |
|---|---|
| `read_paper` | 给出 file、start_page、page_count，按 PDF 物理页读取文本与元数据 |
| `extract_tables` | 定位网格和对齐数值行。页内序号可能不同于论文表号 |
| `extract_reagents` | 查找药剂用量及阶段候选，核对与金属品位同为 g/t 的数字 |
| `extract_experiments` | 查看已关联与未完整关联的产品、条件、工艺及异常 |
| `extract_passages` | 查询图注和正文证据，保留样品、条件及原句 |
| `review_evidence` | 按 file 和 page 获取记录 ID、来源和置信标记。同一页按 next_record 取完再翻页 |
| `batch_process` | 接受明确列出的 1 到 6 份 PDF，保留重复和失败信息 |
| `check_mass_balance` | 核对互斥最终产品干基产率合计 |
| `check_metal_balance` | 按同一元素、作业、品位单位比较计算和原报回收率 |

以上工具使用平铺参数。PDF 仅支持直接文件名，最大 40 MiB、400 页，单次读 1 到 5 页。详见[阅读提纲](reading.md)、[提取规则](extraction.md)、[表格口径](aqueous.md)和[示例](../examples/worked-example.md)。

## 联合复核 · verify_pdf_balance

先用 `review_evidence` 指定文件和物理页。回看原页，选择同一表头、同一条件组、同一元素的完整产品记录。再给出独立给矿品位、来源和作业边界。完整请求可运行[示例程序](../examples/review_balance.py)。

```json
{
  "data": {
    "file": "OreRead-demo.pdf",
    "page": 1,
    "record_ids": ["fc70bc204f6facc9-p0001-r0001", "fc70bc204f6facc9-p0001-r0002"],
    "stage": "synthetic test A",
    "analyte": "Au",
    "feed_grade": {"value": 3, "unit": "g/t", "source": "illustrative feed assay A"},
    "complete": true
  }
}
```

示例 ID 仅对应仓库原始 PDF。服务重读指定页，按文件摘要前缀和记录 ID 定位。不同表格、不同试验组、重复产品行、缺少必要指标或不可靠的数值列会被拒绝。原文未交代回收率口径时只做条件复算并提示。选择不完整时填 `complete=false`，闭合差留空。给矿品位的真实性与产品是否穷尽均须人工核实。

## OreCalc · 专业计算

MCP 参数为 `{"data": 对应工具的输入对象}`。见[完整输入示例](../examples/cases.json)。手工计算的数值对象含 value、unit、source，填入同一 run、stage、analyte。质量可用 mg、g、kg、t，品位可用 %、g/t、mg/kg，百分数按原数输入，例如 10% 填 10。

| 工具 | 用途与适用范围 |
|---|---|
| `metal_balance` | 干基产率乘产品品位再除以给矿品位。对全部互斥产品报告质量和金属闭合差 |
| `residue_leaching` | 比较干浸渣和给料中的目标组分量，需完整回收浸渣 |
| `solution_decrease` | 计算初末浓度与实际体积的乘积差异，不能据此断定阴极回收 |
| `cathode_recovery` | 扣除基底的干沉积物乘纯度，再除以初始目标金属质量 |
| `current_efficiency` | 分段累计电量，对照目标沉积反应的理论质量。需提供电子数和摩尔质量 |
| `specific_energy` | 分段累计槽电压、电流与时长的乘积，按净目标金属质量折算直流电耗 |
| `check_oreread_row` | 复核旧版 oreread.evidence/1 单行选矿数据，保留原值及舍入相容性提示 |

电化学依据见 [IUPAC 法拉第电解定律](https://goldbook.iupac.org/terms/view/09075)、[电流效率](https://goldbook.iupac.org/terms/view/C01458) 及 [NIST 法拉第常数](https://physics.nist.gov/cgi-bin/cuu/Value?f=)。核算范围取决于给定条件。泵、加热、浓度变化中的补液和取样损失等需另行核对。

## OreVision · 已标定图谱

[每个工具的完整 MCP 参数](../examples/vision/calls.json)。使用随附示例时把 --image-root 指向 examples/vision 的绝对路径。坐标原点在原图左上角，向右和向下为正。横轴 start 对应左端，纵轴 start 对应底端。对数轴填写正的真实刻度。

| 工具 | 用途 |
|---|---|
| `digitize_curve` | 以指定 RGB 颜色逐列读数。支持线性、对数及反向坐标 |
| `calibrated_points` | 按输入顺序换算像素点，适合散点或电化学往返扫描 |
| `nyquist_trace` | 用原图明确标注的 Im 或 -Im 换算阻抗虚部。频率留空 |
| `xrd_peaks` | 从线性 2theta_deg 及强度轴查找候选峰，给出峰位和两侧局部落差 |
| `sem_lengths` | 根据同图标尺测量指定端点间投影长度，假定各方向等比例缩放 |

只接受原方向单帧 PNG、JPEG，最多 20 MB、1200 万像素。颜色未命中、同列多个色段或色段过厚时保留空值，不跨断点补线。区间仅估计像素选点及线宽影响，未含实验误差或刻度误标。

## 本地命令

- `oremind doctor` 启动临时 stdio 服务，自检工具清单和合成金属平衡，随后退出。
- `oremind` 打开桌面入口。手动选择论文复核、标注表质检、图谱估读或计算。命令行也可用 `oremind calc metal_balance input.json`，文件只放该工具的单个输入对象。
- `oreread export examples/OreRead-demo.pdf -o outputs` 生成单独的 HTML 和 Excel 复核目录，见[记录说明](records.md)。
- `oreread-mcp`、`orecalc-mcp`、`orevision-mcp` 为独立兼容入口。旧的计算预览脚本保留在 scripts/legacy_calc.py。
- `orevision-viewer` 和 `orecalc-example` 分别提供图谱操作窗口和合成结果导出。可用 `--help` 查看导出参数。
