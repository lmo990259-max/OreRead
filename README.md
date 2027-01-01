<p align="center">
  <img src="docs/Logo.png" width="132" height="132" alt="OreMind crystal logo">
</p>

<h1 align="center">OreMind</h1>

<p align="center">
  <strong>Trace a recovery figure back to the experiment that produced it.</strong><br>
  A local workbench and MCP server for mineral processing research.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> &nbsp;·&nbsp;
  <a href="docs/OreMind-Table7.mp4"><strong>▶ Watch the 18-second demo</strong></a> &nbsp;·&nbsp;
  <a href="#connect-an-mcp-client">MCP setup</a> &nbsp;·&nbsp;
  <a href="#versions-and-repository-history">Version guide</a>
</p>

<p align="center"><code>0.6.0 Beta 5</code> &nbsp; <code>Python 3.11+</code> &nbsp; <code>Local Web · stdio MCP</code> &nbsp; <a href="LICENSE">MIT software</a></p>

A flotation table can put three reagent dosages, two products and two elements under a single header. OreMind keeps those conditions alongside the reported values. Select a test group, check the feed assay against the source, and compare the published recovery with an independent calculation.

[![OreMind showing the original flotation table, the selected 40 g/t test, and the copper recovery calculation](docs/review.png)](docs/OreMind-Table7.mp4)

*Recorded in the 0.4 local workbench. The current interface is in Chinese. [Watch the MP4](docs/OreMind-Table7.mp4) or [open the full-size screenshot](docs/review.png). If your browser downloads the video, open the saved file.*

**Source for the paper data, screenshots and recording** — Table 7, Huxiao Xia et al., [*Minerals* 15, 1213 (2025)](https://doi.org/10.3390/min15111213), © 2025 the authors, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). OreMind crops and highlights the table and adds comparisons and calculations. [Full credit and reproduction notes in Chinese](docs/demo.md).

## One table, two different review decisions

In the **40 g/t ML-8** test, the concentrate yield is **11.47%**. The 40 g/t figure describes collector dosage. OreMind reads the product rows from the PDF. The reviewer supplies the feed grade and its source separately. The recording uses automated browser input for these manual steps.

| Concentrate | Feed grade | Product grade | Reported recovery | Recalculated | Difference |
|:---|---:|---:|---:|---:|---:|
| Copper | 0.29% | 1.83% | 73.17% | 72.38% | −0.79 pp |
| Sulfur | 2.85% | 12.70% | 43.92% | 51.11% | +7.19 pp |

For values on the same dry-mass basis, **recovery (%) = yield (%) × product grade ÷ feed grade**. The difference is recalculated minus reported, in percentage points (pp).

- **Copper** — allowing half a unit in the last displayed decimal place of each input gives a range of 70.93–73.88%. The reported value falls inside it.
- **Sulfur** — the corresponding range is 50.98–51.24%. Check the feed sample, mass basis and process boundary before drawing a conclusion. The discrepancy alone cannot establish an error in the paper.

<details>
<summary><strong>See the sulfur review and reproduce the comparison</strong></summary>

![The same test group with sulfur selected and the rounding check highlighted](docs/sulfur.png)

1. Download the PDF from the [publisher](https://www.mdpi.com/2075-163X/15/11/1213) and import it locally. In the 16-page edition, open physical page 10 and focus on Table 7.
2. Select the 40 g/t group. Check the concentrate and tailings against the highlighted rows. Confirm that they account for all mutually exclusive products only if the experimental boundary supports that assumption.
3. Select Cu and enter `0.29` from the corresponding raw ore row. Record the source and calculate. Repeat for S with `2.85`. Keep trailing zeros when copying printed values.
4. Export the page evidence and the calculation record separately. Preserve the reported values, assumptions and any unresolved discrepancies.

This paper was used during development and is excluded from independent evaluation. The full paper is not distributed here.

</details>

## Ask a question about an experiment

Open **实验问答** (experiment queries) in the 0.5 workbench. Select one to four local papers and ask `Cu concentrate recovery at ML-8 40 g/t`. For this paper, OreKnowledge finds **73.17%** on physical page 10, Table 7. The table does not specify a recovery basis. Asking specifically for overall recovery leaves this row out.

[![OreKnowledge showing the 40 g/t test, the reported copper recovery and a link to its source](docs/knowledge.png)](docs/knowledge.png)

- Combine up to six constraints on the same product record, such as `pH=9; Rougher PAX 20 g/t`. Keep the original units. This syntax example is independent of the pictured paper.
- Use a short Chinese or English question about grade, yield or recovery, or filter by individual fields. Queries search complete product records extracted from tables. For prose, use the separate text search.
- Check centred test groups in supported Chinese three-line tables. OreMind reads grade and recovery columns by component, even when their order differs. A failed closure check leaves the affected group for review. No values are filled in to close a balance.
- On a numbered continuation grid, check both the header page and the data page. Only the header may carry over from a matching grid on the previous page. Each product still needs its own local conditions.
- Inspect every matching row. A single reported value requires one match with a traceable metric, unit and condition. If a page fails to parse, a continuation is unresolved, or a matching row is still pending review, the result shows the available evidence and withholds a single answer. Multiple matches stay separate. Select **定位原表** to check the original page.
- Export the current results page as JSON. From **文献复核**, export a seven-sheet Excel workbook for the entire paper, including reagent evidence and unresolved rows. Repeated mentions can describe the same experiment.

The web app builds a local index on first use. The query parser uses a limited vocabulary and fixed rules. It cannot infer mechanisms or choose the best experiment. [Query examples and review limits in Chinese](docs/knowledge.md).

## Quick start

Use a fresh virtual environment in the repository root. Python 3.12 is a good starting point. The prebuilt web interface is included. The local workflow needs no model key or Node.js.

**Windows · PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\oremind.exe doctor
.\.venv\Scripts\oremind-web.exe
```

**macOS or Linux · shell**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/oremind doctor
.venv/bin/oremind-web
```

The browser opens at `http://127.0.0.1:8765/`. Try the built-in synthetic example first. To review a paper, import a text-based PDF, choose a physical page and compare the extracted rows with the original table. Use **Ctrl+C** in the terminal to stop the service.

On Windows, [Start-OreMind-Web.cmd](Start-OreMind-Web.cmd) reopens the browser workbench after setup. [Start-OreMind.cmd](Start-OreMind.cmd) opens the separate Tk desktop launcher. The optional flags `--port`, `--data` and `--no-browser` apply to `oremind-web`.

## What you can do

| Component | Workflow | MCP tools |
|:---|:---|---:|
| **OreRead** | Inspect text and tables, trace reagent dosages and experimental conditions, and check product records against the page. | 9 |
| **OreCalc** | Check dry-mass and metal balances, leaching, solution depletion, cathode recovery, current efficiency and specific energy. | 7 |
| **OreVision** | Calibrate plots, sample curves and points, inspect Nyquist traces, identify candidate XRD peaks and measure SEM features. | 5 |
| **OreData** | Browse a separate local review journal, inspect revision history and return selected approved versions. Optional, read-only over MCP. | 3 |
| **Record previews** | Re-read selected PDF product rows with read or validate experimental runs with lab. Each bridge requires data. | 2 |
| **OreLab** | Plan a balanced experiment, review level ranges, decompose variation and compare observed treatments against explicit thresholds. Optional. | 4 |
| **OreFlow** | Check steady-state mass and component balances by operation and across the circuit. Predict streams from fixed splits. Optional. | 2 |
| **Circuit and paper review** | Compare mapped outlets with a selected PDF table. Requires read, calc and flow. | 1 |
| **OreElectro** | Review ordered CV or LSV data, integrate current over time and check complex impedance. Optional. | 3 |
| **Figure review** | Reopen a calibrated image, verify its digest and review the selected points. Requires vision and electro. | 1 |
| **Joint review** | Re-read selected PDF records with `verify_pdf_balance` and pass compatible products to OreCalc. Requires both read and calc. | 1 |
| **OreKnowledge** | Search selected PDFs for product records by experimental condition, element, product and recovery basis. Explicit opt-in. | 1 |
| **OreBench** | Validate a bundled synthetic reference and report exact product matches, precision, recall and F1. Explicit opt-in. | 2 |

The **web library** indexes imported documents locally. Search for a literal term, select two to four pages across papers, filter by component and jump back to the evidence. Records keep their original units and recovery basis. The comparison does not pool results or rank experiments.

## How does OreRead handle complex tables?

A flotation table can report two recoveries for one concentrate. When both bases are explicit, OreRead links stage yield to stage recovery and keeps recovery relative to the original ore in a separate field. The workbook adds that column only when needed. Adding the two percentages would count the same metal twice.

Use `review_evidence` to check the printed headers and the original page before using any numbers. A matched footnote can change a grade unit from percent to g/t. A run with measured grade and recovery but no yield can appear as a process observation. It stays outside product balances and the OreData product picker. See the [table review guide](docs/table-review.md) for supported layouts and warning flags.

## Which records are ready to share with a reviewer?

Run `python examples/review_data.py` to try [OreData](docs/data.md) in a temporary journal. It stages two synthetic product rows and nine experimental runs, repeats the import to check for duplicates and tries to export an unreviewed record. That export should fail.

To use your own journal, initialize a private folder with `python -m oremind.data --store ./OreMind-local/review init`. Open the local review menu with `python -m oremind.data --store ./OreMind-local/review --root ./papers menu`. Choose paper (1) and direct PDF selection (4) to inspect a page and select product rows. For structured imports, use [the sample inputs](examples/data.json) as a template. Confirm the source, units and experimental conditions for each record before approval.

With the data module enabled, ask the client to call `data_list` with `{"data":{"origin":"paper","issue":"with_gap"}}` to find rows where the conditions or recovery basis need attention. The count includes each matching row once. Approval preserves these warnings. A correction creates a new pending revision and blocks further export of the earlier version.

## Which flotation trials meet the grade requirement?

In this **synthetic experiment**, increasing collector dosage raises average recovery but lowers concentrate grade. A minimum **mean copper grade of 20%** changes the shortlist.

| PAX dosage | Mean Cu recovery | Mean Cu grade | Decision |
|---|---:|---:|---|
| 10 g/t | 74% | 23% | Retain for higher grade |
| 20 g/t | 82% | 21% | Retain for higher recovery |
| 30 g/t | 84% | 19% | Below the grade threshold |

Run the [OreLab example](examples/review_lab.py) after installation. It starts a temporary stdio session with only the four lab tools enabled.

```shell
python examples/review_lab.py
```

- **`lab_design`** proposes randomized runs for one factor or an L4, L8 or L9 array. Treatment and replicate IDs stay stable when the order is randomized.
- **`lab_range`** checks the assigned conditions and ranks the ranges of level means. It keeps tied levels and factors together.
- **`lab_anova`** averages technical readings within each experimental unit. It withholds F tests without confirmed independent replication and positive pure error. Check residual assumptions, possible interactions and multiple comparisons.
- **`lab_compare`** checks treatment means by default and reports runs outside each limit. Set `"scope": "each_run"` on a criterion to require every independent run to meet it. The final comparison uses the means of eligible treatments.

[Example requests](examples/lab.json) · [Data entry and analysis guide in Chinese](docs/lab.md). The examples use supplied levels and observations. They do not establish operating conditions for a real plant.

## Where did the copper go?

A cleaner can send middlings back to the rougher. In this **synthetic** circuit, the plant receives 100 t/h of fresh feed. The rougher handles 125 t/h because 25 t/h returns from cleaning.

```mermaid
flowchart LR
  F["Fresh feed · 100 t/h"] --> R["Rougher"]
  R -->|"50 t/h"| C["Cleaner"]
  C -->|"25 t/h returned"| R
  R --> T["Tailings · 75 t/h"]
  C --> P["Concentrate · 25 t/h"]
```

The rougher recovers **80%** of its incoming copper and the cleaner recovers **87.5%** of its own. Multiplying them gives 70% of the copper entering the rougher, which includes recycled material. The final concentrate carries 1.05 t/h of copper out of 1.35 t/h in fresh feed. **Overall recovery is 77.78%.**

Run the [OreFlow MCP example](examples/review_flow.py) from the repository root after installation.

```shell
python examples/review_flow.py
```

- **`flow_balance`** checks each operation as well as the external boundary. Change the return to 28 t/h and the external balance still closes. The rougher and cleaner mass gaps become −2.34 and +6.00 percentage points.
- **`flow_solve`** predicts steady streams from explicit solids and component splits. The output is conditional on the given splits. Trapped components and unstable circuits stop the calculation.
- **`flow_verify_pdf`** reopens the named document and checks a user-supplied mapping against one test group. It compares grades, yields and recoveries. The bundled gold example uses a separate synthetic PDF.

[All three example requests](examples/flow.json) · [Circuit definitions and worked calculations in Chinese](docs/flow.md). Use a common time window and dry basis. Check the routes, assay units and experimental scope manually. The examples have not been validated against an independent plant survey.

## Review electrochemical data over MCP

Use the optional `electro` module for ordered numerical samples. The web workbench retains its existing controls. Run a [local example](examples/review_electro.py) from the repository root to exercise all four new tools over stdio.

```shell
python examples/review_electro.py
```

| Tool | What to check |
|:---|:---|
| `electro_sweep` | Review a single CV reversal or one LSV sweep in acquisition order. Interior extrema are candidates. Check the reference and background before interpreting a peak. |
| `electro_charge` | Integrate a continuous current trace on its actual time grid. Inspect the positive, negative and net contributions separately. Density requires a sourced area for total charge. |
| `electro_nyquist` | Check the sign of the imaginary axis, modulus and phase. Missing frequencies stay empty. |
| `electro_review_points` | With vision also enabled, supply an image digest, calibration and ordered clicks from `calibrated_points`. Check that the user-supplied clicks still follow the same trace. |

For example, pass the following **synthetic data** to `electro_charge`. The permitted gap is in seconds. The result is +0.004 C and −0.007 C, giving −0.003 C net. A known break or a gap over the limit withholds the integral.

```json
{"data":{"source":"Synthetic cell B","x_unit":"s","y_unit":"mA","continuous":true,"max_gap_s":3,"points":[[0,-4],[2,-2],[5,4]]}}
```

[All four example requests](examples/electro.json) · [Calibration, units and limitations in Chinese](docs/electro.md). These checks have been exercised on synthetic observations. Experimental accuracy still requires independent instrument data.

## Connect an MCP client

The default stdio server exposes **22 tools**. Create a dedicated input folder called `papers` and place only approved files directly inside it. This example assumes the virtual environment's commands are on the client's PATH and its working directory contains that folder.

```json
{
  "mcpServers": {
    "oremind": {
      "command": "oremind-mcp",
      "args": ["--root", "./papers"]
    }
  }
}
```

If the client starts elsewhere, select the executable in the virtual environment and supply the full path to your approved folder in the client's private configuration. Use `--image-root` for a separate image directory. The web library has its own storage location.

| Server arguments | Available tools |
|:---|:---|
| `--root ./papers` | Default read, calc, vision and joint review |
| `--modules read,calc --root ./papers` | Paper review, calculations and joint review |
| `--modules calc` | Calculations only, no input directory required |
| `--modules bench` | Two synthetic evaluation tools only |
| `--modules read,calc,vision,bench --root ./papers` | The previous 24-tool combination |
| `--modules knowledge --root ./papers` | Only `knowledge_search` |
| `--modules read,calc,vision,bench,knowledge --root ./papers` | Previous 25-tool combination |
| `--modules electro` | Three numeric tools, no file access required |
| `--modules vision,electro --image-root ./examples/vision` | Nine tools including the image bridge |
| `--modules read,calc,vision,knowledge,bench,electro --root ./papers --image-root ./charts` | Previous 29-tool combination |
| `--modules flow` | Two circuit tools with no file access |
| `--modules read,calc,flow --root ./examples` | Paper and circuit review, 20 tools |
| `--modules read,calc,vision,knowledge,electro,flow --root ./papers --image-root ./charts` | Earlier 30-tool configuration |
| `--modules read,calc,vision,knowledge,electro,flow,bench --root ./papers --image-root ./charts` | Earlier 32-tool configuration |
| `--modules lab` | Four experimental design and analysis tools, no file access |
| `--modules read,calc,vision,knowledge,electro,flow,lab --root ./papers --image-root ./charts` | Standard local configuration, 34 tools |
| `--modules read,calc,vision,knowledge,electro,flow,lab,bench --root ./papers --image-root ./charts` | Previous 36-tool configuration |
| `--modules data --data-root ./OreMind-local/review` | Three review tools, requires an initialized journal |
| `--modules read,lab,data --root ./papers --data-root ./OreMind-local/review` | Both preview tools included, 18 tools |
| `--modules read,calc,vision,knowledge,electro,flow,lab,data --root ./papers --image-root ./charts --data-root ./OreMind-local/review` | With review access, 39 tools |
| `--modules read,calc,vision,knowledge,electro,flow,lab,data,bench --root ./papers --image-root ./charts --data-root ./OreMind-local/review` | All nine modules, 41 tools |

To try `knowledge_search` with the bundled synthetic PDF, start the server with `--modules knowledge --root ./examples` and pass this tool input.

```json
{"data":{"files":["OreRead-demo.pdf"],"element":"Au","product":"Concentrate","condition":"A","metric":"grade"}}
```

The MCP tool reads the named files in memory. Single-page `review_evidence` defaults to that page only. When the preceding page is authorized, set `include_previous_header` to `true` for both evidence review and balance verification of a continuation. It does not use the web library's index.

For a first end-to-end request, point the server at `./examples` and try the following.

> Review test A on page 1 of OreRead-demo.pdf. Show the gold product rows and their sources. Use the illustrative feed grade of 3 g/t to recalculate recovery. Treat the two products as exhaustive for this example and flag any unstated recovery basis.

The same workflow is available in the [Python client example](examples/review_balance.py). The standalone commands `oreread-mcp`, `orecalc-mcp` and `orevision-mcp` remain available. Avoid registering overlapping servers in one client.

### Optional agent skills

- [OreRead](SKILL.md) keeps the original root Skill and the `$oreread` invocation for paper review.
- [OreMind](skills/oremind/SKILL.md) provides a separate `$oremind` Skill for coordinated paper, calculation and figure review.

Both require explicit invocation. The web app and MCP server work without either Skill. Keep each Skill's relative references and agent metadata with it.

## Versions and repository history

This integration builds on the existing [OreRead repository](https://github.com/lmo990259-max/OreRead). At the integration baseline, the only remote branch was `main`. Its [commit d064b68](https://github.com/lmo990259-max/OreRead/tree/d064b6876b4fa6cde2c70d54525e87291d318f9b) also carried the [mcp-v0.1.0-beta.1 release tag](https://github.com/lmo990259-max/OreRead/releases/tag/mcp-v0.1.0-beta.1).

| Version | What it identifies |
|:---|:---|
| OreRead MCP `0.1.0b1` | The published seven-tool Python distribution at the baseline tag. |
| OreRead Skill `1.0.0-beta.1` | The root Skill's own version. The original release includes a separate Skill ZIP. |
| OreMind `0.3.0b1` | The earlier combined MCP milestone recorded in the [changelog](CHANGELOG.md). |
| OreMind `0.4.0b1` | The local web workbench and optional OreBench, with OreRead `0.2.0b3`. The video shows this version. |
| OreMind `0.5.0b1` | The first local query workbench adds OreKnowledge and workbook export in the web interface. The `oremind-mcp` distribution includes OreRead `0.2.0b4`, OreCalc and OreVision `0.1.0b1`, and OreBench. |
| OreMind `0.5.0b2` | This milestone bundles OreRead `0.2.0b5`. It checks dosage and stage columns separately and can match several conditions on the same product row. |
| OreMind `0.6.0b1` | Adds the optional OreElectro module and its OreVision bridge. Existing tool names and default registration stay unchanged. |
| OreMind `0.6.0b2` | Adds OreFlow with per-stage and external balances, fixed-split modelling and PDF comparison over MCP. |
| OreMind `0.6.0b3` | Adds OreLab for balanced designs, descriptive ranges, replicated main-effect tests and multi-response comparisons over MCP. |
| OreMind `0.6.0b4` | Adds the optional OreData review journal, stage-aware dose matching refinements and per-run constraints in OreLab. |
| OreMind `0.6.0b5` | Bundles OreRead `0.2.0b6` with additional Chinese and English table layouts, dual recovery evidence and measured run records. No new MCP tool names. |

These component labels do not imply separate Git branches or GitHub releases. When upgrading, use a fresh environment because the old and new distributions both provide `oreread-mcp`. Keep the old environment until you have checked your client configuration.

## Review and privacy

- **Check the source.** Use text-based PDFs up to 40 MiB and 400 pages. Scans, split tables, ambiguous headers and overlapping curves may yield missing or incorrect candidates. Figure readings require manual calibration.
- **Check the experiment.** Confirm the product set, sample, units, feed grade and recovery basis. Treat extracted and calculated values as candidates for human review. No automatic training writes are authorized.
- **Limit journal access.** Only enable data with a trusted client. It can read pending and historical source records, even though export requires current, approved revisions. The local journal has no built-in encryption or account controls. Keep copies private and track previous exports separately after revocation.
- **Protect the library.** The web app stores PDF copies, page text and a SQLite index in `OreMind-local` by default. Keep that directory private. Use the service on a trusted local machine. A connected AI client may transmit returned excerpts to its model provider.
- **Interpret tests narrowly.** OreBench's public fixture covers one synthetic table and two product relationships. Neither those scores nor the walkthrough measure generalization to unseen papers.

## Verification and licensing

With the virtual environment active, run the existing test suite and synthetic example from the project root.

```sh
python -m pip install ".[test]"
python -m unittest discover -s tests -v
python examples/review_balance.py
```

[Calculation inputs](examples/cases.json) · [Figure examples](examples/vision/calls.json) · [Tool reference in Chinese](references/tools.md) · [Roadmap in Chinese](docs/roadmap.md)

Original software is distributed under the [MIT License](LICENSE). The paper excerpts and bundled frontend components retain their [respective licenses and attribution](THIRD_PARTY_NOTICES.md).
