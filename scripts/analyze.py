#!/usr/bin/env python3
"""Analysis + figures for all sweeps. Regenerates everything from results/<sweep>/results.csv.

Usage: python scripts/analyze.py [sweep ...]     (default: every sweep with a results.csv)
Outputs: results/figures/*.png|pdf and results/tables/*.csv

Metrics
  slowdown      = runtime / runtime(all-local, same trace & system params)
  vs_static     = runtime / runtime(static, same trace, system, tracker)   (<1 = faster than static)
  reference     = per-point minimum runtime over {static, every reactive future-knowledge variant
                  (REFERENCE_FAMILY), every online policy with the exact tracker} (D-014). It is
                  never slower than static or than any exact-tracker policy.
  gap_closed    = (T_static - T_policy) / (T_static - T_reference)   (1 = matches the reference; only
                  where the reference beats static by >= MIN_GAP)
  gap_closed_gm = (1 - gmean(vs_static)) / (1 - gmean(T_reference / T_static)) over SPEC: the summary
                  used in tables/figures (a mean of per-trace ratios is dominated by traces with a tiny gap)
  Rows "oracle (reactive)" / "oracle (prefetch)" are the envelopes over the reactive / all
  future-knowledge variants (reactive envelope includes static); individual variants are summarized in
  results/tables/<sweep>_fk_winners.csv.
Figure style (author preference, modeled on ASPLOS/MICRO print figures, e.g. M5): Times-like serif text matching the
IEEE body, closed black frame with inward ticks, light horizontal grid, classic print palette with one marker shape
per series (readable in grayscale), fixed categorical order, single y-axis, diverging blue/red with white midpoint.
"""
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.lines  # noqa: E402,F401
import matplotlib.ticker  # noqa: E402,F401
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = Path(os.environ.get("TIERSIM_RESULTS", ROOT / "results"))   # override: analyze a results snapshot
FIG = RES / "figures"
TAB = RES / "tables"
MIN_GAP = 0.01

# ---- palette and style: classic print look (author preference, cf. M5 / ASPLOS'25 figures) ----
SERIES = ["#4F81BD", "#C0504D", "#9BBB59", "#8064A2", "#4BACC6", "#F79646", "#1F497D", "#7F7F7F"]
MARKERS = ["o", "s", "^", "x", "D", "v", "*", "+"]      # one shape per series, so lines survive grayscale print
INK, INK2, GRID, AXIS = "#000000", "#404040", "#d9d9d9", "#595959"
DIVERGING = LinearSegmentedColormap.from_list("blue_white_red", ["#2166ac", "#92c5de", "#f7f7f7", "#f4a582", "#b2182b"])


def _mk(color):
    """Marker that belongs to a series color (falls back to a circle)."""
    return dict(zip(SERIES, MARKERS)).get(color, "o")


plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Liberation Serif", "Times New Roman", "DejaVu Serif", "DejaVu Sans"],
    "mathtext.fontset": "stix", "font.size": 9, "text.color": INK,
    "axes.edgecolor": INK, "axes.linewidth": 0.6, "axes.labelcolor": INK, "axes.titlesize": 9,
    "axes.titleweight": "normal", "axes.titlecolor": INK, "axes.spines.top": True, "axes.spines.right": True,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.5, "grid.linestyle": "-",
    "axes.axisbelow": True,
    "xtick.color": INK, "ytick.color": INK, "xtick.direction": "in", "ytick.direction": "in",
    "xtick.major.size": 2.5, "ytick.major.size": 2.5, "xtick.minor.size": 1.5, "ytick.minor.size": 1.5,
    "xtick.major.width": 0.5, "ytick.major.width": 0.5, "xtick.top": False, "ytick.right": False,
    "legend.frameon": False, "legend.fontsize": 8, "legend.handlelength": 2.0,
    "lines.linewidth": 1.0, "lines.markersize": 3.5, "lines.markeredgewidth": 0.8,
    "patch.linewidth": 0.4, "figure.dpi": 110, "savefig.dpi": 300, "savefig.bbox": "tight",
    "pdf.fonttype": 42, "ps.fonttype": 42,   # embed TrueType, not Type 3 (IEEE PDF eXpress)
})
# Figure conventions (author preference): vector PDF; one file per panel ({name}_a.pdf, ...), combined in LaTeX
# with subfigures; no in-plot titles (the subcaption names the panel); legends above the plot, <= 4 columns:
# per panel when series differ, otherwise one shared strip {name}_legend.pdf above the subfigures.
SMALL = {"font.size": 7, "axes.labelsize": 7, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "legend.fontsize": 6.5,
         # fixed canvas per panel (no tight bbox), so equal-size panels scale identically in LaTeX
         "figure.constrained_layout.use": True, "savefig.bbox": "standard"}

WL = {"602.gcc_s-734B": "gcc", "603.bwaves_s-3699B": "bwaves", "605.mcf_s-665B": "mcf",
      "619.lbm_s-4268B": "lbm", "620.omnetpp_s-874B": "omnetpp", "623.xalancbmk_s-700B": "xalancbmk",
      "649.fotonik3d_s-1176B": "fotonik3d", "654.roms_s-842B": "roms",
      # held-out traces (D-025): never used to derive E5 / the classes / the guard
      "607.cactuBSSN_s-2421B": "cactuBSSN*", "621.wrf_s-575B": "wrf*", "627.cam4_s-490B": "cam4*",
      "628.pop2_s-17B": "pop2*", "657.xz_s-3167B": "xz*", "602.gcc_s-2226B": "gcc-2226*",
      "605.mcf_s-1554B": "mcf-1554*", "620.omnetpp_s-141B": "omnetpp-141*",
      # second held-out set (D-029): selected by rule, predictions frozen before simulation
      "433.milc-127B": "milc06†", "450.soplex-247B": "soplex06†", "459.GemsFDTD-1169B": "GemsFDTD06†",
      "462.libquantum-1343B": "libquantum06†", "482.sphinx3-1100B": "sphinx306†",
      "619.lbm_s-2676B": "lbm-2676†", "627.cam4_s-573B": "cam4-573†", "607.cactuBSSN_s-3477B": "cactuBSSN-3477†",
      "zipf_s1.0": "zipf (syn)", "phase4_s1.0": "phase (syn)", "scan": "scan (syn)"}
SPEC = [v for k, v in WL.items() if "(syn)" not in v]


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):   # no timestamps in the metadata, so unchanged figures stay byte-identical
        fig.savefig(FIG / f"{name}.{ext}", metadata={"CreationDate": None} if ext == "pdf" else {"Software": None})
    plt.close(fig)
    print(f"  fig  {name}")


def _ncol(n):
    """At most 4 legend columns, rows balanced (5 -> 3+2, 6 -> 3+3, 7 -> 4+3)."""
    return n if n <= 4 else int(np.ceil(n / np.ceil(n / 4)))


def top_legend(ax, handles=None, labels=None, ncol=None, **kw):
    """Legend above the axes, spanning its width, outside the data area."""
    if handles is None:
        handles, labels = ax.get_legend_handles_labels()
    if labels:
        ax.legend(handles, labels, loc="lower left", bbox_to_anchor=(0, 1.02, 1, 0), mode="expand",
                  ncol=min(4, ncol or _ncol(len(labels))), borderaxespad=0, handlelength=1.8, columnspacing=1.0, **kw)


def legend_strip(handles, labels, name, width=7.0):
    """Shared legend of a multi-panel figure as its own PDF, placed above the subfigures in LaTeX."""
    nc = _ncol(len(labels))
    with plt.rc_context({"savefig.bbox": "tight", "figure.constrained_layout.use": False}):
        fig = plt.figure(figsize=(width, 0.22 * np.ceil(len(labels) / nc) + 0.08))
        fig.legend(handles, labels, loc="center", ncol=nc, handlelength=2.2, columnspacing=1.6)
        save(fig, f"{name}_legend")   # cropped to the legend; include at natural size (same font as panels)


def table(df, name):
    TAB.mkdir(parents=True, exist_ok=True)
    df.to_csv(TAB / f"{name}.csv", index=False)
    print(f"  tab  {name}")


def gmean(x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x) & (x > 0)]
    return float(np.exp(np.log(x).mean())) if x.size else np.nan


def label_policy(r):
    k = r["pol.policy"]
    mm = r.get("pol.max_moves", np.inf)
    lim = "" if pd.isna(mm) or np.isinf(mm) else f", ≤{int(mm)}/ep"
    if k == "count":
        return f"count (t={int(r['pol.threshold'])}{lim})"
    if k == "recency":
        return f"recency{(' (' + lim[2:] + ')') if lim else ''}"
    if k == "breakeven":
        h, H = r.get("pol.hysteresis", 0), r.get("pol.horizon", 4)
        s = "break-even"
        if h and h > 0:
            s += f" h={h:g}"
        if H != 4:
            s += f" H={H:g}"
        return s + _dead_zone(r)
    if k == "bw_throttled":
        return "BW-throttled" + _dead_zone(r)
    if k == "yield_guard":
        return _guard_label(r)
    if k == "offline":
        return "offline plan (R)" if r.get("pol.reactive") in (True, "True", 1) else "offline plan (P)"
    if k == "oracle":
        R = "R" if r.get("pol.reactive", True) in (True, "True", 1) else "P"
        sf = r.get("pol.spare_fraction", np.nan)
        bw = "" if pd.isna(sf) else " bw"
        return f"FK-{R} H={int(r.get('pol.horizon', 4))}{bw}"
    return k


def _guard_label(r):
    """yield_guard (D-026): 'guard W8 ε [base label]'."""
    base = {k[len("pol.base_"):]: v for k, v in r.items() if isinstance(k, str) and k.startswith("pol.base_")}
    b = label_policy(pd.Series({f"pol.{k}": v for k, v in base.items()}))
    e = " ε" if r.get("pol.exposure") in (True, "True", 1) else ""
    e += " dd" if r.get("pol.dedupe") in (True, "True", 1) else ""
    e += " bo" if r.get("pol.backoff") in (True, "True", 1) else ""
    return f"guard W{int(r['pol.window'])}{e} [{b}]"


def _dead_zone(r):
    """Label suffix for the low-rate dead zone (c2_deadzone): soft offset δ or hard floor r0."""
    o, f = r.get("pol.rate_offset", np.nan), r.get("pol.rate_floor", np.nan)
    s = "" if pd.isna(o) or not o else f" δ={o:g}"
    return s + ("" if pd.isna(f) or not f else f" r0={f:g}")


def label_tracker(r):
    ro = r.get("trk.reads_only", False)
    lab = _label_tracker(r)
    return lab + " reads" if ro in (True, "True", 1) else lab   # D-022: tracker sees reads only


def _label_tracker(r):
    k = r.get("trk.tracker", "exact")
    if k == "exact":
        cap, sp = r.get("trk.count_cap", np.nan), r.get("trk.sample_period", np.nan)
        if not pd.isna(sp) and sp > 1:
            return f"exact 1/{int(sp)} s{int(r.get('trk.seed', 0))}"
        return "exact" if pd.isna(cap) else f"exact cap{int(cap)}"
    if k == "counter":
        b = r.get("trk.counter_bits", np.nan)
        tr = r.get("trk.truncate", True)
        nt = " float" if tr in (False, "False", 0) else ""
        return f"counter {'∞' if pd.isna(b) else int(b)}b/A{int(r['trk.aging_epochs'])}{nt}"
    return f"hw {int(r['trk.entries'])}e/{int(r['trk.counter_bits'])}b/A{int(r['trk.aging_epochs'])}"


def load(sweep):
    df = pd.read_csv(RES / sweep / "results.csv")
    if "error" in df and df["error"].astype("string").fillna("").ne("").any():
        print(f"  WARNING {sweep}: {df['error'].fillna('').ne('').sum()} failed runs dropped")
        df = df[df["error"].astype("string").fillna("") == ""]
    df["workload"] = df["trace"].map(WL).fillna(df["trace"])
    sys_cols = [c for c in df.columns if c.startswith("sys.")]
    key = [c for c in sys_cols if c != "sys.local_ratio"]
    ideal = df[df["is_ideal"] == 1][["trace"] + key + ["runtime_ns"]].rename(columns={"runtime_ns": "ideal_ns"})
    d = df[df["is_ideal"] == 0].merge(ideal, on=["trace"] + key, how="left")
    d["slowdown"] = d["runtime_ns"] / d["ideal_ns"]
    d["policy"] = d.apply(label_policy, axis=1)
    d["tracker"] = d.apply(label_tracker, axis=1)
    grp = ["trace"] + sys_cols + ["tracker"]
    pt = ["trace"] + sys_cols
    d = _add_envelopes(d, pt, sweep)
    # policy == "static" too: envelope rows copied from a static row keep pol.policy "static" (I-021)
    st = d[(d["pol.policy"] == "static") & (d["policy"] == "static")][grp + ["runtime_ns"]].rename(columns={"runtime_ns": "static_ns"})
    # reference (D-014): best reactive candidate per point; prefetching members are excluded
    ex = d[(d["tracker"] == "exact") & ~d["policy"].isin(["oracle (prefetch)", "offline plan (P)"])]
    ref = ex.groupby(pt, dropna=False)["runtime_ns"].min().rename("ref_ns").reset_index()
    d = d.merge(st, on=grp, how="left").merge(ref, on=pt, how="left")
    d["vs_static"] = d["runtime_ns"] / d["static_ns"]
    gap = d["static_ns"] - d["ref_ns"]
    ok = gap > MIN_GAP * d["static_ns"]
    d["gap_closed"] = np.where(ok, (d["static_ns"] - d["runtime_ns"]) / gap.where(ok), np.nan)
    d["ref_vs_static"] = d["ref_ns"] / d["static_ns"]
    return d


def gap_gm(g):
    """Aggregate fraction of the reference's gain captured (geomean-based, see module doc)."""
    den = 1 - gmean(g["ref_vs_static"])
    return (1 - gmean(g["vs_static"])) / den if den > MIN_GAP else np.nan


def _add_envelopes(d, pt, sweep):
    """Replace individual future-knowledge (FK) rows by two envelope rows per point:
    'oracle (reactive)' = best of static + FK-R variants; 'oracle (prefetch)' = best of that + FK-P."""
    fk = d["policy"].str.startswith("FK-")
    if not fk.any():
        return d
    ex = d[d["tracker"] == "exact"]
    rows = []
    for lab, mask in (("oracle (reactive)", ex["policy"].str.startswith("FK-R") | (ex["pol.policy"] == "static")),
                      ("oracle (prefetch)", ex["policy"].str.startswith("FK-") | (ex["pol.policy"] == "static"))):
        c = ex[mask]
        best = c.loc[c.groupby(pt, dropna=False)["runtime_ns"].idxmin()].copy()
        best["envelope_member"] = best["policy"]
        best["policy"] = lab
        rows.append(best)
    env = pd.concat(rows)
    w = env.copy()
    w["workload"] = w["trace"].map(WL).fillna(w["trace"])
    win = w.groupby(["policy", "envelope_member"]).size().rename("points_won").reset_index()
    table(win, f"{sweep}_fk_winners")
    return pd.concat([d[~fk], env], ignore_index=True)


def policy_order(d):
    pref = ["static", "count (t=2)", "count (t=2, ≤256/ep)", "recency (≤256/ep)", "break-even",
            "break-even h=0.5", "BW-throttled", "oracle (reactive)", "oracle (prefetch)"]
    have = list(dict.fromkeys(d["policy"]))
    return [p for p in pref if p in have] + [p for p in have if p not in pref]


def wl_order(d):
    return [w for w in WL.values() if w in set(d["workload"])]


# ---------------------------------------------------------------- C1 main
def c1_main(d, prefix="c1_main"):
    d = d[d["tracker"] == "exact"]
    pols, wls = policy_order(d), wl_order(d)
    for lr in sorted(d["sys.local_ratio"].unique()):
        sub = d[d["sys.local_ratio"] == lr]
        M = sub.pivot_table(index="policy", columns="workload", values="vs_static").reindex(index=pols, columns=wls)
        g = sub[sub["workload"].isin(SPEC)].groupby("policy")["vs_static"].apply(gmean).reindex(pols)
        M["geomean SPEC"] = g
        T = M.copy()
        ss = sub[sub["workload"].isin(SPEC)]
        T["gap closed SPEC"] = pd.Series({p: gap_gm(g) for p, g in ss.groupby("policy")}, dtype=float).reindex(pols)
        table(T.reset_index(), f"{prefix}_vs_static_lr{lr:g}")
        S = sub.pivot_table(index="policy", columns="workload", values="slowdown").reindex(index=pols, columns=wls)
        S["geomean SPEC"] = sub[sub["workload"].isin(SPEC)].groupby("policy")["slowdown"].apply(gmean).reindex(pols)
        table(S.reset_index(), f"{prefix}_slowdown_lr{lr:g}")
        fig, ax = plt.subplots(figsize=(1.0 + 0.72 * M.shape[1], 0.9 + 0.36 * M.shape[0]))
        V = np.log2(M.values.astype(float))
        lim = max(0.05, np.nanmax(np.abs(V)))
        ax.imshow(V, cmap=DIVERGING, norm=TwoSlopeNorm(0, -lim, lim), aspect="auto")
        ax.grid(False)
        ax.set_xticks(range(M.shape[1]), M.columns, rotation=35, ha="right")
        ax.set_yticks(range(M.shape[0]), M.index)
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                v = M.values[i, j]
                if np.isfinite(v):
                    ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=7,
                            color="#ffffff" if abs(np.log2(v)) > 0.6 * lim else INK)
        ax.axvline(M.shape[1] - 1.5, color="#ffffff", lw=3)
        for s in ax.spines.values():
            s.set_visible(False)
        save(fig, f"{prefix}_heatmap_lr{lr:g}")


def c1_capacity(d):
    d = d[d["tracker"] == "exact"]
    show = [p for p in ["static", "break-even", "oracle (reactive)"] if p in set(d["policy"])]
    wls = wl_order(d)
    n = len(wls)
    cols = 4
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(3.0 * cols, 2.2 * rows), sharex=True, squeeze=False)
    for ax, w in zip(axes.flat, wls):
        sub = d[d["workload"] == w]
        for k, p in enumerate(show):
            s = sub[sub["policy"] == p].sort_values("sys.local_ratio")
            ax.plot(s["sys.local_ratio"], s["slowdown"], marker=_mk(SERIES[k]), color=SERIES[k], label=p)
            if len(s):
                ax.annotate(p.split(" (")[0], (s["sys.local_ratio"].iloc[-1], s["slowdown"].iloc[-1]),
                            xytext=(4, 0), textcoords="offset points", fontsize=7, color=INK2, va="center")
        ax.set_title(w, loc="left")
        ax.set_xlim(0.05, 0.68)
    for ax in axes.flat[n:]:
        ax.set_visible(False)
    for ax in axes[:, 0]:
        ax.set_ylabel("slowdown vs all-local")
    for ax in axes[-1, :]:
        ax.set_xlabel("local capacity / footprint")
    axes.flat[0].legend(loc="upper right")
    fig.suptitle("Effect of local-tier capacity", x=0.01, ha="left", fontweight="bold", color=INK)
    fig.tight_layout()
    save(fig, "c1_capacity")


# ---------------------------------------------------------------- C1 hysteresis
def c1_hysteresis(d):
    d = d[(d["tracker"] == "exact") & (d["pol.policy"] == "breakeven")]
    d = d[d.get("pol.horizon", 4) == 4]
    rows = []
    for (lr, h), s in d.groupby(["sys.local_ratio", "pol.hysteresis"]):
        spec = s[s["workload"].isin(SPEC)]
        rows.append(dict(local_ratio=lr, h=h, vs_static_gmean=gmean(spec["vs_static"]),
                         gap_closed_gm=gap_gm(spec), ref_vs_static_gmean=gmean(spec["ref_vs_static"]),
                         migrations=spec["migrations"].sum(),
                         pingpong=spec["pingpong"].sum()))
    t = pd.DataFrame(rows)
    table(t, "c1_hysteresis")
    cols = [("vs_static_gmean", "runtime vs static"), ("migrations", "migrations"),
            ("pingpong", "ping-pong demotions")]
    with plt.rc_context(SMALL):
        for i, (col, yl) in enumerate(cols):
            fig, ax = plt.subplots(figsize=(2.3, 1.7))
            for k, lr in enumerate(sorted(t["local_ratio"].unique())):
                s = t[t["local_ratio"] == lr].sort_values("h")
                ax.plot(s["h"], s[col], marker=_mk(SERIES[k]), ms=3, color=SERIES[k], label=f"local {lr:.0%}")
            if col == "vs_static_gmean":
                ax.axhline(1, color=AXIS, lw=1)
            ax.set_xlabel("hysteresis h")
            ax.set_ylabel(yl)
            save(fig, f"c1_hysteresis_{'abc'[i]}")
        legend_strip(*ax.get_legend_handles_labels(), "c1_hysteresis")


# ---------------------------------------------------------------- C1 sensitivity
SENS = {"sys.remote_latency_ns": ("CXL latency (ns)", 250), "sys.remote_bw_gbps": ("CXL bandwidth (GB/s)", 20),
        "sys.mig_fixed_ns": ("fixed migration cost (ns)", 2000), "sys.page_bytes": ("page size", 4096),
        "sys.epoch_ns": ("epoch length", 1e6), "sys.beta": ("queueing β", 0.5),
        "sys.demote_blocking": ("demotion blocking", False)}


def c1_sensitivity(d):
    d = d[d["tracker"] == "exact"]
    pols = [p for p in ["count (t=2, ≤256/ep)", "break-even", "break-even h=0.5", "BW-throttled", "oracle (reactive)"]
            if p in set(d["policy"])]
    base = {c: v for c, (_, v) in SENS.items() if c in d}
    rows = []
    for c, (lab, dv) in SENS.items():
        if c not in d:
            continue
        others = {k: v for k, v in base.items() if k != c}
        m = np.ones(len(d), dtype=bool)
        for k, v in others.items():
            m &= (d[k].astype(str) == str(v)) if isinstance(v, bool) else np.isclose(d[k].astype(float), float(v))
        s = d[m]
        for (val, p), g in s.groupby([c, "policy"]):
            spec = g[g["workload"].isin(SPEC)]
            rows.append(dict(param=lab, value=val, policy=p, vs_static_gmean=gmean(spec["vs_static"]),
                             slowdown_gmean=gmean(spec["slowdown"]), migrations=spec["migrations"].sum()))
    t = pd.DataFrame(rows)
    table(t, "c1_sensitivity")
    params = list(dict.fromkeys(t["param"]))

    def _sens_tick(prm, v):
        if str(v) in ("True", "False"):
            return str(v)
        f = float(v)
        if prm.startswith("page size"):
            return f"{f / 1024:g} KB" if f < 2**20 else f"{f / 2**20:g} MB"
        if prm.startswith("epoch"):
            return f"{f / 1e3:g} µs" if f < 1e6 else f"{f / 1e6:g} ms"
        return f"{f:g}"
    with plt.rc_context(SMALL):
        for i, prm in enumerate(params):
            fig, ax = plt.subplots(figsize=(1.75, 1.5))
            s = t[t["param"] == prm]
            vals = sorted(s["value"].unique(), key=lambda x: float(x) if str(x) not in ("True", "False") else (str(x) == "True"))
            x = np.arange(len(vals))
            for k, p in enumerate([p for p in pols if p != "static"]):
                y = [s[(s["value"] == v) & (s["policy"] == p)]["vs_static_gmean"].mean() for v in vals]
                ax.plot(x, y, marker=_mk(SERIES[k]), ms=3, color=SERIES[k], label=p)
            ax.axhline(1, color=AXIS, lw=1)
            ax.set_xticks(x, [_sens_tick(prm, v) for v in vals], fontsize=6)
            ax.set_xlabel(prm)
            ax.set_ylabel("runtime vs static")
            save(fig, f"c1_sensitivity_{'abcdefgh'[i]}")
        legend_strip(*ax.get_legend_handles_labels(), "c1_sensitivity")


# ---------------------------------------------------------------- C2 tracker budget
def c2_tracker(d):
    for C in sorted(d["sys.mig_fixed_ns"].unique()):
        _c2_tracker(d[d["sys.mig_fixed_ns"] == C], C)


def _c2_tracker(d, C):
    suffix = "" if C == 2000 else f"_mig{C:g}ns"
    d = d.copy()
    d["storage_KiB"] = d.get("trk.storage_bits", np.nan) / 8 / 1024
    rows = []
    for (pol, trk), g in d.groupby(["policy", "tracker"]):
        spec = g[g["workload"].isin(SPEC)]
        r = g.iloc[0]
        rows.append(dict(policy=pol, tracker=trk, entries=r.get("trk.entries"), bits=r.get("trk.counter_bits"),
                         aging=r.get("trk.aging_epochs"), storage_KiB=r["storage_KiB"],
                         gap_closed_gm=gap_gm(spec), vs_static_gmean=gmean(spec["vs_static"]),
                         migrations=spec["migrations"].sum()))
    t = pd.DataFrame(rows)
    table(t, "c2_tracker" + suffix)
    for pol in [p for p in ["break-even", "break-even h=0.5", "count (t=2, ≤256/ep)"] if p in set(t["policy"])]:
        s = t[(t["policy"] == pol)]
        exact = s[s["tracker"] == "exact"]["gap_closed_gm"]
        hw = s[s["tracker"] != "exact"]
        agings = sorted(hw["aging"].dropna().unique())
        base = "c2_tracker_" + pol.replace(" ", "_").replace("(", "").replace(")", "").replace(",", "").replace("≤", "le").replace("/", "per").replace("=", "") + suffix
        lo = min(hw["gap_closed_gm"].min(), *(exact.tolist() or [0]), 0) - 0.05
        hi = max(hw["gap_closed_gm"].max(), *(exact.tolist() or [0]), 0) + 0.05
        with plt.rc_context(SMALL):
            for i, A in enumerate(agings):
                fig, ax = plt.subplots(figsize=(1.7, 1.6))
                for k, b in enumerate(sorted(hw["bits"].unique())):
                    q = hw[(hw["aging"] == A) & (hw["bits"] == b)].sort_values("storage_KiB")
                    ax.plot(q["storage_KiB"], q["gap_closed_gm"], marker=_mk(SERIES[k]), ms=3, color=SERIES[k],
                            label=f"{int(b)}-bit counters")
                ax.axhline(0, color=AXIS, lw=1)
                if len(exact):
                    ax.axhline(float(exact.iloc[0]), color=INK2, lw=1, ls="--", label="exact counting")
                ax.set_xscale("log")
                ax.set_ylim(lo, hi)
                ax.set_xlabel("tracker storage (KiB)")
                if i == 0:
                    ax.set_ylabel("fraction of reference gain")
                save(fig, f"{base}_{'abcdefgh'[i]}")
            legend_strip(*ax.get_legend_handles_labels(), base, width=3.5)


ABL_FAMILIES = ["exact", "exact cap", "counter", "hw"]   # fixed categorical order -> SERIES[0..3]
ABL_FAMILY_LABEL = {"exact": "exact EWMA", "exact cap": "exact EWMA, per-epoch count capped",
                    "counter": "per-page counter (no table limit)", "hw": "HW table (set-assoc., 8 ways)"}


def _abl_family(t):
    return "exact cap" if t.startswith("exact cap") else t.split(" ")[0]


def c2_ablation(d):
    """I-018: decompose HW tracker vs exact counting into aging form, saturation, and table size."""
    d = d[d["policy"].str.startswith("break-even")].copy()
    rows = []
    for (C, pol, trk), g in d.groupby(["sys.mig_fixed_ns", "policy", "tracker"]):
        spec = g[g["workload"].isin(SPEC)]
        r = g.iloc[0]
        rows.append(dict(mig_fixed_ns=C, policy=pol, tracker=trk, family=_abl_family(trk),
                         entries=r.get("trk.entries"), bits=r.get("trk.counter_bits"),
                         aging=r.get("trk.aging_epochs"), count_cap=r.get("trk.count_cap"),
                         gap_closed_gm=gap_gm(spec), vs_static_gmean=gmean(spec["vs_static"]),
                         migrations=spec["migrations"].sum(), pingpong=spec["pingpong"].sum()))
    t = pd.DataFrame(rows)
    table(t, "c2_ablation")
    # per-trace view (break-even, 0.5 us): where do the differences come from?
    q = d[(d["sys.mig_fixed_ns"] == 500) & (d["policy"] == "break-even") & d["workload"].isin(SPEC)]
    table(q.pivot_table(index="tracker", columns="workload", values="vs_static").reset_index(), "c2_ablation_pertrace_mig500ns")
    for C in sorted(t["mig_fixed_ns"].unique()):
        s = t[t["mig_fixed_ns"] == C]
        pols = [p for p in ["break-even", "break-even h=0.5"] if p in set(s["policy"])]
        order = (s[s["policy"] == pols[0]]
                 .assign(fo=lambda x: x["family"].map(ABL_FAMILIES.index),
                         eo=lambda x: x["entries"].fillna(0), bo=lambda x: x["bits"].fillna(99),
                         co=lambda x: x["count_cap"].fillna(1e9))
                 .sort_values(["fo", "eo", "aging", "bo", "co"])["tracker"].tolist())
        y = {trk: i for i, trk in enumerate(order)}
        fig, axes = plt.subplots(1, len(pols), figsize=(4.4 * len(pols), 0.2 * len(order) + 1.4),
                                 sharey=True, squeeze=False)
        for ax, pol in zip(axes[0], pols):
            p = s[s["policy"] == pol]
            for k, fam in enumerate(ABL_FAMILIES):
                f = p[p["family"] == fam]
                ax.scatter(f["gap_closed_gm"], f["tracker"].map(y), s=36, color=SERIES[k],
                           edgecolor="white", linewidth=1.5, zorder=3, label=ABL_FAMILY_LABEL[fam])
            ex = p[p["tracker"] == "exact"]["gap_closed_gm"]
            if len(ex):
                ax.axvline(float(ex.iloc[0]), color=INK2, lw=1, ls="--", zorder=1)
                ax.text(float(ex.iloc[0]), 1.0, " exact counting", transform=ax.get_xaxis_transform(),
                        fontsize=7, color=INK2, va="bottom", ha="left")
            ax.axvline(0, color=AXIS, lw=1, zorder=1)
            ax.set_title(pol, loc="left")
            ax.set_xlabel("fraction of reference gain (geomean SPEC)")
            ax.grid(axis="y", visible=False)
        axes[0, 0].set_yticks(range(len(order)), order, fontsize=7)
        axes[0, 0].invert_yaxis()
        h, l = axes[0, 0].get_legend_handles_labels()
        fig.legend(h, l, loc="lower center", ncol=2, bbox_to_anchor=(0.5, 0))
        fig.suptitle(f"What makes the HW tracker differ from exact counting? (fixed migration cost {C / 1000:g} µs)",
                     x=0.01, ha="left", fontweight="bold", color=INK)
        fig.tight_layout(rect=(0, 0.6 / (0.2 * len(order) + 1.4), 1, 1))
        save(fig, f"c2_ablation_mig{C:g}ns")


def _vs_static_gm(g):
    s = g[g["workload"].isin(SPEC)]
    return pd.Series(dict(vs_static_gmean=gmean(s["vs_static"]), gap_closed_gm=gap_gm(s),
                          ref_vs_static_gmean=gmean(s["ref_vs_static"]),
                          migrations=s["migrations"].sum(), pingpong=s["pingpong"].sum()))


def c2_deadzone(d):
    """F-020 follow-up: explicit low-rate dead zone (soft offset δ / hard floor r0) in break-even."""
    d = d[d["pol.policy"].isin(["breakeven", "bw_throttled"])].copy()
    for c in ("pol.rate_offset", "pol.rate_floor"):
        d[c] = d[c].fillna(0) if c in d else 0.0
    d["pol.hysteresis"] = d["pol.hysteresis"].fillna(0)
    d["form"] = np.where(d["pol.rate_floor"] > 0, "hard", np.where(d["pol.rate_offset"] > 0, "soft", "none"))
    d["threshold"] = d["pol.rate_floor"] + d["pol.rate_offset"]
    keys = ["sys.mig_fixed_ns", "pol.policy", "pol.hysteresis", "tracker", "form", "threshold", "policy"]
    t = d.groupby(keys, dropna=False).apply(_vs_static_gm, include_groups=False).reset_index()
    table(t, "c2_deadzone")
    q = d[(d["pol.policy"] == "breakeven") & d["workload"].isin(SPEC)]
    table(q.pivot_table(index=["sys.mig_fixed_ns", "tracker", "policy"], columns="workload",
                        values="vs_static").reset_index(), "c2_deadzone_pertrace")
    be = t[t["pol.policy"] == "breakeven"]
    xs = sorted(be["threshold"].unique())
    series = [("exact", "soft", 0.0, "exact, soft δ, h=0"), ("exact", "hard", 0.0, "exact, hard r0, h=0"),
              ("exact", "soft", 0.5, "exact, soft δ, h=0.5"), ("exact", "hard", 0.5, "exact, hard r0, h=0.5")]
    hw = [x for x in be["tracker"].unique() if x.startswith("hw")]
    if hw:
        series.append((hw[0], "soft", 0.0, "HW tracker (truncating), soft δ, h=0"))
    Cs = sorted(be["sys.mig_fixed_ns"].unique())
    fig, axes = plt.subplots(1, len(Cs), figsize=(4.6 * len(Cs), 3.4), squeeze=False)
    for ax, C in zip(axes[0], Cs):
        b = be[be["sys.mig_fixed_ns"] == C]
        for k, (trk, form, h, lab) in enumerate(series):
            base = b[(b["tracker"] == trk) & (b["form"] == "none") & (b["pol.hysteresis"] == h)]
            line = b[(b["tracker"] == trk) & (b["form"] == form) & (b["pol.hysteresis"] == h)]
            line = pd.concat([base, line]).sort_values("threshold")
            ax.plot([xs.index(x) for x in line["threshold"]], line["vs_static_gmean"], marker="o", ms=4,
                    lw=2, color=SERIES[k], ls="--" if trk != "exact" else "-", label=lab)
        ref = float(b["ref_vs_static_gmean"].iloc[0])
        ax.axhline(1, color=AXIS, lw=1)
        ax.axhline(ref, color=INK2, lw=1, ls=":")
        ax.text(len(xs) - 1, ref, "reference ", fontsize=7, color=INK2, ha="right", va="bottom")
        ax.text(len(xs) - 1, 1, "static ", fontsize=7, color=INK2, ha="right", va="bottom")
        ax.set_xticks(range(len(xs)), [f"{x:g}" for x in xs])
        ax.set_xlabel("dead-zone threshold (accesses/epoch)")
        ax.set_title(f"fixed migration cost {C / 1000:g} µs", loc="left")
    axes[0, 0].set_ylabel("runtime vs static (geomean SPEC)")
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=3, fontsize=7)
    fig.suptitle("Break-even with an explicit low-rate dead zone (lower is better)", x=0.01, ha="left",
                 fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0.13, 1, 1))
    save(fig, "c2_deadzone")


def c2_sampling(d):
    """I-009: host-side sampled hotness (every k-th request) vs exact vs device-side HW tracker."""
    d = d[~d["pol.policy"].isin(["static", "oracle"]) & ~d["policy"].str.startswith("oracle")].copy()
    sp = d["trk.sample_period"] if "trk.sample_period" in d else pd.Series(np.nan, index=d.index)
    d["k"] = np.where(d["trk.tracker"] == "hw", np.nan, sp.fillna(1))
    d["seed"] = d["trk.seed"].fillna(0) if "trk.seed" in d else 0
    d["signal"] = np.where(d["trk.tracker"] == "hw", "device HW tracker", "host, 1-in-k sampling")
    t = d.groupby(["sys.mig_fixed_ns", "policy", "signal", "k", "seed"], dropna=False).apply(
        _vs_static_gm, include_groups=False).reset_index()
    table(t, "c2_sampling_perseed")
    a = t.groupby(["sys.mig_fixed_ns", "policy", "signal", "k"], dropna=False).agg(
        vs_static_gmean=("vs_static_gmean", "mean"), vs_static_min=("vs_static_gmean", "min"),
        vs_static_max=("vs_static_gmean", "max"), gap_closed_gm=("gap_closed_gm", "mean"),
        ref_vs_static_gmean=("ref_vs_static_gmean", "first"), migrations=("migrations", "mean"),
        n_seeds=("seed", "nunique")).reset_index()
    table(a, "c2_sampling")
    pols = [p for p in ["break-even", "break-even h=0.5", "count (t=2, ≤256/ep)", "BW-throttled"]
            if p in set(a["policy"])]
    Cs = sorted(a["sys.mig_fixed_ns"].unique())
    fig, axes = plt.subplots(1, len(Cs), figsize=(4.6 * len(Cs), 3.4), squeeze=False)
    for ax, C in zip(axes[0], Cs):
        s = a[a["sys.mig_fixed_ns"] == C]
        for k, pol in enumerate(pols):
            p = s[(s["policy"] == pol) & (s["signal"] != "device HW tracker")].sort_values("k")
            ax.plot(p["k"], p["vs_static_gmean"], marker=_mk(SERIES[k]), ms=4, lw=2, color=SERIES[k], label=pol)
            ax.fill_between(p["k"], p["vs_static_min"], p["vs_static_max"], color=SERIES[k], alpha=0.15, lw=0)
            hwp = s[(s["policy"] == pol) & (s["signal"] == "device HW tracker")]
            if len(hwp):
                ax.scatter([8192], hwp["vs_static_gmean"], marker="D", s=30, color=SERIES[k],
                           edgecolor="white", linewidth=1.5, zorder=3)
        ref = float(s["ref_vs_static_gmean"].iloc[0])
        ax.axhline(1, color=AXIS, lw=1)
        ax.axhline(ref, color=INK2, lw=1, ls=":")
        ax.text(1, ref, " reference", fontsize=7, color=INK2, va="bottom")
        ax.text(1, 1, " static", fontsize=7, color=INK2, va="bottom")
        ax.set_xscale("log", base=2)
        ticks = [1, 4, 16, 64, 256, 1024, 4096, 8192]
        ax.set_xticks(ticks, ["exact", "4", "16", "64", "256", "1K", "4K", "HW\ntracker"])
        ax.set_xlabel("sampling period k (count every k-th request)")
        ax.set_title(f"fixed migration cost {C / 1000:g} µs", loc="left")
    axes[0, 0].set_ylabel("runtime vs static (geomean SPEC)")
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, fontsize=7)
    fig.suptitle("Sampled hotness signal (band: range over 3 sampling phases; ◆ device-side HW tracker)",
                 x=0.01, ha="left", fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    save(fig, "c2_sampling")


def linear_cost(d):
    """Cost of a run in the linear-latency model of sim/tiersim/offline.py, from its result row:
    remote stalling accesses * dL + promotions * C_mig + demotions * (copy time, or C_mig if blocking).
    Stalling = reads only when writes_stall is False (sim >= 0.2.0, D-021), else all requests."""
    dl = d["sys.remote_latency_ns"] - d["sys.local_latency_ns"]
    copy = d["sys.page_bytes"] / d["sys.remote_bw_gbps"]
    cmig = d["sys.mig_fixed_ns"] + copy
    cd = np.where(d["sys.demote_blocking"].astype(str) == "True", cmig, copy)
    n_rem = d["requests"] * (1 - d["local_frac"])
    if "remote_reads" in d and "sys.writes_stall" in d:
        n_rem = np.where(d["sys.writes_stall"].astype(str) == "False", d["remote_reads"], n_rem)
    return n_rem * dl + d["promotions"] * cmig + d["demotions"] * cd


def c1_offline(d):
    """How good is the best-known reference? Offline plans (replayed) and the linear-model lower bound."""
    pt = ["workload", "sys.local_ratio", "sys.mig_fixed_ns"]
    d = d.copy()
    d["lin_ns"] = linear_cost(d)
    keep = ["static", "oracle (reactive)", "oracle (prefetch)", "offline plan (R)", "offline plan (P)"]
    q = d[d["policy"].isin(keep)]
    w = q.pivot_table(index=pt, columns="policy", values="vs_static").reset_index()
    lin = q.pivot_table(index=pt, columns="policy", values="lin_ns")
    off = d[d["pol.policy"] == "offline"].copy()
    off["cls"] = np.where(off["policy"].str.endswith("(R)"), "R", "P")
    lb = off.pivot_table(index=pt, columns="cls", values="plan.lb")
    gap = off.pivot_table(index=pt, columns="cls", values="plan.gap")
    w = w.set_index(pt)
    for c in ("R", "P"):
        w[f"lb_{c}"] = lb[c]
        w[f"plan_gap_{c}"] = gap[c]
    # linear-model view: how far is each placement from the best possible linear cost (>= 1)
    w["lin_static_over_lbP"] = lin["static"] / lb["P"]
    w["lin_refR_over_lbR"] = lin["oracle (reactive)"] / lb["R"]
    w["lin_offR_over_lbR"] = lin["offline plan (R)"] / lb["R"]
    w["lin_offP_over_lbP"] = lin["offline plan (P)"] / lb["P"]
    w = w.reset_index()
    table(w, "c1_offline")
    spec = w[w["workload"].isin(SPEC)]
    cols = keep[1:] + ["lin_static_over_lbP", "lin_refR_over_lbR", "lin_offR_over_lbR", "lin_offP_over_lbP",
                       "plan_gap_R", "plan_gap_P"]
    summ = spec.groupby(["sys.local_ratio", "sys.mig_fixed_ns"])[cols].agg(gmean).reset_index()
    table(summ, "c1_offline_summary")
    # figure: per-trace runtime vs static at local = 25 %, both migration costs
    Cs = sorted(w["sys.mig_fixed_ns"].unique())
    fig, axes = plt.subplots(1, len(Cs), figsize=(4.6 * len(Cs), 3.4), sharey=True, squeeze=False)
    series = [("oracle (reactive)", "FK envelope, reactive (reference)"),
              ("offline plan (R)", "offline plan, reactive"),
              ("oracle (prefetch)", "FK envelope, prefetching"),
              ("offline plan (P)", "offline plan, prefetching")]
    for ax, C in zip(axes[0], Cs):
        s0 = w[(w["sys.local_ratio"] == 0.25) & (w["sys.mig_fixed_ns"] == C)].set_index("workload")
        wls = [x for x in list(WL.values()) if x in s0.index]
        x = np.arange(len(wls))
        bw = 0.2
        for k, (col, lab) in enumerate(series):
            ax.bar(x + (k - 1.5) * bw, s0.loc[wls, col] - 1, bw * 0.9, bottom=1, color=SERIES[k], label=lab)
        ax.axhline(1, color=AXIS, lw=1)
        ax.set_xticks(x, wls, rotation=45, ha="right", fontsize=7)
        ax.set_title(f"fixed migration cost {C / 1000:g} µs, local = 25 %", loc="left")
    axes[0, 0].set_ylabel("runtime vs static (lower is better)")
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, fontsize=7)
    fig.suptitle("Offline placement plans vs the future-knowledge envelope", x=0.01, ha="left",
                 fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    save(fig, "c1_offline")


C3_CFG = {  # closed-loop config name -> (Python policy label, fixed migration cost ns)
    "static": ("static", 2000), "breakeven": ("break-even", 2000), "breakeven_h0.5": ("break-even h=0.5", 2000),
    "count256": ("count (t=2, ≤256/ep)", 2000), "breakeven_mig500": ("break-even", 500),
    "breakeven_d0.5_mig500": ("break-even δ=0.5", 500)}
C3_FREQ_GHZ = 4.0   # ChampSim default core clock (scripts/gen_misstraces.sh)


def c3_closed_loop(d, suffix=""):
    """C3: closed-loop ChampSim tier model vs open-loop Python replay (same traces, capacity, policies).
    suffix "_ws": open-loop side run with writes_stall=True (sim v0.1.0 behaviour, D-021)."""
    import json
    rows = []
    for f in sorted((RES / "c3_closed").glob("*.tier.json")):
        trace, cfg = f.name[: -len(".tier.json")].split("__")
        st = RES / "c3_closed" / f"{trace}__{cfg}.stats.json"
        if not st.exists():
            continue
        # the C++ tier model prints max_moves as bare inf (not valid JSON)
        t = json.loads(f.read_text().replace(": inf", ": Infinity"))
        core = json.loads(st.read_text())[0]["roi"]["cores"][0]
        rows.append(dict(trace=trace, cfg=cfg, cycles=core["cycles"], instructions=core["instructions"],
                         runtime_ns=core["cycles"] / C3_FREQ_GHZ + t["blocking_ns"],
                         local_frac=t["local_req"] / max(t["local_req"] + t["remote_req"], 1),
                         promotions=t["promotions"], pingpong=t["pingpong"], pages=t["pages"]))
    if not rows:
        return
    c = pd.DataFrame(rows)
    c["workload"] = c["trace"].map(WL)
    base = c[c["cfg"] == "static"].set_index("trace")["runtime_ns"]
    c["vs_static_closed"] = c["runtime_ns"] / c["trace"].map(base)
    # open-loop side (c3_python): vs static at the same fixed cost; all-remote = static at local_ratio 0
    py = d.copy()
    out = []
    for _, r in c.iterrows():
        q = py[py["trace"] == r["trace"]]
        if r["cfg"] == "allremote":
            a = q[(q["sys.local_ratio"] == 0) & (q["pol.policy"] == "static") & (q["sys.mig_fixed_ns"] == 2000)]
            s = q[(q["sys.local_ratio"] == 0.25) & (q["pol.policy"] == "static") & (q["sys.mig_fixed_ns"] == 2000)]
            v = float(a["runtime_ns"].iloc[0] / s["runtime_ns"].iloc[0]) if len(a) and len(s) else np.nan
            lf = float(a["local_frac"].iloc[0]) if len(a) else np.nan
        else:
            lab, C = C3_CFG[r["cfg"]]
            m = q[(q["sys.local_ratio"] == 0.25) & (q["policy"] == lab) & (q["sys.mig_fixed_ns"] == C)]
            v = float(m["vs_static"].iloc[0]) if len(m) else np.nan
            lf = float(m["local_frac"].iloc[0]) if len(m) else np.nan
        out.append((v, lf))
    c["vs_static_open"], c["local_frac_open"] = zip(*out)
    c = c.rename(columns={"local_frac": "local_frac_closed"})
    table(c, "c3_closed_loop" + suffix)
    # ranking agreement per trace (policies only, at the same fixed cost)
    agree = []
    for (tr, C), g in c[c["cfg"] != "allremote"].assign(C=c["cfg"].map(lambda x: C3_CFG.get(x, ("", 0))[1])).groupby(["workload", "C"]):
        g = g.dropna(subset=["vs_static_open"])
        if len(g) < 2:
            continue
        ro, rc = g["vs_static_open"].rank(), g["vs_static_closed"].rank()
        same_sign = ((g["vs_static_open"] < 1) == (g["vs_static_closed"] < 1)).mean()
        agree.append(dict(workload=tr, mig_fixed_ns=C, n=len(g), spearman=ro.corr(rc),
                          same_best=g.loc[g["vs_static_open"].idxmin(), "cfg"] == g.loc[g["vs_static_closed"].idxmin(), "cfg"],
                          win_lose_agree=same_sign))
    table(pd.DataFrame(agree), "c3_rank_agreement" + suffix)
    if suffix == "_ws":
        c3_figure()


def c3_figure():
    """Two panels: open-loop (writebacks stall, v0.1 | writebacks posted, v0.2) vs closed-loop ChampSim."""
    paths = [TAB / "c3_closed_loop_ws.csv", TAB / "c3_closed_loop.csv"]
    if not all(p.exists() for p in paths):
        return
    wls = ["gcc", "lbm", "omnetpp", "fotonik3d"]
    fit = []
    with plt.rc_context(SMALL):
        for i, p in enumerate(paths):
            fig, ax = plt.subplots(figsize=(2.6, 2.3))
            c = pd.read_csv(p)
            c = c[c["cfg"] != "static"]
            lo, hi = 0.75, 1.55
            ax.fill_between([lo, 1], lo, 1, color=GRID, alpha=0.5, lw=0, zorder=0)
            ax.fill_between([1, hi], 1, hi, color=GRID, alpha=0.5, lw=0, zorder=0)
            ax.plot([lo, hi], [lo, hi], color=AXIS, lw=1, zorder=1)
            for j, w in enumerate(wls):
                g = c[c["workload"] == w]
                ar = g["cfg"] == "allremote"
                ax.scatter(g.loc[~ar, "vs_static_open"], g.loc[~ar, "vs_static_closed"], color=SERIES[j], marker="o",
                           s=22, edgecolor="white", linewidth=1.0, zorder=3, label=w)
                ax.scatter(g.loc[ar, "vs_static_open"], g.loc[ar, "vs_static_closed"], color=SERIES[j], marker="s",
                           s=22, edgecolor="white", linewidth=1.0, zorder=3)
            e = np.abs(np.log(c["vs_static_open"] / c["vs_static_closed"]))
            fit.append(dict(model=["v0.1 writebacks stall", "v0.2 writebacks posted"][i], mean_abs_log_error=e.mean(),
                            same_side_of_1=((c["vs_static_open"] < 1) == (c["vs_static_closed"] < 1)).mean()))
            ax.set_xlim(lo, hi)
            ax.set_ylim(lo, hi)
            ax.set_aspect("equal")
            ax.set_xlabel("open-loop replay: runtime / static")
            ax.set_ylabel("closed-loop ChampSim: runtime / static")
            save(fig, f"c3_closed_loop_{'ab'[i]}")
        ax.scatter([], [], marker="s", color=INK2, label="all remote")
        legend_strip(*ax.get_legend_handles_labels(), "c3_closed_loop", width=5.2)
    table(pd.DataFrame(fit), "c3_closed_loop_fit")



def c2_readsonly(d):
    """D-022: trackers that count every request vs reads only (writebacks ignored)."""
    s = d[d["workload"].isin(SPEC) & ~d["policy"].str.startswith("oracle") & (d["policy"] != "static")]
    g = (s.groupby(["sys.mig_fixed_ns", "policy", "tracker"])
          .agg(vs_static_gmean=("vs_static", gmean), migrations=("migrations", "sum")).reset_index())
    table(g, "c2_readsonly")
    w = d[d["policy"] == "break-even"].pivot_table(index=["sys.mig_fixed_ns", "tracker"], columns="workload",
                                                  values="vs_static").reset_index()
    table(w, "c2_readsonly_pertrace")


def c1_crossover(d):
    """E2 (D-023): runtime vs static at fixed migration cost 0-0.5 us x local capacity, exact tracker."""
    s = d[d["workload"].isin(SPEC) & (d["tracker"] == "exact")]
    g = s.groupby(["sys.local_ratio", "sys.mig_fixed_ns", "policy"])["vs_static"].apply(gmean).unstack("policy")
    table(g.reset_index(), "c1_crossover")


def c2_tracker_lowcost(d):
    """E3 (D-023): tracker budget at fixed cost 0 and 0.1 us (where migration comes closest to paying)."""
    s = d[d["workload"].isin(SPEC) & ~d["policy"].str.startswith("oracle") & (d["policy"] != "static")]
    g = (s.groupby(["sys.local_ratio", "sys.mig_fixed_ns", "policy", "tracker", "trk.entries", "trk.counter_bits",
                    "trk.aging_epochs"], dropna=False)
          .agg(vs_static_gmean=("vs_static", gmean), migrations=("migrations", "sum")).reset_index())
    r = d[d["workload"].isin(SPEC) & (d["policy"] == "oracle (reactive)")]
    ref = r.groupby(["sys.local_ratio", "sys.mig_fixed_ns"])["vs_static"].apply(gmean).rename("ref_vs_static_gmean")
    g = g.merge(ref.reset_index(), on=["sys.local_ratio", "sys.mig_fixed_ns"], how="left")
    g["storage_KiB"] = g["trk.entries"] * (g["trk.counter_bits"] + 1 + 36) / 8 / 1024
    table(g, "c2_tracker_lowcost")


E4_RUNS = [  # (trace, closed-loop run, closed-loop static run, open-loop sweep, local_ratio, fixed ns)  D-023
    ("602.gcc_s-734B", "c3_e4/602.gcc_s-734B__lr0.5_breakeven_h0.5", "c3_e4/602.gcc_s-734B__lr0.5_static",
     "c1_main", 0.5, 2000),
    ("623.xalancbmk_s-700B", "c3_e4/623.xalancbmk_s-700B__lr0.25_breakeven_h0.5",
     "c3_e4/623.xalancbmk_s-700B__lr0.25_static", "c1_main", 0.25, 2000),
    ("619.lbm_s-4268B", "c3_e4/619.lbm_s-4268B__lr0.25_breakeven_h0.5_mig0", "c3_closed/619.lbm_s-4268B__static",
     "c1_crossover", 0.25, 0),
]


def c3_e4(d=None):
    """E4 (D-023): do the open-loop wins of break-even h=0.5 hold in the closed-loop ChampSim tier model?"""
    import json

    def closed(stem):
        t = json.loads((RES / f"{stem}.tier.json").read_text().replace(": inf", ": Infinity"))
        core = json.loads((RES / f"{stem}.stats.json").read_text())[0]["roi"]["cores"][0]
        return core["cycles"] / C3_FREQ_GHZ + t["blocking_ns"], t

    rows = []
    for trace, run, base, sweep, lr, fx in E4_RUNS:
        if not (RES / f"{run}.stats.json").exists():
            continue
        r, t = closed(run)
        b, tb = closed(base)
        o = load(sweep)
        o = o[(o["trace"] == trace) & (o["sys.local_ratio"] == lr) & (o["sys.mig_fixed_ns"] == fx)]
        ov = o[o["policy"] == "break-even h=0.5"]["vs_static"]
        rows.append(dict(workload=WL.get(trace, trace), local_ratio=lr, mig_fixed_ns=fx,
                         open_vs_static=float(ov.iloc[0]) if len(ov) else np.nan, closed_vs_static=r / b,
                         promotions=t["promotions"],
                         local_frac_static=tb["local_req"] / (tb["local_req"] + tb["remote_req"]),
                         local_frac=t["local_req"] / (t["local_req"] + t["remote_req"]),
                         remote_inflight_static=tb.get("remote_conc_sum", np.nan) / max(tb["remote_req"], 1)))
    if rows:
        table(pd.DataFrame(rows), "c3_e4")


def _system_space_frame(d):
    """E5 (D-024): per (trace, system, policy) the dimensionless break-even number N* = C_mig / dL and the
    fraction of the tiering penalty recovered, R = (T_static - T) / (T_static - T_all_local)."""
    s = d[d["workload"].isin(SPEC)].copy()
    s["dL_ns"] = s["sys.remote_latency_ns"] - s["sys.local_latency_ns"]
    s["Cmig_ns"] = s["sys.mig_fixed_ns"] + s["sys.page_bytes"] / s["sys.remote_bw_gbps"]
    s["n_star"] = s["Cmig_ns"] / s["dL_ns"]
    pen = s["static_ns"] - s["ideal_ns"]
    s["recovered"] = np.where(pen > MIN_GAP * s["static_ns"], (s["static_ns"] - s["runtime_ns"]) / pen, np.nan)
    return s


E5_POLICIES = ["oracle (prefetch)", "oracle (reactive)", "break-even", "break-even h=0.5"]


def _collapse_spread(g, key):
    """Max difference between the dL curves of one policy and capacity, interpolated in log N* over their
    common range, against the range of the pooled curve over N* (0 = perfect collapse)."""
    curves = [(np.log(q["n_star"].to_numpy()), q[key].to_numpy()) for _, q in g.sort_values("n_star").groupby("dL_ns")]
    lo, hi = max(c[0].min() for c in curves), min(c[0].max() for c in curves)
    if hi <= lo:
        return np.nan, np.nan
    x = np.linspace(lo, hi, 25)
    ys = np.array([np.interp(x, cx, cy) for cx, cy in curves])
    return float((ys.max(0) - ys.min(0)).max()), float(g[key].max() - g[key].min())


def c1_system_space(d):
    s = _system_space_frame(d)
    grp = ["sys.local_ratio", "dL_ns", "sys.mig_fixed_ns", "n_star", "policy"]
    g = (s.groupby(grp).agg(vs_static_gmean=("vs_static", gmean), recovered_mean=("recovered", "mean"),
                            migrations=("migrations", "sum")).reset_index())
    table(g, "c1_system_space")
    per = s.groupby(["workload"] + grp)["recovered"].mean().reset_index()
    table(per, "c1_system_space_pertrace")
    rows = []
    for (lr, pol), q in g[g["policy"].isin(E5_POLICIES + ["break-even h=0.5 δ=0.5"])].groupby(["sys.local_ratio", "policy"]):
        for key in ("recovered_mean", "vs_static_gmean"):
            sp, rg = _collapse_spread(q, key)
            rows.append(dict(local_ratio=lr, policy=pol, metric=key, spread_across_dL=sp, range_over_nstar=rg))
    table(pd.DataFrame(rows), "c1_system_space_collapse")
    lrs = sorted(g["sys.local_ratio"].unique())
    pols = [p for p in E5_POLICIES if p in set(g["policy"])]
    fig, axes = plt.subplots(len(pols), len(lrs), figsize=(2.6 * len(lrs), 1.9 * len(pols)), sharex=True, sharey="row")
    for i, pol in enumerate(pols):
        for j, lr in enumerate(lrs):
            ax = axes[i, j]
            for k, (dl, q) in enumerate(g[(g["policy"] == pol) & (g["sys.local_ratio"] == lr)].groupby("dL_ns")):
                q = q.sort_values("n_star")
                ax.plot(q["n_star"], q["recovered_mean"], marker=_mk(SERIES[k]), ms=3.5, color=SERIES[k], label=f"ΔL = {dl:g} ns")
            ax.axhline(0, color=AXIS, lw=1)
            ax.set_xscale("log")
            if i == 0:
                ax.set_title(f"local = {lr:.0%}")
            if j == 0:
                ax.set_ylabel(f"{pol}\npenalty recovered", fontsize=8)
    fig.supxlabel(r"$N^{*} = C_{\mathrm{mig}}/\Delta L$  (remote reads a page must still receive to repay its move)", fontsize=9)
    axes[0, -1].legend(loc="upper right")
    fig.suptitle("Outcome vs. the break-even number N*: three CXL latencies (mean over SPEC)", x=0.01, ha="left",
                 fontweight="bold", color=INK)
    fig.tight_layout()
    save(fig, "c1_system_space")
    _yield(d, s)
    _phi_check(s, "c1_system_space")   # P3/P4 on the training traces (D-025)
    _class_check(s, "c1_system_space")


ONLINE = ["break-even", "break-even h=0.5", "break-even δ=0.5", "break-even h=0.5 δ=0.5", "count (t=2, ≤256/ep)"]


def _yield(d, s, name="c1_yield"):
    """E5 (F-031): migration yield Y = remote reads saved per promotion (vs static, same system). The run beats
    static iff Y > N* (up to queueing); Y is a property of workload + policy, N* of the system."""
    k = ["trace", "sys.local_ratio", "sys.remote_latency_ns", "sys.remote_bw_gbps", "sys.mig_fixed_ns"]
    st = s[s["policy"] == "static"][k + ["remote_reads"]].rename(columns={"remote_reads": "rr_static"})
    y = s.merge(st, on=k)
    y = y[(y["promotions"] > 0) & (y["policy"] != "static")].copy()
    y["yield"] = (y["rr_static"] - y["remote_reads"]) / y["promotions"]
    # latency exposure (F-031): time a remote read costs static, per dL; per (trace, system) point
    y["eps"] = (y["static_ns"] - y["ideal_ns"]) / (y["rr_static"] * y["dL_ns"])
    y["pays"] = y["vs_static"] < 1
    y["rule_pays"] = y["yield"] > y["n_star"]
    y["rule_pays_eps"] = y["eps"] * y["yield"] > y["n_star"]

    def _agree(q):
        return pd.Series(dict(runs=len(q), agreement=(q["pays"] == q["rule_pays"]).mean(),
                              agreement_eps=(q["pays"] == q["rule_pays_eps"]).mean(), pays=q["pays"].sum()))
    agree = y.groupby("policy").apply(_agree, include_groups=False).reset_index()
    on = y[y["policy"].isin(ONLINE)]
    for lab, q in (("online (E5 set)", on), ("all", y)):
        agree.loc[len(agree)] = dict(policy=lab, **_agree(q).to_dict())
    table(agree, f"{name}_rule")
    table(y.groupby(["workload", "policy", "sys.local_ratio", "dL_ns", "sys.mig_fixed_ns"])
           .agg(n_star=("n_star", "first"), yield_=("yield", "first"), eps=("eps", "first"),
               vs_static=("vs_static", "first")).reset_index(),
          f"{name}_pertrace")
    o = y[y["policy"].isin(ONLINE)]
    xs = np.array([0.5, 120])
    with plt.rc_context(SMALL):
        fig, ax = plt.subplots(figsize=(3.2, 2.5))
        for pays, col, lab in ((False, SERIES[1], "slower than static"), (True, SERIES[0], "faster than static")):
            q = o[o["pays"] == pays]
            ax.scatter(q["n_star"], q["yield"], s=6, alpha=0.5, color=col, edgecolor="none", label=lab)
        ax.plot(xs, xs, color=INK, lw=1, ls="--", label=r"yield $= N^{*}$ (break-even)")
        ax.set_xscale("log"); ax.set_yscale("symlog", linthresh=1)
        ax.set_xlabel(r"$N^{*} = C_{\mathrm{mig}}/\Delta L$"); ax.set_ylabel("remote reads saved / promotion")
        h, l = ax.get_legend_handles_labels()
        top_legend(ax, h, l, ncol=2, markerscale=2.5)
        save(fig, f"{name}_a")
        fig, ax = plt.subplots(figsize=(3.2, 2.5))
        q = y[(y["policy"] == "break-even h=0.5 δ=0.5") & (y["sys.local_ratio"] == 0.25) & (y["dL_ns"] == 140)]
        for k_, (wl, w) in enumerate(q.sort_values("n_star").groupby("workload")):
            ax.plot(w["n_star"], w["yield"], marker=_mk(SERIES[k_ % len(SERIES)]), ms=3, color=SERIES[k_ % len(SERIES)], label=wl)
        ax.plot(xs, xs, color=INK, lw=1, ls="--")
        ax.axhline(0, color=AXIS, lw=1)
        ax.set_xscale("log"); ax.set_yscale("symlog", linthresh=1)
        ax.set_xlabel(r"$N^{*}$ ($\Delta L$ = 140 ns, $C_{\mathrm{fix}}$ = 0–5 µs)"); ax.set_ylabel("remote reads saved / promotion")
        top_legend(ax)
        save(fig, f"{name}_b")


def c1_bw_space(d):
    s = _system_space_frame(d)
    g = (s.groupby(["sys.local_ratio", "sys.remote_bw_gbps", "sys.mig_fixed_ns", "n_star", "policy"])
          .agg(vs_static_gmean=("vs_static", gmean), recovered_mean=("recovered", "mean")).reset_index())
    table(g, "c1_bw_space")
    _yield(d, s, "c1_bw_yield")


# ---------------- E6: held-out validation (D-025) and yield guard (D-026) ---------------------------------
H05 = ["break-even h=0.5", "break-even h=0.5 δ=0.5"]
GUARD_PRIMARY = "guard W8 ε [break-even h=0.5 δ=0.5]"


def _signature():
    """Trace-only features per workload (workload_signature.py) and the frozen class rule of D-025 (P4)."""
    sig = pd.read_csv(TAB / "workload_signature.csv")
    ovl = pd.read_csv(TAB / "workload_overlap.csv").set_index("trace")
    f = sig[sig["n_star"] == 0].set_index("trace")[["phi_react"]].rename(columns={"phi_react": "phi0"})
    f = f.join(ovl[["cont_share", "reads_per_us", "reads", "pages_read"]])

    def cls(r):
        if r["phi0"] < 0.15:
            return "burst-then-dead"
        if r["reads_per_us"] >= 30:
            return "dense streaming"
        if r["phi0"] >= 0.6:
            return "skewed reuse" if r["cont_share"] >= 0.05 else "periodic reuse"
        return "mixed"
    f["class"] = f.apply(cls, axis=1)
    f["workload"] = [WL.get(t, t) for t in f.index]
    return sig, f


PRED_W = {"burst-then-dead": (0, 0, 0), "dense streaming": (1, 1, 1), "skewed reuse": (0, 1, 1),
          "periodic reuse": (0, 0, 1), "mixed": (0, 0, 0)}


def class_v2(r):
    """D-029 (P6): class rule refit on all 16 traces of D-025 (training + first held-out set); returns
    predicted W at local 10/25/50 %. Frozen before the second held-out set was simulated."""
    phi0, cont, rpu = r["phi0"], r["cont_share"], r["reads_per_us"]
    if rpu < 1:
        return "too sparse", (0, 0, 0)
    if rpu >= 30:
        return "dense streaming", (1, 1, 1)
    if phi0 < 0.15:
        return "burst-then-dead", (0, 0, 0)
    if cont >= 0.35:
        return "strong reuse", (1, 1, 1)
    if (cont >= 0.13 and phi0 >= 0.4) or (cont >= 0.05 and phi0 >= 0.6):
        return "skewed reuse", (0, 1, 1)
    if phi0 >= 0.6:
        return "periodic reuse", (0, 0, 1)
    return "mixed", (0, 0, 0)


def _class_check(s, name, rule=None):
    """P4: predicted (trace-only class) vs observed W(local) = min over h=0.5 variants and systems < 0.98.
    rule=class_v2 scores the D-029 rule (P6) instead of the D-025 one."""
    _, f = _signature()
    if rule is not None:
        f["class"] = [rule(r)[0] for _, r in f.iterrows()]
        f["_pw"] = [rule(r)[1] for _, r in f.iterrows()]
    obs = s[s["policy"].isin(H05)].groupby(["trace", "sys.local_ratio"])["vs_static"].min().unstack()
    rows = []
    for tr, r in f.iterrows():
        if tr not in obs.index:
            continue
        for i, lr in enumerate([0.1, 0.25, 0.5]):
            pw = bool((r["_pw"] if rule is not None else PRED_W[r["class"]])[i])
            ow = bool(obs.loc[tr, lr] < 0.98)
            rows.append(dict(workload=r["workload"], phi0=r["phi0"], cont_share=r["cont_share"],
                             reads_per_us=r["reads_per_us"], cls=r["class"], local_ratio=lr,
                             best_h05_vs_static=obs.loc[tr, lr], predicted_win=pw, observed_win=ow,
                             correct=pw == ow, baseline_correct=not ow))
    t = pd.DataFrame(rows)
    table(t, f"{name}_classes")
    print(f"  P4 {name}: class rule {t['correct'].sum()}/{len(t)}, always-N baseline {t['baseline_correct'].sum()}/{len(t)}")
    return t


def _phi_check(s, name):
    """P3: Spearman between phi_react(N*) (trace only, interpolated in log(1+N*)) and the reactive reference's
    recovered fraction, per system point; summarized per local ratio."""
    sig, _ = _signature()
    r = s[s["policy"] == "oracle (reactive)"].copy()
    if r.empty:
        return None

    def phi(tr, n):
        q = sig[sig["trace"] == tr].sort_values("n_star")
        return float(np.interp(np.log1p(n), np.log1p(q["n_star"]), q["phi_react"])) if len(q) else np.nan
    r["phi"] = [phi(t, n) for t, n in zip(r["trace"], r["n_star"])]
    rows = []
    for (lr, dl, fx), q in r.groupby(["sys.local_ratio", "dL_ns", "sys.mig_fixed_ns"]):
        q = q.dropna(subset=["phi", "recovered"])
        if len(q) >= 4 and q["phi"].nunique() > 1:
            rows.append(dict(local_ratio=lr, dL_ns=dl, mig_fixed_ns=fx, n=len(q),
                             spearman=q["phi"].rank().corr(q["recovered"].rank())))   # Spearman (no scipy)
    t = pd.DataFrame(rows)
    sm = t.groupby("local_ratio")["spearman"].agg(["mean", "min"]).reset_index()
    table(sm, f"{name}_phi_spearman")
    print(f"  P3 {name}: spearman mean/min per local ratio\n{sm.round(2).to_string(index=False)}")
    return sm


def _guard_summary(s, name):
    """P5 / D-026: guards vs their base policies, per system point (geomean and worst trace vs static)."""
    g = s[s["policy"] != "static"]
    t = (g.groupby(["policy", "sys.local_ratio", "dL_ns", "sys.mig_fixed_ns"])["vs_static"]
          .agg(geomean=gmean, worst="max", best="min").reset_index())
    table(t, f"{name}_guard")
    tot = g.groupby("policy")["vs_static"].agg(worst="max", geomean_all=gmean).reset_index()
    tot["points_geomean_gt1"] = tot["policy"].map(t.assign(b=t["geomean"] > 1.0).groupby("policy")["b"].sum())
    tot["points"] = tot["policy"].map(t.groupby("policy").size())
    table(tot, f"{name}_guard_total")
    print(f"  guard {name}:\n{tot.round(3).to_string(index=False)}")
    return t


def c1_holdout(d, name="c1_holdout"):
    """E6a (D-025): re-run the E5 analysis on held-out traces and score predictions P1-P5."""
    s = _system_space_frame(d)
    grp = ["sys.local_ratio", "dL_ns", "sys.mig_fixed_ns", "n_star", "policy"]
    g = (s.groupby(grp).agg(vs_static_gmean=("vs_static", gmean), recovered_mean=("recovered", "mean")).reset_index())
    table(g, f"{name}_space")
    rows = []
    for (lr, pol), q in g[g["policy"].isin(E5_POLICIES + ["break-even h=0.5 δ=0.5"])].groupby(["sys.local_ratio", "policy"]):
        sp, rg = _collapse_spread(q, "recovered_mean")
        rows.append(dict(local_ratio=lr, policy=pol, spread_across_dL=sp, range_over_nstar=rg))
    table(pd.DataFrame(rows), f"{name}_collapse")
    _yield(d, s, f"{name}_yield")
    _phi_check(s, name)
    _class_check(s, name)
    _guard_summary(s, name)


GUARD_V4 = "guard W8 ε bo [break-even h=0.5 δ=0.5]"


def c1_holdout2(d, name="c1_holdout2"):
    """E6c (D-029): second held-out set; same analysis as c1_holdout plus the class rule v2 (P6) and a
    scorecard against the thresholds frozen in D-029."""
    c1_holdout(d, name)
    s = _system_space_frame(d)
    cv2 = _class_check(s, f"{name}_v2", rule=class_v2)
    y = pd.read_csv(TAB / f"{name}_yield_rule.csv").set_index("policy")
    col = pd.read_csv(TAB / f"{name}_collapse.csv")
    gp = s[s["policy"] == GUARD_V4]
    pts = gp.groupby(["sys.local_ratio", "dL_ns", "sys.mig_fixed_ns"])["vs_static"].agg(gmean)
    sc = [
        ("P1 eps*Y > N* agreement (online)", y.loc["online (E5 set)", "agreement_eps"], ">= 0.90"),
        ("P1 Y > N* agreement (online)", y.loc["online (E5 set)", "agreement"], ">= 0.85"),
        ("P2 spread reactive reference", col[col["policy"] == "oracle (reactive)"]["spread_across_dL"].max(), "<= 0.05"),
        ("P2 spread online break-even", col[col["policy"].str.startswith("break-even")]["spread_across_dL"].max(), "<= 0.15"),
        ("P5 guard v4 points with geomean > 1.00", float((pts > 1.0).sum()), "== 0"),
        ("P5 guard v4 worst run", gp["vs_static"].max(), "<= 1.07"),
        ("P5 guard v4 share of runs > 1.02", float((gp["vs_static"] > 1.02).mean()), "<= 0.03"),
        ("P6 class rule v2 correct cells", float(cv2["correct"].sum()), ">= 18"),
        ("P6 always-N baseline cells", float(cv2["baseline_correct"].sum()), "< P6 rule"),
    ]
    rows = []
    for k, v, thr in sc:
        op, x = thr.split()[0], thr.split()[1]
        x = float(cv2["correct"].sum()) if x == "P6" else float(x)
        ok = {">=": v >= x, "<=": v <= x, "==": v == x, "<": v < x}[op]
        rows.append(dict(prediction=k, value=v, threshold=thr, held=bool(ok)))
    t = pd.DataFrame(rows)
    table(t, f"{name}_scorecard")
    print(f"  scorecard {name}:\n{t.round(4).to_string(index=False)}")


def c1_guard(d):
    """E6b (D-026): guards on the training traces over the E5 grid."""
    _guard_summary(_system_space_frame(d), "c1_guard")


def guard_figure():
    """D-026: base policies vs their yield guards over N* (local 25 %, dL 140 ns), training and held-out traces."""
    srcs = [(n, TAB / f"{n}_guard.csv") for n in ("c1_guard", "c1_holdout")]
    if not all(f.exists() for _, f in srcs):
        return
    pols = [("break-even h=0.5 δ=0.5", SERIES[0], "-", "break-even h=0.5 δ=0.5"),
            (GUARD_PRIMARY, SERIES[1], "-", "guard W8 ε around it"),
            ("count (t=2, ≤256/ep)", SERIES[2], "--", "count (t=2, ≤256/ep)"),
            ("guard W8 ε [count (t=2, ≤256/ep)]", SERIES[3], "--", "guard W8 ε around count")]
    v4f = TAB / "c1_holdout_v4_guard.csv"
    v4 = ("guard W8 ε bo [break-even h=0.5 δ=0.5]", SERIES[4], ":", "guard v4 (back-off; post-hoc)")
    with plt.rc_context(SMALL):
        for i, (n, f) in enumerate(srcs):
            t = pd.read_csv(f)
            if i == 1 and v4f.exists():   # post-hoc v4 guard (D-027) on the held-out traces
                v = pd.read_csv(v4f)
                t = pd.concat([t, v[v["policy"] == v4[0]]])
            t = t[(t["sys.local_ratio"] == 0.25) & (t["dL_ns"] == 140)].copy()
            t["n_star"] = (t["sys.mig_fixed_ns"] + 4096 / 20) / t["dL_ns"]   # default page and CXL bandwidth
            for j, (col, yl) in enumerate((("geomean", "runtime vs static"), ("worst", "runtime vs static"))):
                fig, ax = plt.subplots(figsize=(1.75, 1.55))
                for pol, c, ls, lab in pols + [v4]:
                    q = t[t["policy"] == pol].sort_values("n_star")
                    ax.plot(q["n_star"], q[col], color=c, ls=ls, marker=_mk(c), ms=3, label=lab)
                ax.axhline(1, color=AXIS, lw=1)
                ax.set_xscale("log")
                ns = sorted(t["n_star"].unique())
                ax.set_xticks(ns, [f"{x:.1f}" if x < 10 else f"{x:.0f}" for x in ns])
                ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
                ax.set_xlabel(r"$N^{*} = C_{\mathrm{mig}}/\Delta L$")
                ax.set_ylabel(yl)
                save(fig, f"c1_guard_{'abcd'[2 * i + j]}")
        h, l = [], []
        for pol, c, ls, lab in pols + [v4]:
            h.append(matplotlib.lines.Line2D([], [], color=c, ls=ls, marker=_mk(c), ms=3))
            l.append(lab)
        legend_strip(h, l, "c1_guard")


# ---------------- E7 (D-028): hot-set shift and initial placement -----------------------------------------
E7_POLICIES = ["count (t=2, ≤256/ep)", "break-even h=0.5 δ=0.5", "guard W8 ε bo [break-even h=0.5 δ=0.5]",
               "oracle (reactive)", "oracle (prefetch)"]


def _frame_any(d):
    """Like _system_space_frame but without the SPEC filter (synthetic traces)."""
    s = d.copy()
    s["dL_ns"] = s["sys.remote_latency_ns"] - s["sys.local_latency_ns"]
    s["Cmig_ns"] = s["sys.mig_fixed_ns"] + s["sys.page_bytes"] / s["sys.remote_bw_gbps"]
    s["n_star"] = s["Cmig_ns"] / s["dL_ns"]
    pen = s["static_ns"] - s["ideal_ns"]
    s["recovered"] = np.where(pen > MIN_GAP * s["static_ns"], (s["static_ns"] - s["runtime_ns"]) / pen, np.nan)
    return s


def c1_hotset(d):
    s = _frame_any(d)
    m = s["trace"].str.extract(r"hotset_h([\d.]+)_s(\d+)_e(\d+)").astype(float)
    s["hot_frac"], s["shifts"], s["epochs_nom"] = m[0], m[1].astype(int), m[2].astype(int)
    s["hot_vs_local"] = s["hot_frac"] / s["sys.local_ratio"]
    t = s[s["policy"].isin(E7_POLICIES)].pivot_table(
        index=["hot_frac", "hot_vs_local", "shifts", "epochs_nom", "sys.mig_fixed_ns", "n_star"], columns="policy",
        values="vs_static").reset_index()
    table(t, "c1_hotset")
    table(s[s["policy"].isin(E7_POLICIES)].pivot_table(
        index=["hot_frac", "shifts", "epochs_nom", "sys.mig_fixed_ns"], columns="policy", values="recovered").reset_index(),
        "c1_hotset_recovered")
    _yield_any(s, "c1_hotset_yield")
    # figure: hot set fits / equals / exceeds local capacity; 8 shifts; short vs long horizon
    pols = [("oracle (reactive)", SERIES[2], "reactive reference"), ("break-even h=0.5 δ=0.5", SERIES[0], "break-even h=0.5 δ=0.5"),
            ("count (t=2, ≤256/ep)", SERIES[1], "count (t=2, ≤256/ep)")]
    with plt.rc_context(SMALL):
        for i, hf in enumerate((0.1, 0.25, 0.5)):
            fig, ax = plt.subplots(figsize=(2.3, 1.8))
            q = s[(s["hot_frac"] == hf) & (s["shifts"] == 8)]
            for pol, c, lab in pols:
                for ep, ls in ((1000, "-"), (100, "--")):
                    w = q[(q["policy"] == pol) & (q["epochs_nom"] == ep)].sort_values("n_star")
                    ax.plot(w["n_star"], w["vs_static"], color=c, ls=ls, marker=_mk(c), ms=2.5,
                            label=f"{lab}, {'~1000' if ep == 1000 else '~100'} epochs")
            ax.axhline(1, color=AXIS, lw=1)
            ax.set_xscale("log")
            ns = sorted(q["n_star"].unique())
            ax.set_xticks(ns, [f"{x:.1f}" if x < 10 else f"{x:.0f}" for x in ns])
            ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
            ax.set_ylim(0.5, 1.75)
            ax.set_xlabel(r"$N^{*} = C_{\mathrm{mig}}/\Delta L$")
            if i == 0:
                ax.set_ylabel("runtime vs static")
            save(fig, f"c1_hotset_{'abc'[i]}")
        legend_strip(*ax.get_legend_handles_labels(), "c1_hotset")


def _yield_any(s, name):
    """ε·Y > N* agreement for any frame (online policies incl. guard)."""
    k = ["trace", "sys.local_ratio", "sys.remote_latency_ns", "sys.remote_bw_gbps", "sys.mig_fixed_ns"] + \
        [c for c in ("sys.placement",) if c in s]
    st = s[s["policy"] == "static"][k + ["remote_reads"]].rename(columns={"remote_reads": "rr_static"})
    y = s.merge(st, on=k)
    y = y[(y["promotions"] > 0) & (y["policy"] != "static") & ~y["policy"].str.startswith("oracle") &
          ~y["policy"].str.startswith("FK")].copy()
    y["yield"] = (y["rr_static"] - y["remote_reads"]) / y["promotions"]
    y["eps"] = (y["static_ns"] - y["ideal_ns"]) / (y["rr_static"] * y["dL_ns"])
    y["pays"] = y["vs_static"] < 1
    a = pd.DataFrame([dict(runs=len(y), agreement=((y["yield"] > y["n_star"]) == y["pays"]).mean(),
                           agreement_eps=((y["eps"] * y["yield"] > y["n_star"]) == y["pays"]).mean(),
                           pays=int(y["pays"].sum()))])
    table(a, name)
    print(f"  rule {name}:\n{a.round(3).to_string(index=False)}")


def c1_placement(d):
    s = _system_space_frame(d)
    s["sys.placement"] = s["sys.placement"].fillna("first_touch") if "sys.placement" in s else "first_touch"  # omitted from hash dict when default
    ft = s[(s["policy"] == "static") & (s["sys.placement"] == "first_touch")][
        ["trace", "sys.local_ratio", "sys.mig_fixed_ns", "runtime_ns"]].rename(columns={"runtime_ns": "ft_static_ns"})
    s = s.merge(ft, on=["trace", "sys.local_ratio", "sys.mig_fixed_ns"], how="left")
    s["vs_ft_static"] = s["runtime_ns"] / s["ft_static_ns"]
    q = s[s["policy"].isin(E7_POLICIES + ["static"])]
    g = q.groupby(["sys.placement", "sys.local_ratio", "sys.mig_fixed_ns", "policy"]).agg(
        vs_static_gmean=("vs_static", gmean), vs_ft_static_gmean=("vs_ft_static", gmean),
        worst=("vs_static", "max"), wins=("vs_static", lambda x: int((x < 0.98).sum())), n=("vs_static", "size")).reset_index()
    table(g, "c1_placement")
    table(q.pivot_table(index=["workload", "sys.placement", "sys.local_ratio", "sys.mig_fixed_ns"], columns="policy",
                        values="vs_static").reset_index(), "c1_placement_pertrace")
    _yield_any(s, "c1_placement_yield")
    # figure: SPEC geomean runtime vs first-touch static, one panel per local ratio
    pols = [("static", AXIS, "static"), ("break-even h=0.5 δ=0.5", SERIES[0], "break-even h=0.5 δ=0.5"),
            ("count (t=2, ≤256/ep)", SERIES[1], "count (t=2, ≤256/ep)"),
            ("guard W8 ε bo [break-even h=0.5 δ=0.5]", SERIES[3], "yield guard (W8 ε bo)"),
            ("oracle (reactive)", SERIES[2], "reactive reference")]
    places = [("first_touch", "first\ntouch"), ("random", "random"), ("coldest", "coldest")]
    bw = 0.16
    with plt.rc_context(SMALL):
        for i, lr in enumerate((0.25, 0.5)):
            fig, ax = plt.subplots(figsize=(3.3, 1.9))
            groups = [(pl, c) for pl, _ in places for c in (500, 2000)]
            for k, (pol, col, lab) in enumerate(pols):
                ys = [g.loc[(g["sys.placement"] == pl) & (g["sys.local_ratio"] == lr) & (g["sys.mig_fixed_ns"] == c)
                            & (g["policy"] == pol), "vs_ft_static_gmean"].iloc[0] for pl, c in groups]
                ax.bar([j + (k - 2) * bw for j in range(len(groups))], ys, width=bw * 0.88, color=col, label=lab, zorder=2)
            ax.axhline(1, color=INK2, lw=1, zorder=3)
            ax.set_xticks(range(len(groups)), [f"{dict(places)[pl]}\n{c / 1000:g} µs" for pl, c in groups], fontsize=6)
            ax.set_ylim(0.7, 1.3)
            ax.set_ylabel("runtime vs first-touch static")
            save(fig, f"c1_placement_{'ab'[i]}")
        legend_strip(*ax.get_legend_handles_labels(), "c1_placement")


HANDLERS = {"c1_main": [c1_main, c1_capacity], "c1_hysteresis": [c1_hysteresis],
            "c1_sensitivity": [c1_sensitivity], "c2_tracker": [c2_tracker], "c2_ablation": [c2_ablation],
            "c2_deadzone": [c2_deadzone], "c1_offline": [c1_offline],
            "c3_python": [c3_closed_loop], "c3_python_ws": [lambda d: c3_closed_loop(d, "_ws")], "c2_sampling": [c2_sampling], "c2_readsonly": [c2_readsonly], "c1_crossover": [c1_crossover], "c2_tracker_lowcost": [c2_tracker_lowcost], "c1_system_space": [c1_system_space], "c1_bw_space": [c1_bw_space], "c1_holdout": [c1_holdout],
            "c1_holdout_prelim": [lambda d: c1_holdout(d, "c1_holdout_prelim")], "c1_guard": [c1_guard], "c1_hotset": [c1_hotset], "c1_placement": [c1_placement], "c1_holdout2": [c1_holdout2],
            "c1_guard_v2": [lambda d: _guard_summary(_system_space_frame(d), "c1_guard_v2")],
            "c1_holdout_v2_prelim": [lambda d: _guard_summary(_system_space_frame(d), "c1_holdout_v2_prelim")],
            "c1_holdout_v2": [lambda d: _guard_summary(_system_space_frame(d), "c1_holdout_v2")],
            "c1_guard_v3": [lambda d: _guard_summary(_system_space_frame(d), "c1_guard_v3")],
            "c1_holdout_v3_prelim": [lambda d: _guard_summary(_system_space_frame(d), "c1_holdout_v3_prelim")],
            "c1_holdout_v3": [lambda d: _guard_summary(_system_space_frame(d), "c1_holdout_v3")],
            "c1_guard_v4": [lambda d: _guard_summary(_system_space_frame(d), "c1_guard_v4")],
            "c1_holdout_v4_prelim": [lambda d: _guard_summary(_system_space_frame(d), "c1_holdout_v4_prelim")],
            "c1_holdout_v4": [lambda d: _guard_summary(_system_space_frame(d), "c1_holdout_v4")], "smoke": [lambda d: c1_main(d, "smoke")]}


def main(argv):
    sweeps = argv or [p.name for p in sorted(RES.iterdir()) if (p / "results.csv").exists()]
    for sw in sweeps:
        if sw not in HANDLERS or not (RES / sw / "results.csv").exists():
            continue
        print(f"[{sw}]")
        d = load(sw)
        for fn in HANDLERS[sw]:
            fn(d)
    if not argv or "c3_e4" in argv:   # closed-loop runs, no results.csv
        print("[c3_e4]")
        c3_e4()
    guard_figure()


if __name__ == "__main__":
    main(sys.argv[1:])
