"""Quick look at per-run metrics for selected C1 traces (diagnostics, not a figure)."""
import sys, pandas as pd
d = pd.read_csv("results/c1_main/results.csv")
d = d[(d["sys.local_ratio"] == float(sys.argv[1]) if len(sys.argv) > 1 else 0.25) & (d["is_ideal"] == 0)]
d["pol"] = d["pol.policy"].astype(str) + d["pol.reactive"].map({True: "-R", False: "-P", "True": "-R", "False": "-P"}).fillna("")
cols = ["pol", "runtime_ns", "local_frac", "promotions", "demotions", "pingpong", "migration_traffic_frac", "lat_mean_ns", "remote_util_mean", "epochs"]
pd.set_option("display.width", 250)
for t in (sys.argv[2:] or ["602.gcc_s-734B", "619.lbm_s-4268B", "649.fotonik3d_s-1176B"]):
    print("==", t, "pages", d[d.trace == t]["pages"].iloc[0], "cap", d[d.trace == t]["capacity_pages"].iloc[0])
    print(d[d.trace == t][cols].to_string(index=False, float_format=lambda x: f"{x:.4g}"))
