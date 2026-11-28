# OsdagBridge Report Generator -- Technical Changes

Scope: `src/osdagbridge/core/reports/` (PyLaTeX / LaTeX report generator).
Test data: 30 m, 5-girder composite plate-girder bridge (`tools/run_design_headless.py`, no GUI needed).

| Metric (same design state)            | Report_Before.pdf | Report_After.pdf |
|---------------------------------------|-------------------|------------------|
| LaTeX errors in log                   | 140               | **0**            |
| Pages (same content + 6 charts)       | 56                | 54               |
| Pages carrying a repeated table header| 0                 | **13**           |
| Overfull hboxes                       | 59                | **8** (all < 12 pt) |
| Rows/labels pushed into the footer    | yes (G3/G4 ...)   | **none**         |
| Tables opened as empty head+foot on a page | --           | **0**            |
| Charts                                | 0                 | **6**            |

## 1. Key code and LaTeX / PyLaTeX modifications

### 1.1 Repeated table headers (`latex_tables.py`)
* `longtable()` / `param_table()` build tables with **PyLaTeX `LongTable`**: caption + header in
  `\endfirsthead`, "Table N -- continued" + header in `\endhead`, "continued on next page" in
  `\endfoot`, and a non-empty `\endlastfoot` (an empty one makes LaTeX reuse the foot on the last page).
* `normalize_longtables()` upgrades the ~49 hand-written `longtable`s in the chapter files:
  adds the missing `\\` after `\caption` (cause of 46 "Misplaced \noalign" errors), detects the bold
  header row(s) and emits the head/foot blocks automatically, shades headers, and normalizes PASS / FAIL.
  Chapter code therefore needed no per-table edits for this feature.

### 1.2 Footer overlap / vertical spacing (`styles.py`, `latex_tables.py`)
Root causes found: (a) `\headheight` 12 pt; negative `\vspace` hacks in `\footrule` drew into the text block,
(b) `\multirow` groups split across pages -- the label is drawn relative to the first row, so for a group that
breaks, e.g. "G3", it lands below the page (in the footer).
Fixes:
* Geometry now reserves real header/footer boxes (`headheight=30pt`, `footskip=42pt`, `includeheadfoot`);
  the "* Software default value" note is typeset **inside** the footer box (`\SDNoteLine`), no negative skips.
* Rows of a multirow group end in `\\*` and every rule inside the group is followed by `\nobreak`;
  `\@cline` is patched (`\nobreak` before its negative skip) because `\cline` is its own row followed by
  breakable glue -- this is what let the group split.
* Page-break policy: `\raggedbottom`, widow/club penalties, `\KeepWithFigure` before chart sections.
  Deliberately **no** `\needspace` before `longtable` or `\section`: with it, longtable opened the table on the
  old page with only head + foot ("continued on next page") and repeated the head on the next page (found by
  bisecting the generated .tex; removing it fixed all 13 occurrences and cut 8 pages).
* Column widths are auto-fitted to the text block minus the row-shading bleed (`TABLE.bleed_cm`), which
  removed ~145 overfull boxes. Row heights/padding come from `TABLE.arraystretch`, `\RowPad`.
* `_tex()` now maps `<=`, `>=`, degree, superscripts, Greek, dashes (pdflatex otherwise raised errors).

### 1.3 Load tables, Chapter 3 (`chap3.py`)
The merged "Live Loads" table is replaced by
* **Table 3.3 Vehicular loading** -- Vehicle | Total Load (kN) | Impact Factor | Braking Load
  (Considered? / Value kN / Eccentricity m), exactly the requested layout, with a grouped two-row header.
  Rows are generated **only for vehicles ticked in Additional Inputs -> Loading -> Live Load**
  (`KEY_LL_IRC_*`, custom vehicles); braking "considered" follows `KEY_BL_IRC_CLASS_SV` for Class SV and is "No" for Fatigue;
  eccentricity from `KEY_LL_ECCENTRICITY`.
* **Other vehicular effects** (braking rule/location, centrifugal force: not applicable, straight alignment).
* **Footpath loading** -- number, width, IRC 6 / custom intensity (kN/m2), resulting line load; or "no footpath".
  The old report computed the footpath value but never printed it.

### 1.4 Utilization-ratio charts (`charts.py`, `chap5.py`)
Section 5.5 builds data for Steel Plate Girders (max DCR per girder), Concrete Deck Slab (flexure, shear,
punching, crack width, overhang), Cross Bracing (per panel/member) and End Diaphragms, plots one bar chart per
element (y-axis = UR, **red dashed line at UR = 1.0**, bars > 1.0 red) and embeds them as PyLaTeX `Figure`s.

### 1.5 Material quantity charts (`charts.py`, `chap7.py`)
Chapter 7 now uses a PyLaTeX LongTable for the BOQ plus (a) structural-steel tonnage chart
(girders / cross bracing / end diaphragms) and (b) concrete volume (m3) vs reinforcement weight (MT)
dual-axis chart. End-diaphragm steel was not computed by `boq_generator`; `chap7.compute_end_diaphragm_quantities`
estimates it from the selected sections (labelled "estimate" in the report).
All plots are written to a temporary `charts/` folder during generation (deleted with the temp dir).
Set `OSDAGBRIDGE_KEEP_BUILD=1` to keep it for debugging.

### 1.6 Generator wiring (`report_generator.py`)
`preamble()` now delegates to `styles.build_preamble()`; title page / TOC use style tokens; after the chapters are
assembled the document goes through `apply_style_tokens()` and `normalize_longtables()`, then compiles as before.

## 2. Files altered under `core/reports/`
| File | Change |
|------|--------|
| `styles.py` (new)        | Single source of truth for all formatting (see section 3) |
| `latex_tables.py` (new)  | PyLaTeX LongTable/Figure builders + longtable normalizer |
| `charts.py` (new)        | Matplotlib UR and material-quantity charts |
| `report_generator.py`    | Uses `build_preamble`, chart dir, normalizer, ED quantities, redesigned title page/TOC |
| `chap3.py`               | Separate vehicle / footpath live-load tables |
| `chap5.py`               | Section 5.5 UR chart data + embedded figures |
| `chap7.py`               | PyLaTeX BOQ table, quantity charts, ED estimate |
| `report_utils.py`        | Unicode-safe `_tex()` |
| other chapter files      | unchanged in logic; their tables are restyled via the normalizer |

## 3. Structure of the centralized style module (`styles.py`)
```
PAGE      PageGeometry   paper, margins, headheight/headsep/footskip      -> geometry options
PALETTE   Palette        brand/table/status/chart colours                  -> \definecolor + chart colours
TYPE      Typography     base size, fonts, line spread, table/note fonts
TABLE     TableStyle     tabcolsep, arraystretch, rule width, \RowPad, \TableGap, header fill, bleed_cm
          column_spec()  full-width column specs;   PARAM_SPEC (parameter|value tables)
HEADFOOT  HeaderFooter   rule width, footer texts, SD-note, logo height
LAYOUT    Layout         needspace thresholds, widow/club penalties, keep-multirow flag
CHART     ChartTheme     dpi, fonts, bar width, threshold line style, figure width, rc_params()
build_preamble(...)      emits the whole LaTeX preamble from the objects above, including the design
                         tokens used by chapters: \RowPad \TableGap \TableHeadRow \PASS \FAIL \TableNote ...
```
Chapters consume formatting only through these tokens/constants; changing e.g. `PALETTE.brand`,
`TABLE.arraystretch` or `PAGE.left_cm` restyles the full report.

## 4. Rationale
* **Post-process + builders instead of rewriting 1,500 lines of hand-written tables**: the chapters stay readable and
  keep their data logic; one normalizer guarantees every table (including future ones) gets repeating headers and
  safe breaks. New tables should use `latex_tables.longtable()` (PyLaTeX).
* **Fix causes, not symptoms**: footer bleed came from multirow groups + negative skips, not from margins alone.
* **Dataclasses** for style groups: immutable, discoverable, typed; `latex_definitions()` / `build_preamble()` keep
  Python and LaTeX values in sync.
* Chart / table failures never abort report generation (try/except, "no data" notes).

## 5. Visual enhancements and polish
Colour-coded PASS/FAIL, shaded table headers, brand-coloured captions/section titles, Latin Modern fonts + microtype,
logo in the running header, redesigned title page and dotted TOC, "continued" markers, table notes in a muted
small style, figure captions, dark/neutral palette for charts with value labels and a legend.

## Known limitations
* End-diaphragm UR chart reuses cross-bracing results, as Table 5.22 already does (no separate ED design exists yet).
* Centrifugal force is reported as not applicable (the UI has no curvature input).
* Impact factor for 70R/AA uses `IRC6_2017.cl_208_3_impact_factor`, which currently assumes the tracked-vehicle branch
  (`KEY_VEHICLE[1]` is always truthy); the report mirrors the analysis so both stay consistent.
