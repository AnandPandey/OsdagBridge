"""PyLaTeX table/figure helpers and the longtable post-processor.

Two layers:

1. **Builders** (:func:`longtable`, :func:`param_table`, :func:`figure`) create
   new tables/figures with PyLaTeX ``LongTable`` / ``Figure`` objects. Each
   longtable gets a first-page head (caption + column header), a repeating
   head (``Table N -- continued`` + column header), a "continued on next page"
   foot and an empty last foot.

2. **Normalizer** (:func:`normalize_longtables`) runs once over the finished
   document and upgrades every hand-written ``longtable`` in the chapter
   files:

   * adds the missing ``\\\\`` after ``\\caption`` (baseline had 46
     "Misplaced \\noalign" errors because of it);
   * detects the bold column-header rows and emits
     ``\\endfirsthead`` / ``\\endhead`` / ``\\endfoot`` / ``\\endlastfoot`` so
     headers repeat on every page;
   * shades header rows with the ``TableHead`` colour;
   * scales column widths that exceed the text width (59 overfull boxes in
     the baseline);
   * turns row ends inside ``\\multirow`` groups into ``\\\\*`` so a girder's
     group is never split across pages (e.g. "G4" rows bleeding into the
     footer);
   * normalises PASS / FAIL cells to the ``\\PASS`` / ``\\FAIL`` tokens.

All dimensions come from :mod:`styles`.
"""
from __future__ import annotations

import re
from typing import Iterable, List, Optional, Sequence

from pylatex import Figure, LongTable, NoEscape

from .styles import CHART, LAYOUT, PAGE, PARAM_SPEC, TABLE

_PT_PER_CM = 28.4528

# ============================================================================
# 1. Builders
# ============================================================================


def _row(cells: Sequence[str], pad: str = r"\RowPad", keep: bool = False) -> NoEscape:
    """One table row; ``keep`` uses ``\\*`` so no page break may follow it."""
    return NoEscape(" & ".join(str(c) for c in cells) + (r" \\*" if keep else r" \\") + rf"[{pad}]")


def longtable(caption: str, header_rows: Sequence[Sequence[str]],
              body_rows: Iterable, spec: str, label: Optional[str] = None,
              header_hlines: bool = True) -> str:
    """Build a PyLaTeX ``LongTable`` with repeating header and return LaTeX.

    ``header_rows`` / ``body_rows`` items are lists of (already LaTeX-safe)
    cell strings.  A body item may also be a raw ``NoEscape`` string (used for
    ``\\multicolumn`` group rows or ``\\cline`` rules) which is appended as is.
    """
    ncols = count_columns(spec)
    t = LongTable(NoEscape(spec))
    cap = rf"\caption{{{caption}}}" + (rf"\label{{{label}}}" if label else "") + r"\\"

    def _head():
        t.add_hline()
        last = len(header_rows) - 1
        for n, hr in enumerate(header_rows):
            extra = None
            if isinstance(hr, tuple):          # (cells, rule-after-row e.g. r"\cline{4-6}")
                hr, extra = hr
            if TABLE.header_fill:
                t.append(NoEscape(r"\TableHeadRow"))
            t.append(_row(hr))
            if extra:
                t.append(NoEscape(extra))
            elif header_hlines or n == last:
                t.add_hline()

    t.append(NoEscape(cap))
    _head()
    t.append(NoEscape(r"\endfirsthead"))
    t.append(NoEscape(rf"\multicolumn{{{ncols}}}{{@{{}}l}}{{\TableContinued}}\\"))
    _head()
    t.end_table_header()                                   # -> \endhead
    t.append(NoEscape(rf"\multicolumn{{{ncols}}}{{r@{{}}}}{{\TableContinues}}\\"))
    t.end_table_footer()                                   # -> \endfoot
    t.append(NoEscape(r"\noalign{\vskip1pt}"))             # non-empty last foot (else the foot repeats)
    t.end_table_last_footer()                              # -> \endlastfoot
    for r in body_rows:
        if isinstance(r, NoEscape):
            t.append(r)
        else:
            t.append(_row(r))
            t.add_hline()
    return NoEscape(t.dumps())


def param_table(caption: str, rows: Iterable[Sequence[str]],
                headers: Sequence[str] = ("Parameter", "Value"),
                spec: str = PARAM_SPEC, label: Optional[str] = None) -> str:
    """Two-column "Parameter | Value" table."""
    return longtable(caption, [[rf"\textbf{{{h}}}" for h in headers]], rows, spec, label)


def group_row(text: str, ncols: int) -> NoEscape:
    """Full-width shaded sub-heading row inside a table."""
    return NoEscape(rf"\TableGroupRow\multicolumn{{{ncols}}}{{|l|}}{{\textbf{{{text}}}}} \\[\RowPad]"
                    "\n\\hline")


def figure(path: str, caption: str, label: Optional[str] = None,
           width: str = CHART.figure_width) -> str:
    """Embed an image with a PyLaTeX ``Figure`` (position ``H``)."""
    fig = Figure(position="H")
    fig.append(NoEscape(r"\centering"))
    fig.append(NoEscape(rf"\includegraphics[width={width},keepaspectratio]{{{path.replace(chr(92), '/')}}}"))
    fig.add_caption(NoEscape(caption))
    if label:
        fig.append(NoEscape(rf"\label{{{label}}}"))
    return NoEscape(fig.dumps())


# ============================================================================
# 2. Low-level LaTeX scanning helpers
# ============================================================================


def _match_group(s: str, i: int, open_="{", close="}") -> int:
    """``s[i]`` is ``open_``; return index just past the matching close."""
    depth = 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == open_:
            depth += 1
        elif c == close:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unbalanced group")


def _skip_ws(s: str, i: int) -> int:
    while i < len(s) and s[i] in " \t\r\n%":
        if s[i] == "%":                      # skip comment to end of line
            while i < len(s) and s[i] != "\n":
                i += 1
        i += 1
    return i


_WIDTH_TYPES = set("pmbLCR")
_PLAIN_TYPES = set("lcrX")


def _spec_columns(spec: str):
    """Yield (start, end, width_str|None) for every column in a tabular spec."""
    i = 0
    while i < len(spec):
        c = spec[i]
        if c in " \t\r\n|":
            i += 1
        elif c in "<>@!":
            j = _skip_ws(spec, i + 1)
            i = _match_group(spec, j)
        elif c == "*":
            j = _match_group(spec, _skip_ws(spec, i + 1))
            k = _skip_ws(spec, j)
            e = _match_group(spec, k)
            n = int(spec[_skip_ws(spec, i + 1) + 1:j - 1])
            inner = spec[k + 1:e - 1]
            for _ in range(n):
                for col in _spec_columns(inner):
                    yield (None, None, col[2])
            i = e
        elif c in _WIDTH_TYPES:
            j = _skip_ws(spec, i + 1)
            e = _match_group(spec, j)
            yield (j + 1, e - 1, spec[j + 1:e - 1])
            i = e
        elif c in _PLAIN_TYPES:
            yield (i, i + 1, None)
            i += 1
        else:
            i += 1


def count_columns(spec: str) -> int:
    return sum(1 for _ in _spec_columns(spec))


_LEN_RE = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*(cm|mm|in|pt)\s*$")
_TO_CM = {"cm": 1.0, "mm": 0.1, "in": 2.54, "pt": 1 / _PT_PER_CM}


def autofit_spec(spec: str) -> str:
    """Scale absolute column widths so the table fits the text width."""
    cols = list(_spec_columns(spec))
    widths = []
    for s, e, w in cols:
        m = _LEN_RE.match(w) if w else None
        widths.append(float(m.group(1)) * _TO_CM[m.group(2)] if m else None)
    if not cols or any(s is None for s, _, _ in cols):
        return spec
    fixed_cm = sum(w for w in widths if w)
    if fixed_cm == 0:
        return spec
    n = len(cols)
    overhead = (n * 2 * TABLE.tabcolsep_pt + (n + 1) * TABLE.rule_width_pt) / _PT_PER_CM
    avail = PAGE.text_width_cm - overhead - TABLE.bleed_cm - 0.05
    if fixed_cm <= avail:
        return spec
    k = avail / fixed_cm
    out, last = [], 0
    for (s, e, _), w in zip(cols, widths):
        if w is None:
            continue
        out.append(spec[last:s])
        out.append(f"{w * k:.2f}cm")
        last = e
    out.append(spec[last:])
    return "".join(out)


def _split_rows(body: str):
    """Split a longtable body at depth-0 ``\\\\`` into (content, terminator)."""
    rows, depth, i, start = [], 0, 0, 0
    while i < len(body):
        c = body[i]
        if c == "\\":
            if body.startswith("\\\\", i) and depth == 0:
                j = i + 2
                k = j
                if k < len(body) and body[k] == "*":
                    k += 1
                k2 = _skip_ws(body, k) if body[k:k + 1].isspace() else k
                if k2 < len(body) and body[k2] == "[":
                    k = _match_group(body, k2, "[", "]")
                rows.append((body[start:i], body[i:k]))
                start = i = k
                continue
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        i += 1
    tail = body[start:]
    return rows, tail


_RULE_RE = re.compile(r"^\s*((\\hline|\\cline\{[^}]*\}|\\rowcolor(\[[^\]]*\])?\{[^}]*\}"
                      r"|\\arrayrulecolor\{[^}]*\}|\\noalign\{[^}]*\})\s*)+")


def _strip_rules(seg: str):
    m = _RULE_RE.match(seg)
    if m:
        return seg[:m.end()], seg[m.end():]
    ws = len(seg) - len(seg.lstrip())
    return seg[:ws], seg[ws:]


def _split_cells(row: str) -> List[str]:
    cells, depth, start, i = [], 0, 0, 0
    while i < len(row):
        c = row[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif c == "&" and depth == 0:
            cells.append(row[start:i])
            start = i + 1
        i += 1
    cells.append(row[start:])
    return cells


_BOLD_CELL = re.compile(r"^\s*(\\(multicolumn|multirow)\{[^}]*\}\{[^}]*\}\{\s*)?"
                        r"(\\textbf|\\bfseries|\{\\bfseries)")


def _is_header_row(content: str, first: bool) -> bool:
    cells = _split_cells(content)
    if not content.strip():
        return False
    if len(cells) == 1 and not first:
        return False
    nonempty = [c for c in cells if c.strip()]
    return bool(nonempty) and all(_BOLD_CELL.match(c) for c in nonempty)


_MULTIROW_RE = re.compile(r"\\multirow\{\s*(-?\d+)\s*\}")
_STATUS_SUBS = [
    (re.compile(r"\\textcolor\{red\}\{\s*FAIL\s*\}"), r"\\FAIL{}"),
    (re.compile(r"\\textcolor\{black\}\{\s*PASS\s*\}"), r"\\PASS{}"),
    (re.compile(r"\\textcolor\{red\}\{([^{}]*)\}"), r"\\failval{\1}"),
]
_BARE_STATUS = re.compile(r"(?<![\\\w])(PASS|FAIL)(?![\w{])")


def _style_status(cell: str) -> str:
    for rx, rep in _STATUS_SUBS:
        cell = rx.sub(rep, cell)
    if cell.strip() in ("PASS", "FAIL") or re.fullmatch(r"\s*(PASS|FAIL)\s*(\(.*\))?\s*", cell):
        cell = _BARE_STATUS.sub(lambda m: "\\" + m.group(1) + "{}", cell, count=1)
    return cell


# ============================================================================
# 3. The normalizer
# ============================================================================

_BEGIN = "\\begin{longtable}"
_END = "\\end{longtable}"


def _process_one(spec: str, body: str) -> str:
    spec = autofit_spec(spec)
    ncols = count_columns(spec)
    has_head = "\\endhead" in body or "\\endfirsthead" in body

    i = _skip_ws(body, 0)
    caption = ""
    if body.startswith("\\caption", i):
        j = i + len("\\caption")
        if body[j:j + 1] == "[":
            j = _match_group(body, j, "[", "]")
        j = _match_group(body, j)
        while True:                                   # absorb \label{...}
            k = _skip_ws(body, j)
            if body.startswith("\\label", k):
                j = _match_group(body, k + len("\\label"))
            else:
                break
        caption = body[i:j]
        rest = body[j:]
        k = _skip_ws(rest, 0)
        if rest.startswith("\\\\", k):                # already terminated
            rest = rest[k + 2:]
        body = rest

    rows, tail = _split_rows(body)

    # ---- multirow keep-together + status colouring -------------------------
    keep = 0
    new_rows = []
    for seg, term in rows:
        rules, content = _strip_rules(seg)
        if keep > 0 and rules.strip():
            # rule between two rows of one multirow group: a \cline rule is followed by
            # breakable glue, so forbid a page break there too
            rules = rules.rstrip() + "\\noalign{\\nobreak}\n"
        cells = _split_cells(content)
        content = "&".join(_style_status(c) for c in cells)
        m = _MULTIROW_RE.search(cells[0]) if cells else None
        if m and LAYOUT.keep_multirow_groups:
            keep = max(keep, abs(int(m.group(1))))
        if keep > 1 and not term.startswith("\\\\*"):
            term = "\\\\*" + term[2:]
        keep = max(keep - 1, 0)
        new_rows.append((rules, content, term))

    if has_head:
        out = [caption + ("\\\\\n" if caption else "")]
        out += [r + c + t for r, c, t in new_rows]
        return "".join(out) + tail

    # ---- header detection ---------------------------------------------------
    n_head = 0
    for idx, (_, content, _) in enumerate(new_rows):
        if _is_header_row(content, idx == 0):
            n_head = idx + 1
        else:
            break
    head_rows = new_rows[:n_head]
    body_rows = new_rows[n_head:]
    # rules that close the header live at the start of the first body row
    closing = ""
    if body_rows:
        r0, c0, t0 = body_rows[0]
        closing = r0
        body_rows[0] = ("\n", c0, t0)

    def head_text():
        parts = []
        for r, c, t in head_rows:
            fill = (r"\TableHeadRow" if TABLE.header_fill and "\\multirow" not in c
                    and "\\rowcolor" not in r else "")
            parts.append(r + fill + c.lstrip() + t.replace("\\\\*", "\\\\"))
        return "".join(parts) + closing

    cont = rf"\multicolumn{{{ncols}}}{{@{{}}l}}{{\TableContinued}}\\"
    foot = rf"\multicolumn{{{ncols}}}{{r@{{}}}}{{\TableContinues}}\\"
    out = []
    if caption:
        out.append(caption + "\\\\\n")
    if head_rows:
        out.append(head_text() + "\n\\endfirsthead\n" + cont + "\n" + head_text() + "\n\\endhead\n")
    else:
        out.append("\\hline\n\\endfirsthead\n" + cont + "\n\\hline\n\\endhead\n"
                   if closing.strip() else "\\endfirsthead\n" + cont + "\n\\endhead\n")
        if body_rows and closing.strip():
            pass
    out.append("\\hline\n" + foot + "\n\\endfoot\n\\noalign{\\vskip1pt}\n\\endlastfoot\n")
    out += [r + c + t for r, c, t in body_rows]
    return "".join(out) + tail


def normalize_longtables(tex: str) -> str:
    """Apply the longtable upgrades described in the module docstring."""
    out, pos = [], 0
    while True:
        b = tex.find(_BEGIN, pos)
        if b < 0:
            out.append(tex[pos:])
            break
        out.append(tex[pos:b])
        j = b + len(_BEGIN)
        if tex[j:j + 1] == "[":
            j = _match_group(tex, j, "[", "]")
        j = _skip_ws(tex, j)
        s_end = _match_group(tex, j)
        spec = tex[j + 1:s_end - 1]
        e = tex.find(_END, s_end)
        body = tex[s_end:e]
        try:
            new_body = _process_one(spec, body)
            new_spec = autofit_spec(spec)
        except Exception:                      # never break the report
            new_body, new_spec = body, spec
        # (page-break policy: header chained to the first row group via \\* / \nobreak;
        #  the generic \needspace hook in the preamble keeps a few lines together)
        out.append(_BEGIN + "{" + new_spec + "}\n" + new_body.lstrip("\n"))
        out.append(_END)
        pos = e + len(_END)
    return "".join(out)


# ============================================================================
# 4. Hard-coded format token sweep (safety net for legacy strings)
# ============================================================================

_TOKEN_SUBS = [
    (re.compile(r"\\\\\[6pt\]"), r"\\\\[\\RowPad]"),
    (re.compile(r"\\\\\[8pt\]"), r"\\\\[\\RowPadLoose]"),
    (re.compile(r"\\vspace\{1em\}\s*\n\s*\n?\s*\\vspace\{0\.4em\}"), r"\\vspace{\\TableGap}"),
    (re.compile(r"\\vspace\{1em\}"), r"\\vspace{\\TableGap}"),
    (re.compile(r"\\setlength\{?\\tabcolsep\}?\{[^}]*\}"), ""),
    (re.compile(r"\\setlength\{?\\LT(left|right)\}?\{[^}]*\}"), ""),
    (re.compile(r"\\noindent\\textit\{Note:\s*"), r"\\TableNote{Note: "),
    # hard-coded "parameter | value" column specs -> the single PARAM_SPEC from styles.py
    (re.compile(r"\\begin\{longtable\}\{\|L\{(?:5\.5|7)cm\}\|p\{(?:10\.0|8\.5)cm\}\|\}"),
     lambda m: "\\begin{longtable}{" + PARAM_SPEC + "}"),
]


def apply_style_tokens(tex: str) -> str:
    """Replace any remaining literal spacing with the styles.py design tokens."""
    marker = "\\begin{document}"
    head, sep, tail = tex.partition(marker)       # never touch the generated preamble
    if not sep:
        head, tail = "", tex
    for rx, rep in _TOKEN_SUBS:
        tail = rx.sub(rep, tail)
    return head + sep + tail
