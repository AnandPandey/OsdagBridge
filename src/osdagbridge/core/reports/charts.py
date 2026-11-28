"""Matplotlib chart generators.

* Utilization-Ratio charts for Section 5.5 (girders, deck slab, cross bracing,
  end diaphragms) with the red dashed UR = 1.0 threshold line.
* Material-quantity charts for Chapter 7 (structural-steel tonnage; concrete
  volume vs reinforcement weight).

Images are written to a temporary directory during report generation and embedded
through :func:`latex_tables.figure` (PyLaTeX ``Figure``).  Look & feel comes from
``styles.CHART`` / ``styles.PALETTE`` only.
"""
from __future__ import annotations

import logging
import os
from typing import Dict, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .styles import CHART, PALETTE  # noqa: E402

logger = logging.getLogger(__name__)


def _hex(c: str) -> str:
    return c if c.startswith("#") else "#" + c


def _num(v) -> Optional[float]:
    try:
        f = float(str(v).replace(",", "").strip())
        return f
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Utilization ratio
# ---------------------------------------------------------------------------

def ur_bar_chart(title: str, items: Sequence[Tuple[str, Optional[float]]], out_path: str) -> Optional[str]:
    """One bar per (label, UR). Bars > 1.0 are red. Returns path or None if no data."""
    data = [(l, u) for l, u in items if u is not None]
    if not data:
        return None
    labels = [d[0] for d in data]
    urs = [d[1] for d in data]
    with plt.rc_context(CHART.rc_params()):
        w, _ = CHART.half_height
        fig, ax = plt.subplots(figsize=(w, CHART.half_height[1] + (0.35 if len(labels) > 6 else 0)))
        colors = [_hex(PALETTE.chart_fail) if u > 1.0 else _hex(PALETTE.chart_pass) for u in urs]
        bars = ax.bar(range(len(urs)), urs, width=CHART.bar_width, color=colors, zorder=3)
        ax.axhline(CHART.threshold, color=_hex(PALETTE.chart_threshold), linestyle=CHART.threshold_style,
                   linewidth=CHART.threshold_width, zorder=4, label="UR = 1.0 (limit)")
        top = max(max(urs), CHART.threshold) * 1.22
        ax.set_ylim(0, top)
        for b, u in zip(bars, urs):
            ax.text(b.get_x() + b.get_width() / 2, u + top * 0.015, f"{u:.2f}", ha="center", va="bottom",
                    fontsize=CHART.font_size - 1, fontweight="bold",
                    color=_hex(PALETTE.chart_fail) if u > 1.0 else "#3A4148", zorder=5,
                    bbox=dict(facecolor="white", edgecolor="none", pad=0.8, alpha=0.9))
        ax.set_xticks(range(len(labels)))
        rot = 0 if max(len(l) for l in labels) <= 10 and len(labels) <= 7 else 28
        ax.set_xticklabels(labels, rotation=rot, ha="right" if rot else "center")
        ax.set_ylabel("Utilization Ratio  (UR = Demand / Capacity)")
        ax.set_title(title, loc="left")
        ax.legend(handles=[
            plt.Line2D([0], [0], color=_hex(PALETTE.chart_threshold), linestyle=CHART.threshold_style,
                       linewidth=CHART.threshold_width, label="UR = 1.0 limit"),
            plt.Rectangle((0, 0), 1, 1, color=_hex(PALETTE.chart_pass), label="Pass (UR ≤ 1.0)"),
            plt.Rectangle((0, 0), 1, 1, color=_hex(PALETTE.chart_fail), label="Fail (UR > 1.0)")],
            ncol=3, loc="upper center",
            bbox_to_anchor=(0.5, -0.12 if rot == 0 else -0.24))
        fig.savefig(out_path)
        plt.close(fig)
    return out_path


def generate_ur_charts(ur_data: Dict[str, Sequence[Tuple[str, Optional[float]]]], out_dir: str) -> Dict[str, str]:
    """ur_data: {"Steel Plate Girders": [(label, ur), ...], ...} -> {key: png path}."""
    os.makedirs(out_dir, exist_ok=True)
    paths = {}
    for i, (title, items) in enumerate(ur_data.items()):
        try:
            p = ur_bar_chart(f"Utilization Ratio – {title}", items,
                             os.path.join(out_dir, f"ur_{i}.png").replace("\\", "/"))
            if p:
                paths[title] = p
        except Exception as exc:                       # chart failure must never break the report
            logger.warning("UR chart '%s' failed: %s", title, exc)
    return paths


# ---------------------------------------------------------------------------
# Chapter 7: material quantities
# ---------------------------------------------------------------------------

def _clean(v) -> float:
    n = _num(v)
    return n if n is not None else 0.0


def material_charts(q: dict, out_dir: str) -> Dict[str, str]:
    """Return {"steel": path, "concrete_rebar": path} for whatever data exists."""
    os.makedirs(out_dir, exist_ok=True)
    out: Dict[str, str] = {}
    cols = [_hex(c) for c in PALETTE.chart_series]

    # --- structural steel tonnage -------------------------------------------
    steel = [
        ("Girders", _clean(q.get("steel_girders_wt_total"))),
        ("Cross bracing", _clean(q.get("bracing_top_wt_total")) + _clean(q.get("bracing_bot_wt_total"))
         + _clean(q.get("bracing_diag_wt_total"))),
        ("End diaphragms", _clean(q.get("end_diaphragm_wt_total"))),
    ]
    if any(v > 0 for _, v in steel):
        try:
            with plt.rc_context(CHART.rc_params()):
                fig, ax = plt.subplots(figsize=(CHART.half_height[0], CHART.half_height[1]))
                bars = ax.bar([s[0] for s in steel], [s[1] for s in steel], width=CHART.bar_width,
                              color=cols[:3], zorder=3)
                top = max(v for _, v in steel) * 1.18
                ax.set_ylim(0, top)
                for b, (_, v) in zip(bars, steel):
                    ax.text(b.get_x() + b.get_width() / 2, v + top * 0.015, f"{v:.2f} MT", ha="center",
                            va="bottom", fontsize=CHART.font_size - 0.5, fontweight="bold")
                ax.set_ylabel("Structural steel (MT)")
                ax.set_title("Structural Steel Tonnage", loc="left")
                p = os.path.join(out_dir, "mat_steel.png").replace("\\", "/")
                fig.savefig(p)
                plt.close(fig)
                out["steel"] = p
        except Exception as exc:
            logger.warning("Steel chart failed: %s", exc)

    # --- concrete volume vs reinforcement weight (dual axis) ----------------
    conc = _clean(q.get("concrete_deck_vol_total"))
    reb = _clean(q.get("rebar_deck_wt_total"))
    if conc > 0 or reb > 0:
        try:
            with plt.rc_context(CHART.rc_params()):
                fig, ax1 = plt.subplots(figsize=(CHART.half_height[0] * 0.8, CHART.half_height[1]))
                ax2 = ax1.twinx()
                ax2.spines["right"].set_visible(True)
                ax2.grid(False)
                b1 = ax1.bar([0], [conc], width=0.5, color=cols[1], zorder=3)
                b2 = ax2.bar([1], [reb], width=0.5, color=cols[0], zorder=3)
                ax1.set_xlim(-0.6, 1.6)
                ax1.set_ylim(0, max(conc, 1e-9) * 1.2)
                ax2.set_ylim(0, max(reb, 1e-9) * 1.2)
                ax1.set_xticks([0, 1])
                ax1.set_xticklabels(["Concrete (deck slab)", "Reinforcement steel"])
                ax1.set_ylabel("Concrete volume (m³)", color=cols[1])
                ax2.set_ylabel("Reinforcement weight (MT)", color=cols[0])
                ax1.text(0, conc * 1.02, f"{conc:.2f} m³", ha="center", va="bottom",
                         fontsize=CHART.font_size - 0.5, fontweight="bold")
                ax2.text(1, reb * 1.02, f"{reb:.2f} MT", ha="center", va="bottom",
                         fontsize=CHART.font_size - 0.5, fontweight="bold")
                ax1.set_title("Concrete Volume vs Reinforcement Steel Weight", loc="left")
                p = os.path.join(out_dir, "mat_concrete_rebar.png").replace("\\", "/")
                fig.savefig(p)
                plt.close(fig)
                out["concrete_rebar"] = p
        except Exception as exc:
            logger.warning("Concrete/rebar chart failed: %s", exc)
    return out
