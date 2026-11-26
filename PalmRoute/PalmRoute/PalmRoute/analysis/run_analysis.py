"""Step 6: analysis charts + engine-vs-baseline comparison. Run: python analysis/run_analysis.py"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from src.baseline import baseline_nearest
from src.config import ROOT, load_config
from src.data import load_data
from src.engine import batch_from_row, decide

OUT = ROOT / "outputs"; OUT.mkdir(exist_ok=True)
D, CFG = load_data(), load_config()
BATCHES = [batch_from_row(r, CFG) for r in D.batches.itertuples()]
NOTE = "ILLUSTRATIVE placeholder data - not evidence"


def run(cfg, data=D, review=False):
    rows = []
    for b in BATCHES:
        r = decide(b, data, cfg, review=review)
        o = r["recommended"]
        rows.append(dict(batch_id=b.batch_id, region=b.region, weight_t=b.weight_t, decision=r["strict_decision"], outcome=r["outcome"],
                         net=r["strict_net"], transport=(o["transport_total"] if o else 0.0), tonnes=(b.weight_t if o else 0.0)))
    return pd.DataFrame(rows)


def baseline(cfg, decline=True, data=D):
    rows = [baseline_nearest(b, data, cfg, decline) for b in BATCHES]
    return dict(net=sum(r["batch_net"] for r in rows), transport=sum(r["transport_cost"] for r in rows),
                tonnes=sum(r["tonnes"] for r in rows), shipped=sum(r["ships"] for r in rows))


def scaled_products(prod, mult):
    import copy
    d = copy.copy(D); p = D.products.copy(); p.loc["biochar", "price_sar_per_t"] *= mult; d.products = p; return d


base = run(CFG)
ours = dict(net=base.net.sum(), transport=base.transport.sum(), tonnes=base.tonnes.sum(), shipped=int((base.net > 0).sum()))
cmp = pd.DataFrame({"engine": ours, "baseline_nearest_eligible": baseline(CFG), "baseline_ship_all": baseline(CFG, False)}).round(1)
cmp.to_csv(OUT / "baseline_comparison.csv")
print(cmp)

# charts 1-2
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
order = ["compost", "leave_or_local_use", "textile_fiber", "biochar", "drilling_fluid", "panels"]
base.decision.value_counts().reindex(order).plot.bar(ax=ax[0], color="#2f6f52"); ax[0].set_title("Decisions per product (300 batches)")
base.groupby("region").net.sum().plot.bar(ax=ax[1], color="#b07d2b"); ax[1].set_title("Net value by region (SAR)")
fig.suptitle(NOTE, fontsize=8); fig.tight_layout(); fig.savefig(OUT / "decisions_and_regions.png", dpi=140); plt.close(fig)

# chart 3: sensitivity to transport cost (0.2-1.0)
rates = [round(0.2 + 0.1 * i, 1) for i in range(9)]
srows = []
for rt in rates:
    c = CFG.replace(transport_sar_per_t_km=rt); r = run(c); bl = baseline(c)
    srows.append(dict(rate=rt, not_shipped_share=(r.net <= 0).mean() * 100, engine_net=r.net.sum(), baseline_net=bl["net"]))
s = pd.DataFrame(srows); s.to_csv(OUT / "sensitivity_transport.csv", index=False)
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
ax[0].plot(s.rate, s.not_shipped_share, marker="o", color="#2f6f52"); ax[0].set_xlabel("transport SAR/t-km"); ax[0].set_ylabel("% batches 'not worth moving'"); ax[0].set_title("Share not shipped vs transport cost")
ax[1].plot(s.rate, s.engine_net, marker="o", label="engine"); ax[1].plot(s.rate, s.baseline_net, marker="s", label="nearest-eligible baseline"); ax[1].legend(); ax[1].set_xlabel("transport SAR/t-km"); ax[1].set_title("Total net value (SAR)")
fig.suptitle(NOTE, fontsize=8); fig.tight_layout(); fig.savefig(OUT / "sensitivity_transport.png", dpi=140); plt.close(fig)

# chart 4: biochar price +/-30%
prows = []
for m in [0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3]:
    d2 = scaled_products(D, m); r = run(CFG, d2); bl = baseline(CFG, True, d2)
    prows.append(dict(biochar_price_mult=m, not_shipped_share=(r.net <= 0).mean() * 100, engine_net=r.net.sum(), baseline_net=bl["net"]))
p = pd.DataFrame(prows); p.to_csv(OUT / "sensitivity_biochar_price.csv", index=False)
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
ax[0].plot(p.biochar_price_mult, p.not_shipped_share, marker="o", color="#2f6f52"); ax[0].set_xlabel("biochar price multiplier"); ax[0].set_title("Share not shipped vs biochar price")
ax[1].plot(p.biochar_price_mult, p.engine_net, marker="o", label="engine"); ax[1].plot(p.biochar_price_mult, p.baseline_net, marker="s", label="baseline"); ax[1].legend(); ax[1].set_xlabel("biochar price multiplier"); ax[1].set_title("Total net value (SAR)")
fig.suptitle(NOTE, fontsize=8); fig.tight_layout(); fig.savefig(OUT / "sensitivity_biochar.png", dpi=140); plt.close(fig)

# outcome mix with review flags on
rv = run(CFG, review=True); rv.outcome.value_counts().to_csv(OUT / "outcome_mix.csv")
print(rv.outcome.value_counts()); print(s.round(1)); print(p.round(1))
