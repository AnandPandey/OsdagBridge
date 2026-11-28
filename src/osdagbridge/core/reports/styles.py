"""Centralized style system -- the SINGLE SOURCE OF TRUTH for report formatting.

Every visual attribute of the OsdagBridge design report lives here:

    PAGE        page geometry (margins, header/footer boxes)
    PALETTE     colour palette (brand, table, status colours)
    TYPE        typography (base size, fonts, line spread)
    TABLE       table style (padding, row heights, rules, column specs)
    HEADFOOT    header / footer theme
    LAYOUT      page-break / keep-together rules
    CHART       matplotlib theme for generated charts

Chapter files never hard-code a dimension or colour.  They use either

  * the Python constants below (column specs such as ``PARAM_SPEC``), or
  * the LaTeX *design tokens* that :func:`build_preamble` emits from these
    values -- e.g. ``\\RowPad``, ``\\TableGap``, ``\\PASS``, ``\\FAIL``,
    ``TableHead`` -- so changing one value here restyles the whole report.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Tuple

# =============================================================================
# 1. Page geometry
# =============================================================================


@dataclass(frozen=True)
class PageGeometry:
    paper: str = "a4paper"
    paper_width_cm: float = 21.0
    left_cm: float = 2.2
    right_cm: float = 2.2
    top_cm: float = 1.6
    bottom_cm: float = 1.4
    headheight_pt: int = 30      # room for logo + text (was 12pt -> fancyhdr warnings)
    headsep_pt: int = 14
    footskip_pt: int = 42        # room for "* Software default" note + footer line

    @property
    def text_width_cm(self) -> float:
        return self.paper_width_cm - self.left_cm - self.right_cm

    def latex_options(self) -> str:
        return (f"{self.paper}, left={self.left_cm}cm, right={self.right_cm}cm, "
                f"top={self.top_cm}cm, bottom={self.bottom_cm}cm, "
                f"headheight={self.headheight_pt}pt, headsep={self.headsep_pt}pt, "
                f"footskip={self.footskip_pt}pt, includeheadfoot")


PAGE = PageGeometry()

# =============================================================================
# 2. Colour palette (HTML hex, no '#')
# =============================================================================


@dataclass(frozen=True)
class Palette:
    brand: str = "91B014"         # Osdag green
    brand_dark: str = "4F6B0A"    # headings, captions
    text: str = "1F2328"
    muted: str = "5F6B76"
    table_head: str = "E7EFD2"    # header row fill
    table_group: str = "F4F7EC"   # in-table group/section rows
    table_rule: str = "9AA58A"    # grid lines
    pass_: str = "2E7D32"
    fail: str = "C62828"
    warn: str = "B26A00"
    # chart-only colours
    chart_pass: str = "7FA31A"
    chart_fail: str = "D84339"
    chart_threshold: str = "D50000"
    chart_series: Tuple[str, ...] = ("4F6B0A", "91B014", "C9DB7A", "5B8DB8", "A0BCD6")

    def latex_definitions(self) -> str:
        names = {
            "osdagGreen": self.brand, "osdagDark": self.brand_dark,
            "BodyText": self.text, "Muted": self.muted,
            "TableHead": self.table_head, "TableGroup": self.table_group,
            "TableRule": self.table_rule, "StatusPass": self.pass_,
            "StatusFail": self.fail, "StatusWarn": self.warn,
        }
        return "\n".join(rf"\definecolor{{{k}}}{{HTML}}{{{v}}}" for k, v in names.items())


PALETTE = Palette()

# =============================================================================
# 3. Typography
# =============================================================================


@dataclass(frozen=True)
class Typography:
    base_size: str = "11pt"
    font_packages: Tuple[str, ...] = (r"\usepackage[T1]{fontenc}",
                                     r"\usepackage{lmodern}",
                                     r"\usepackage{microtype}")
    line_spread: float = 1.12
    table_font: str = r"\small"        # body text inside tables
    note_font: str = r"\footnotesize"  # table notes
    caption_font: str = "normalsize"   # caption package option (no backslash)
    parskip: str = "4pt"


TYPE = Typography()

# =============================================================================
# 4. Table style
# =============================================================================


@dataclass(frozen=True)
class TableStyle:
    tabcolsep_pt: float = 5.0
    arraystretch: float = 1.18
    extrarowheight_pt: float = 1.5
    rule_width_pt: float = 0.45
    row_pad: str = "3pt"          # \RowPad      (replaces hard-coded \\[6pt])
    row_pad_loose: str = "4pt"    # \RowPadLoose (replaces hard-coded \\[8pt])
    table_gap: str = "0.9em"      # \TableGap    space between consecutive tables
    lt_pre: str = "4pt"
    lt_post: str = "4pt"
    header_fill: bool = True      # shade header rows with TableHead
    continued_text: str = r"Table \thetable{} -- continued from previous page"
    continues_text: str = r"continued on next page"
    # Column-width ratio of 2-column "parameter | value" tables (sum = 1)
    param_ratio: Tuple[float, float] = (0.38, 0.62)

    @property
    def bleed_cm(self) -> float:
        """Width reserved for the row-colour overhang (one tabcolsep each side)."""
        return 2 * self.tabcolsep_pt / 28.4528


TABLE = TableStyle()


def _col_widths(ratios, ncols_rules=True):
    """Absolute column widths (cm) for ratios that fill the text width exactly."""
    n = len(ratios)
    pad = n * 2 * TABLE.tabcolsep_pt / 28.4528
    rules = (n + 1) * TABLE.rule_width_pt / 28.4528 if ncols_rules else 0
    avail = PAGE.text_width_cm - pad - rules - TABLE.bleed_cm - 0.02
    return [round(avail * r, 2) for r in ratios]


def column_spec(kinds_and_ratios) -> str:
    """Build a full-width ``|L{..}|C{..}|`` spec from (kind, ratio) pairs.

    kind is ``L`` (ragged right), ``C`` (centred) or ``R`` (ragged left).
    """
    widths = _col_widths([r for _, r in kinds_and_ratios])
    return "|" + "|".join(f"{k}{{{w}cm}}" for (k, _), w in zip(kinds_and_ratios, widths)) + "|"


#: 2-column "Parameter | Value" table used throughout chapters 2-4
PARAM_SPEC = column_spec([("L", TABLE.param_ratio[0]), ("L", TABLE.param_ratio[1])])

# =============================================================================
# 5. Header / footer theme
# =============================================================================


@dataclass(frozen=True)
class HeaderFooter:
    rule_width_pt: float = 0.8
    footer_left: str = r"Osdag $|$ FOSSEE $|$ Indian Institute of Technology Bombay"
    footer_right: str = r"Page \thepage\ of \pageref{LastPage}"
    sd_note: str = r"* Software default value"
    font: str = r"\small"
    logo_height_pt: int = 16


HEADFOOT = HeaderFooter()

# =============================================================================
# 6. Layout / page-break rules
# =============================================================================


@dataclass(frozen=True)
class Layout:
    needspace_table_lines: int = 8     # min. free lines before a table starts
    needspace_section_lines: int = 10  # keep section headings with following text
    needspace_figure_lines: int = 12
    widow_penalty: int = 10000
    club_penalty: int = 10000
    keep_multirow_groups: bool = True  # \\* inside \multirow groups (no split)


LAYOUT = Layout()

# =============================================================================
# 7. Chart theme (matplotlib)
# =============================================================================


@dataclass(frozen=True)
class ChartTheme:
    dpi: int = 220
    font_family: str = "DejaVu Sans"
    font_size: float = 9.0
    title_size: float = 10.5
    bar_width: float = 0.62
    grid_color: str = "#D9DED3"
    threshold: float = 1.0
    threshold_style: str = "--"
    threshold_width: float = 1.6
    full_width: Tuple[float, float] = (7.2, 5.6)
    half_height: Tuple[float, float] = (7.2, 2.8)
    figure_width: str = r"0.88\linewidth"

    def rc_params(self) -> Dict[str, object]:
        return {
            "font.family": self.font_family, "font.size": self.font_size,
            "axes.titlesize": self.title_size, "axes.titleweight": "bold",
            "axes.edgecolor": "#8A9480", "axes.linewidth": 0.8,
            "axes.spines.top": False, "axes.spines.right": False,
            "axes.grid": True, "axes.grid.axis": "y", "grid.color": self.grid_color,
            "grid.linewidth": 0.6, "axes.axisbelow": True,
            "xtick.color": "#3A4148", "ytick.color": "#3A4148",
            "legend.frameon": False, "legend.fontsize": self.font_size - 0.5,
            "savefig.dpi": self.dpi, "savefig.bbox": "tight",
        }


CHART = ChartTheme()

# =============================================================================
# 8. LaTeX preamble generator
# =============================================================================


def _hf_block(name: str, head_l: str, head_r: str, with_head: bool = True) -> str:
    head = (rf"""  \fancyhead[L]{{{head_l}}}
  \fancyhead[R]{{{head_r}}}
  \renewcommand{{\headrule}}{{{{\color{{osdagGreen}}\hrule height {HEADFOOT.rule_width_pt}pt}}}}"""
            if with_head else r"  \renewcommand{\headrulewidth}{0pt}")
    return rf"""\fancypagestyle{{{name}}}{{
  \fancyhf{{}}
{head}
  \fancyfoot[L]{{{HEADFOOT.footer_left}}}
  \fancyfoot[R]{{{HEADFOOT.footer_right}}}
  \renewcommand{{\footrule}}{{\SDNoteLine{{\color{{osdagGreen}}\hrule height {HEADFOOT.rule_width_pt}pt}}\vspace{{3pt}}}}
}}"""


def build_preamble(project: str, job: str, date: str, revision: str,
                   logo_path: str | None = None) -> str:
    """Return the full LaTeX preamble (``\\documentclass`` ... ``\\begin{document}``).

    All arguments must already be LaTeX-escaped.
    """
    logo = (rf"\raisebox{{-0.28\height}}{{\includegraphics[height={HEADFOOT.logo_height_pt}pt]{{{logo_path}}}}}\hspace{{6pt}}"
            if logo_path else "")
    head_l = rf"{HEADFOOT.font}{logo}\textcolor{{BodyText}}{{{project} $|$ {job}}}"
    head_r = rf"{HEADFOOT.font}\textcolor{{Muted}}{{{date} $|$ {revision}}}"
    font_pkgs = "\n".join(TYPE.font_packages)

    return rf"""
\documentclass[{TYPE.base_size},a4paper]{{report}}

% ---------------------------------------------------------------------------
% Generated by osdagbridge.core.reports.styles -- edit styles.py, not this file
% ---------------------------------------------------------------------------
\usepackage[{PAGE.latex_options()}]{{geometry}}
{font_pkgs}
\usepackage{{graphicx}}
\usepackage{{amsmath}}
\usepackage{{amssymb}}
\usepackage{{textcomp}}
\usepackage{{booktabs}}
\usepackage{{array}}
\usepackage{{tabularx}}
\usepackage{{float}}
\usepackage{{fancyhdr}}
\usepackage[table]{{xcolor}}
\usepackage[hidelinks]{{hyperref}}
\usepackage{{setspace}}
\usepackage{{enumitem}}
\usepackage{{caption}}
\usepackage{{subcaption}}
\usepackage{{multirow}}
\usepackage{{longtable}}
\usepackage{{titlesec}}
\usepackage{{titletoc}}
\usepackage{{lastpage}}
\usepackage{{makecell}}
\usepackage{{etoolbox}}
\usepackage{{needspace}}

% ---- Colour palette -------------------------------------------------------
{PALETTE.latex_definitions()}
\AtBeginDocument{{\color{{BodyText}}}}

% ---- Captions ---------------------------------------------------------------
\captionsetup{{labelfont={{bf,color=osdagDark}}, textfont=bf, font={TYPE.caption_font},
  justification=raggedright, singlelinecheck=false, format=plain, skip=5pt}}
\captionsetup[longtable]{{position=above}}

% ---- Table design tokens (consumed by every chapter) ----------------------
\numberwithin{{table}}{{chapter}}
\numberwithin{{figure}}{{chapter}}
\setlength{{\tabcolsep}}{{{TABLE.tabcolsep_pt}pt}}
\renewcommand{{\arraystretch}}{{{TABLE.arraystretch}}}
\setlength{{\extrarowheight}}{{{TABLE.extrarowheight_pt}pt}}
\setlength{{\arrayrulewidth}}{{{TABLE.rule_width_pt}pt}}
\arrayrulecolor{{TableRule}}
\setlength{{\LTleft}}{{\fill}}
\setlength{{\LTright}}{{\fill}}
\setlength{{\LTpre}}{{{TABLE.lt_pre}}}
\setlength{{\LTpost}}{{{TABLE.lt_post}}}
\setcounter{{LTchunksize}}{{50}}
\newlength{{\RowPad}}\setlength{{\RowPad}}{{{TABLE.row_pad}}}
\newlength{{\RowPadLoose}}\setlength{{\RowPadLoose}}{{{TABLE.row_pad_loose}}}
\newlength{{\TableGap}}\setlength{{\TableGap}}{{{TABLE.table_gap}}}
% row shading bleeds one \tabcolsep past each table edge; table widths in styles.py
% reserve that bleed (TABLE.bleed_cm) so nothing overflows the text block.
\newcommand{{\TableHeadRow}}{{\rowcolor{{TableHead}}}}
\newcommand{{\TableGroupRow}}{{\rowcolor{{TableGroup}}}}
\newcommand{{\TableContinued}}{{\footnotesize\itshape\color{{Muted}}{TABLE.continued_text}}}
\newcommand{{\TableContinues}}{{\footnotesize\itshape\color{{Muted}}{TABLE.continues_text}}}
\newcommand{{\TableNote}}[1]{{\par\nopagebreak\noindent{{{TYPE.note_font}\itshape\color{{Muted}}#1}}\par}}
\newcommand{{\PASS}}{{\textcolor{{StatusPass}}{{\textbf{{PASS}}}}}}
\newcommand{{\FAIL}}{{\textcolor{{StatusFail}}{{\textbf{{FAIL}}}}}}
\newcommand{{\WARN}}[1]{{\textcolor{{StatusWarn}}{{\textbf{{#1}}}}}}
\newcommand{{\failval}}[1]{{\textcolor{{StatusFail}}{{\textbf{{#1}}}}}}
\AtBeginEnvironment{{longtable}}{{{TYPE.table_font}}}
\AtBeginEnvironment{{tabular}}{{{TYPE.table_font}}}

% ---- \cline keep-together patch ----------------------------------------------
% \cline is its own alignment row followed by breakable glue, so a page could break
% inside a \multirow group (label drawn into the footer).  Forbid the break.
\makeatletter
\patchcmd{{\@cline}}{{\noalign{{\vskip-\arrayrulewidth}}}}{{\noalign{{\nobreak\vskip-\arrayrulewidth}}}}{{}}{{\typeout{{CLINE-PATCH-FAILED}}}}
\makeatother

% ---- Page-break rules -------------------------------------------------------
% heading + intro text of a chart section stay on the same page as its first chart
\newcommand{{\KeepWithFigure}}{{\needspace{{{LAYOUT.needspace_figure_lines + 8}\baselineskip}}}}
% (no \needspace before longtable: it makes longtable emit an empty head+foot on the old page;
%  row groups are kept whole with \\* / \nobreak instead)
\BeforeBeginEnvironment{{table}}{{\needspace{{{LAYOUT.needspace_table_lines}\baselineskip}}}}
\BeforeBeginEnvironment{{figure}}{{\needspace{{{LAYOUT.needspace_figure_lines}\baselineskip}}}}
\widowpenalty={LAYOUT.widow_penalty}
\clubpenalty={LAYOUT.club_penalty}
\raggedbottom
\setlength{{\parskip}}{{{TYPE.parskip}}}
\setlength{{\parindent}}{{0pt}}

% ---- Headings ---------------------------------------------------------------
\titleformat{{\chapter}}[display]
  {{\normalfont\bfseries\color{{osdagDark}}}}
  {{\large\MakeUppercase{{\chaptertitlename}}\ \thechapter}}{{2pt}}
  {{\LARGE}}[\vspace{{3pt}}{{\color{{osdagGreen}}\titlerule[1.2pt]}}]
\titlespacing*{{\chapter}}{{0pt}}{{-8pt}}{{14pt}}
\titleformat{{\section}}{{\normalfont\large\bfseries\color{{osdagDark}}}}{{\thesection}}{{0.8em}}{{}}
\titlespacing*{{\section}}{{0pt}}{{14pt}}{{6pt}}
\titleformat{{\subsection}}{{\normalfont\normalsize\bfseries\color{{osdagDark}}}}{{\thesubsection}}{{0.8em}}{{}}
% (headings keep with the following text through LaTeX's own \@afterheading penalties;
%  a \needspace before \section made longtable open an empty head+foot on the old page)

% ---- Header / footer --------------------------------------------------------
\newbool{{hasSDonPage}}
\boolfalse{{hasSDonPage}}
\newcommand{{\markSD}}{{\global\booltrue{{hasSDonPage}}}}
\newcommand{{\sdstar}}{{\textsuperscript{{*}}\markSD{{}}}}
\AddToHook{{shipout/after}}{{\global\boolfalse{{hasSDonPage}}}}
% SD note is typeset INSIDE the footer box (footskip reserves its space) -- it
% no longer uses negative \vspace that pushed it into the text block.
\newcommand{{\SDNoteLine}}{{\ifbool{{hasSDonPage}}{{\hbox to\headwidth{{\footnotesize\itshape\color{{Muted}}{HEADFOOT.sd_note}\hfil}}\vspace{{2pt}}}}{{}}}}
{_hf_block("main", head_l, head_r)}
{_hf_block("plain", head_l, head_r)}
{_hf_block("firstpage", head_l, head_r, with_head=False)}
\pagestyle{{main}}
\setstretch{{{TYPE.line_spread}}}

% ---- Misc custom commands --------------------------------------------------
\newcommand{{\placeholder}}[1]{{\textit{{\textless #1\textgreater}}}}
\newcommand{{\todo}}[1]{{\colorbox{{yellow}}{{TODO: #1}}}}
\newcolumntype{{L}}[1]{{>{{\raggedright\arraybackslash}}p{{#1}}}}
\newcolumntype{{C}}[1]{{>{{\centering\arraybackslash}}p{{#1}}}}
\newcolumntype{{R}}[1]{{>{{\raggedleft\arraybackslash}}p{{#1}}}}

% ---- Table of contents -----------------------------------------------------
\setcounter{{tocdepth}}{{1}}
\titlecontents{{chapter}}[1.8em]{{\addvspace{{6pt}}\bfseries\color{{osdagDark}}}}
  {{\contentslabel{{1.8em}}}}{{\hspace*{{-1.8em}}}}{{\hfill\contentspage}}
\titlecontents{{section}}[4.2em]{{\normalfont}}
  {{\contentslabel{{2.4em}}}}{{\hspace*{{-2.4em}}}}{{\titlerule*[0.6pc]{{.}}\contentspage}}

\begin{{document}}
"""
