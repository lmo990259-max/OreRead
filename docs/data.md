# OreData · 从候选记录到人工复核

适合想逐项核对论文产品表或自己做的独立试验、保留修改历史、只导出指定已审版本的研究者。论文和自主试验分开检索。复核库与 Web 文献库独立，默认 MCP 配置不读取复核库。

## 先试一次

在装好本项目的环境中，从源码根目录运行以下命令。

```sh
python examples/review_data.py
```

程序在临时目录读入 2 行合成论文数据和 9 次试验，重复导入相同试验后没有新增记录。原表金品位 48.00 g/t 折合 0.0048%，与药剂用量分开。示例会实际尝试导出待审版本，预期被拒绝。关闭时清理临时库。加 `--json` 可检查原始内容。

## 在本机管理记录

```sh
python -m oremind.data --store ./OreMind-local/review init
python -m oremind.data --store ./OreMind-local/review --root ./examples menu
```

1. 选「论文」再按 4，可直接挑选目录中的 PDF，输入物理页码。续表可选读取前一页表头。核对每行的产品、组分、品位、产率、回收率及条件，用逗号分隔要暂存的序号。回车可取消。无法识别的行请在原文或 Web 工作台逐项核对。若有现成参数，论文和自主试验也可选「从 JSON 暂存」。可用 [data.json](../examples/data.json) 练习，按来源选择对应的半份。这里使用单独的练习目录，实际使用时请替换两个目录，避免混入合成数据。
2. 核对首条、总数和修订提示，键入 `ADD` 仅暂存。相同记录跳过。有修改时保留历史，新版本回到待审，旧版本立即停止导出。
3. 选「查询和复核」。论文可按缺少条件、口径不明、同时缺两项或任一缺项筛选。逐行核对论文原页、表头、产品、组分、单位、条件和回收率口径。自主试验应核对编号、对照条件及技术重复。
4. 在本机交互终端选择通过或排除，填写审核人代号和依据，输入 `YES` 才会生效。已通过的版本可撤销，排除或撤销的版本可重新送审，生成新的待审版本。
5. 选「导出已通过版本」。选择同一来源、同页中的记录序号，用英文逗号分隔。结果以新的 JSON 文件保存在复核目录。导出时仍保留原文、单位、质量提示和版本号。撤销不会收回已导出的副本。

### 如何准备自己的 JSON

Beta 5 预览会保留可识别的条件单位、双口径回收率、单位脚注和作业原行。升级后相同文件若出现新增字段，应先预览，再确认是否暂存为新版本。请重新查阅原页及记录编号。参考[复杂表格复核](table-review.md)。

- 论文需要 `file`、`sha256`、PDF 物理页码 `page` 和该页的 `record_ids` 数组。先用 OreRead 的 `review_evidence` 核对原表，再提交 1 至 30 个完整产品行编号。跨页表如需前页表头，两步都启用 `include_previous_header`。程序重读授权目录中的文件，核对摘要和行号。更改 PDF 后需重新取证，会产生新的来源。
- 试验需要 `plan`、`runs`、`responses`。每个独立单元一条，保留选定指标的原始读数和单位。同一单元的技术重复先取均值。更换计划、随机种子或对照条件时使用新课题编号。修订同一试验时请带齐需保留的指标。
- 本机导入也接受 [OreLab](lab.md) 的单次 `lab_range`、`lab_anova`、`lab_compare` 参数或结构化结果。导入结果时只重新验证其中的原始请求，忽略程序给出的结论。

### 命令行示例

```sh
python -m oremind.data --store ./OreMind-local/review --root ./examples stage paper examples/data.json
python -m oremind.data --store ./OreMind-local/review stage lab examples/data.json
python -m oremind.data --store ./OreMind-local/review list lab
python -m oremind.data --store ./OreMind-local/review show lab ID
python -m oremind.data --store ./OreMind-local/review review lab ID 1
python -m oremind.data --store ./OreMind-local/review export lab selection.json reviewed.json
```

用列表中的完整编号替换 `ID`，将 1 换成当前版本号。选择文件的格式为 `{"完整编号":1}`。修订时给 `stage` 加 `--expected previous.json`，用同样的格式列出预期被替换的旧版本。编号对应的版本已经变化时需重新核对。导出不覆盖同名文件。

## MCP 只读接口

先初始化专用目录。只需查阅时启用 `--modules data --data-root ./OreMind-local/review`。如还要预览两类来源，可使用以下组合。

```sh
oremind-mcp --modules read,lab,data --root ./examples --data-root ./OreMind-local/review
```

| 工具 | 输入及结果 |
|---|---|
| `data_from_pdf` | 同时启用 read。把示例参数的 paper 部分放入 data，返回候选行和缺项数，不暂存 |
| `data_from_lab` | 同时启用 lab。将 lab 部分放入 data，返回试验记录和技术重复统计，不暂存 |
| `data_list` | 指定 origin，可按 state、term、issue 过滤。每页 1 至 50 条，offset 从 0 开始 |
| `data_history` | 指定 origin、完整 id，每页最多 5 个版本，从最新开始。隐藏审核人和理由 |
| `data_export` | 指定 origin 和 selection 映射，一次 1 至 20 条。只返回当前已通过版本的 JSON，任一不合格则整批拒绝，不写文件 |

例如，找出还未复核且缺少条件或口径的论文行。

```json
{"data":{"origin":"paper","state":"pending","issue":"with_gap","limit":10}}
```

`quality` 统计全部筛选结果，翻页不改变统计。论文筛选支持 `missing_condition`、`unknown_basis`、`both` 和 `with_gap`。前两项可能重叠，后两项分别表示交集和并集。自主试验可筛选 `technical_mean`。没有这些提示也需核对原始记录，审核通过不会补齐缺失信息。

## 保密与适用范围

复核库面向可信的本机单人环境。SQLite 文件没有额外加密、身份认证或双人签核。请保护数据库、导出文件和备份。MCP 可以读取待审记录和历史原文，连接的客户端可能会把内容交给其模型服务商。未经许可不要启用数据模块或上传资料。审核仅用于本地科研复核，不授予公开或训练权限。所有结果保留 `training_allowed=false`。
