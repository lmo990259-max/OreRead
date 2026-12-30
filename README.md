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

<p align="center"><code>0.4.0 Beta 1</code> &nbsp; <code>Python 3.11+</code> &nbsp; <code>Local Web · stdio MCP</code> &nbsp; <a href="LICENSE">MIT software</a></p>

A flotation table can put three reagent dosages, two products and two elements under a single header. OreMind keeps those conditions alongside the reported values. Select a test group, check the feed assay against the source, and compare the published recovery with an independent calculation.

[![OreMind showing the original flotation table, the selected 40 g/t test, and the copper recovery calculation](docs/review.png)](docs/OreMind-Table7.mp4)

*Recorded in the local workbench. The current interface is in Chinese. [Watch the MP4](docs/OreMind-Table7.mp4) or [open the full-size screenshot](docs/review.png). If your browser downloads the video, open the saved file.*

**Source for both screenshots and the recording** — Table 7, Huxiao Xia et al., [*Minerals* 15, 1213 (2025)](https://doi.org/10.3390/min15111213), © 2025 the authors, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). OreMind crops and highlights the table and adds comparisons and calculations. [Full credit and reproduction notes in Chinese](docs/demo.md).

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
| **Joint review** | Re-read selected PDF records with `verify_pdf_balance` and pass compatible products to OreCalc. Requires both read and calc. | 1 |
| **OreBench** | Validate a bundled synthetic reference and report exact product matches, precision, recall and F1. Explicit opt-in. | 2 |

The **web library** indexes imported documents locally. Search for a literal term, select two to four pages across papers, filter by component and jump back to the evidence. Records keep their original units and recovery basis. The comparison does not pool results or rank experiments.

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
| `--modules read,calc,vision,bench --root ./papers` | All 24 tools |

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
| OreMind `0.4.0b1` | This source candidate, distributed as `oremind-mcp`. The embedded OreRead module reports `0.2.0b3`, OreCalc and OreVision results use `0.1.0b1`, and OreBench ships with OreMind. |

These component labels do not imply separate Git branches or GitHub releases. When upgrading, use a fresh environment because the old and new distributions both provide `oreread-mcp`. Keep the old environment until you have checked your client configuration.

## Review and privacy

- **Check the source.** Use text-based PDFs up to 40 MiB and 400 pages. Scans, split tables, ambiguous headers and overlapping curves may yield missing or incorrect candidates. Figure readings require manual calibration.
- **Check the experiment.** Confirm the product set, sample, units, feed grade and recovery basis. Treat extracted and calculated values as candidates for human review. No automatic training writes are authorized.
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
