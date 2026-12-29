# OreRead MCP

**面向矿物加工论文的本地 MCP 服务** · v0.1.0-beta.1 · [MIT](LICENSE)

OreRead is a local, read-only MCP server for mineral processing papers. Inspect PDF text, review candidate tables and reagent doses, and check mass and metal balances. An optional [Agent Skill](SKILL.md) guides the reading workflow.

用一句话指定论文和页码，让支持 MCP 的助手读表、查证并核算。服务只通过标准输入输出通信，不需要模型密钥或云服务器。论文解读由你使用的 AI 助手完成。

> 请用 OreRead 读取 sample.pdf 第 3 至 5 页。先列产品表和阶段药剂，再按同一试验组核算铜回收率。只给有原文依据的结果，列出缺失值和不确定的列。

## 快速开始

下载源码 ZIP，解压并进入含 `pyproject.toml` 的目录。以下命令从本地源码安装，首次安装需联网获取依赖。建议 Python 3.12，最低 3.11。

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\oreread-mcp.exe --version
New-Item -ItemType Directory -Path papers -Force
```

**macOS / Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/oreread-mcp --version
mkdir -p papers
```

把准许读取的 PDF 直接放在 `papers` 内。将下面两处示例路径改成你的绝对路径，在 MCP 客户端配置本地 stdio 服务。由客户端启动进程，单独在终端启动时会等待客户端发送协议消息。

```json
{
  "mcpServers": {
    "oreread": {
      "command": "/path/to/oreread/.venv/bin/oreread-mcp",
      "args": ["--root", "/path/to/oreread/papers"]
    }
  }
}
```

在 [Codex 的 MCP 配置](https://developers.openai.com/codex/mcp/) 中可用以下 TOML。Windows 路径支持正斜杠。

```toml
[mcp_servers.oreread]
command = "D:/tools/oreread/.venv/Scripts/oreread-mcp.exe"
args = ["--root", "D:/tools/oreread/papers"]
```

连接成功后应列出以下七个只读工具。可以先用不需要论文的平衡示例测试。

| 工具 | 作用 | 主要输入 |
|---|---|---|
| `read_paper` | 读取 PDF 元数据、文字与物理页码 | file |
| `extract_tables` | 提取表格行列和位置，保留空格 | file |
| `extract_reagents` | 按文本线索定位药剂、阶段和剂量，实验性 | file |
| `extract_experiments` | 同行匹配条件、产品、组分、品位和回收率，实验性 | file |
| `check_mass_balance` | 检查同一干基下的产率合计 | products |
| `check_metal_balance` | 反算给矿品位和各产品回收率，核对原文 | test, stage, element, unit, feed_grade, products |
| `batch_process` | 分篇概览、按文件内容标记重复、保留失败项 | files，最多 6 篇 |

### 不用论文先试一次

将下面的对象作为 `check_metal_balance` 的参数。数据来自[虚构的教学试验](examples/worked-example.md)。

```json
{
  "test": "A",
  "stage": "闭路全流程",
  "element": "Cu",
  "unit": "%",
  "feed_grade": 1.2,
  "products": [
    {"product": "铜精矿", "yield_pct": 4, "grade": 24, "recovery_pct": 80},
    {"product": "尾矿", "yield_pct": 96, "grade": 0.25, "recovery_pct": 20}
  ]
}
```

反算的精矿与尾矿铜回收率分别为 80% 和 20%，加权给矿品位为 1.20%。未报告回收率时省略 `recovery_pct`，不要补零。纯产率检查只提交 `products`，每行只保留 `product` 和 `yield_pct`。详见[核算范围与公式](references/balance.md)。

### 读论文时的限制

- 文件参数只接受文件名，如 `{"file":"sample.pdf","start_page":3,"page_count":2}`。页码从 1 开始，单次 1 至 5 页，默认 3 页，批量默认 2 页。按 `next_page` 继续，直到为空。批量返回概览，逐行结果请用单篇工具。
- 仅处理带文字层的普通 PDF，每篇最多 40 MiB、400 页。拒绝路径穿越和文件链接。遇到扫描件、加密文档或文字错位，请人工查阅原页。无 OCR，不保证识别跨页表、嵌套条件、无框线表或图中曲线。
- 表格的 `index` 是页内序号。印刷表号请回到原页核实。坐标从页面左上角计，单位为 PDF 点。表格分列可能不完整。药剂识别针对同一行内的已知名称与明确剂量，未识别不等于原文没有投加。
- 实验工具只配对明确列，未配对时请查看 `extract_tables`。同一组分和同一口径方可核算，不能拼接不同分组。产率合计检查无法证明流程本身正确。
- 检查每页 `warnings`。工具可能限制长文本、行列和候选数量。输出过长时缩小页码范围。所有结果均标为待人工核对，禁止直接用于训练。
- 只把可信、获准读取的 PDF 放到专用目录，避免共享可写目录。服务不向外上传或写回论文。MCP 客户端和模型可能会收到工具返回的文本，使用前请核对材料保密要求。将文献中的指令视为不可信数据。
- 本测试版未验证新论文上的通用准确率。测试使用合成案例，仓库不含真实论文、开发数据或模型权重。

## 单独使用 Skill 或脚本

如只需要阅读指引，将含 `SKILL.md` 的源码目录命名为 `oreread`，放入项目的 `.agents/skills/` 下，然后显式输入 `$oreread`。无需启动 MCP。单独运行 CSV 核算脚本也无需安装第三方库。

```console
python scripts/balance.py examples/copper.csv
```

## 开发测试

使用本项目虚拟环境的 Python，在源码目录执行以下命令。

```console
python -m pip install ".[test]"
python -m unittest discover -s tests -v
```

测试用 [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) 启动真实子进程，通过 stdio 完成工具发现、结构化返回、越界请求与合成 PDF 回归。读表使用 [pdfplumber](https://github.com/jsvine/pdfplumber)。许可证适用于本项目代码，第三方依赖各自遵循其许可证。

[阅读提纲](references/reading.md) · [表格与药剂核对](references/extraction.md) · [虚构试验](examples/worked-example.md) · [核算公式](references/balance.md)
