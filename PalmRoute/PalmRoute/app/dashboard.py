"""PalmRoute operator workspace. Launch from the project root with python -m streamlit run app/dashboard.py."""

import base64
import hmac
import os
import sys
from datetime import date
from html import escape
from pathlib import Path
from uuid import uuid4

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import store
from src.baseline import baseline_nearest
from src.config import load_config
from src.data import COMP, load_data
from src.engine import (
    Batch,
    batch_from_row,
    decide,
    label,
    SHIP,
    REVIEW,
    NO_ELIGIBLE,
    UNECONOMICAL,
    CONSOLIDATE,
)

ASSETS = ROOT / "app" / "assets"
st.set_page_config(
    page_title="PalmRoute · Collection workspace",
    page_icon=str(ASSETS / "mark.svg"),
    layout="wide",
)
st.markdown(
    "<style>" + (ASSETS / "style.css").read_text() + "</style>", unsafe_allow_html=True
)
s = st.session_state
USER = os.environ.get("PALMROUTE_USER", "operator")
PASSWORD = os.environ.get("PALMROUTE_PASSWORD", "PalmDemo26!")
NAMES = dict(
    frond="Whole frond",
    rachis="Frond stem",
    leaflet="Leaflets",
    fiber="Palm fibre",
    seed="Date pits",
)
ACTIONS = {
    SHIP: "Ship",
    REVIEW: "Review",
    NO_ELIGIBLE: "Hold",
    UNECONOMICAL: "Hold",
    CONSOLIDATE: "Combine",
}
COSTS = {
    "transport_sar_per_t_km": "Transport (SAR/t/km)",
    "trip_sar": "Fixed trip charge (SAR)",
    "loading_sar_per_t": "Loading (SAR/t)",
}


def brand():
    mark = base64.b64encode((ASSETS / "mark.svg").read_bytes()).decode()
    st.markdown(
        f'<div class="brand"><img alt="" src="data:image/svg+xml;base64,{mark}"><span>PalmRoute</span></div>',
        unsafe_allow_html=True,
    )


def hero(kicker, title, summary, login=False):
    art = (ASSETS / "grove.svg").read_text()
    cls = "hero loginHero" if login else "hero"
    st.markdown(
        f'<section class="{cls}">{art}<div class="eyebrow">{kicker}</div><h1>{title}</h1><p>{summary}</p></section>',
        unsafe_allow_html=True,
    )


def go(page, bid=None):
    s.page = page
    if bid:
        s.bid = bid
    s.pop("trial", None)


def navbutton(text, page, bid=None, **kw):
    st.button(text, on_click=go, args=(page, bid), **kw)


def logout():
    s.clear()


def login():
    with st.container(key="login"):
        brand()
        left, right = st.columns([1.15, 1], gap="large", vertical_alignment="center")
        with left:
            hero(
                "Collection operations",
                "A route for every batch.",
                "Decide whether to ship palm residue, hold it, or share a trip based on what each facility can process and what the load could earn.",
                True,
            )
        with right:
            st.header("Sign in")
            with st.form("signin"):
                user = st.text_input("Username", autocomplete="username")
                password = st.text_input(
                    "Password", type="password", autocomplete="current-password"
                )
                submitted = st.form_submit_button(
                    "Sign in", type="primary", width="stretch"
                )
            if submitted:
                if hmac.compare_digest(
                    user.strip().encode(), USER.encode()
                ) and hmac.compare_digest(password.encode(), PASSWORD.encode()):
                    s.operator = USER
                    go("Overview")
                    st.rerun()
                st.error(
                    "Username or password is incorrect. Check both fields and try again."
                )
            if (
                "PALMROUTE_PASSWORD" not in os.environ
                and "PALMROUTE_USER" not in os.environ
            ):
                st.info(
                    "**Workspace access**  \nUsername: `operator`  ·  Password: `PalmDemo26!`"
                )
        st.caption(
            "Independent project · Facility and cost assumptions are illustrative."
        )


if not s.get("operator"):
    login()
    st.stop()


@st.cache_resource
def dataset():
    data = load_data()
    cfg = load_config()
    return (
        data,
        {r.batch_id: batch_from_row(r, cfg) for r in data.batches.itertuples()},
        cfg,
    )


D, SAMPLES, BASE = dataset()
edits = store.batches()
records = {**SAMPLES, **edits}
history = store.history()
page = s.get("page", "Overview")
bid = s.get("bid", "B0008")
batch = records[bid]
cfg = BASE.replace(**store.costs(bid))


def region(value):
    return {"AlAhsa": "Al-Ahsa", "AlJouf": "Al-Jouf"}.get(value, value)


def evaluate(b, settings):
    return decide(
        b, D, settings, pool=list(records.values()) if settings.trip_sar > 0 else None
    )


def product(value):
    return label(value).replace("_", " ")


def stat(title, value):
    st.markdown(
        f'<div class="stat"><span>{escape(title)}</span><strong>{escape(str(value))}</strong></div>',
        unsafe_allow_html=True,
    )


with st.sidebar:
    brand()
    st.markdown('<div class="side-label">Workspace</div>', unsafe_allow_html=True)
    with st.container(key="workspace_nav", gap="xxsmall"):
        for item, icon in [
            ("Overview", "dashboard"),
            ("Batches", "inventory_2"),
            ("Decision history", "history"),
        ]:
            active = (
                page == item
                or item == "Batches"
                and page
                in {"Batch detail", "Add batch", "Edit measurements", "Compare costs"}
            )
            navbutton(
                item,
                item,
                key="nav" + item,
                icon=f":material/{icon}:",
                width="stretch",
                type="primary" if active else "secondary",
            )
    with st.container(key="navfoot"):
        st.divider()
        st.caption("Signed in as " + s.operator)
        st.button("Sign out", icon=":material/logout:", on_click=logout)


@st.cache_data(show_spinner=False, max_entries=12)
def priorities(inventory, rates, standard, file_hashes):
    """Pick a representative by an explicit metric within each decision category."""
    leaders = {}
    for key in sorted(inventory):
        b = inventory[key]
        settings = standard.replace(**rates.get(key, {}))
        pool = list(inventory.values()) if settings.trip_sar > 0 else None
        r = decide(b, D, settings, pool=pool)
        outcome = r["outcome"]
        if outcome == SHIP:
            opt = r["recommended"]
            metric = opt["batch_net"]
            title = "Highest shipping net"
            evidence = f"{metric:,.2f} SAR after costs at {opt['plant']}."
        elif outcome == REVIEW:
            metric = (
                -date.fromisoformat(b.date).toordinal() if b.date else float("-inf")
            )
            title = "Oldest collection needing review"
            evidence = (
                f"Collected {b.date}. " + (r["review_reasons"] or [r["headline"]])[0]
            )
        elif outcome == UNECONOMICAL:
            opt = r["top_options"][0]
            metric = -opt["batch_net"]
            title = "Largest loss from shipping alone"
            evidence = f"Even the best individual route to {opt['plant']} would lose {metric:,.2f} SAR."
        elif outcome == CONSOLIDATE:
            pool_info = r["consolidation"]
            metric = pool_info["pooled_net"]
            title = "Highest combined trip value"
            evidence = f"{metric:,.2f} SAR across {len(pool_info['batch_ids'])} batches to {pool_info['plant']}."
        else:
            continue
        if title not in leaders or metric > leaders[title][0]:
            leaders[title] = metric, key, evidence
    order = [
        "Oldest collection needing review",
        "Highest shipping net",
        "Highest combined trip value",
        "Largest loss from shipping alone",
    ]
    return [(title, *leaders[title][1:]) for title in order if title in leaders]


def overview():
    with st.container(key="overview_sections", gap=None):
        overview_sections()


def overview_sections():
    hero(
        "Collection workspace",
        "Where should this batch go?",
        "Compare eligible facilities and see what remains after processing and transport. Add a batch or open a routing priority below.",
    )
    st.space(20)
    navbutton("Add batch", "Add batch", type="primary", icon=":material/add:")
    st.space(20)
    for col, (name, v) in zip(
        st.columns(3),
        [
            ("Batches in workspace", len(records)),
            ("Collection regions", len({b.region for b in records.values()})),
            ("Saved decisions", len(history)),
        ],
    ):
        with col:
            stat(name, v)
    st.space(28)
    left, right = st.columns([1.05, 1], gap="medium")
    with left, st.container(border=True):
        st.subheader("Routing priorities")
        st.caption(
            "Across the current register, using each batch’s applied costs. Open a priority to inspect its evidence."
        )
        for title, key, evidence in priorities(
            records, store.all_costs(), BASE, D.file_hashes
        ):
            with st.container(border=True):
                st.markdown(f"**{title}**")
                st.write(evidence)
                navbutton(
                    f"{key} · {region(records[key].region)}",
                    "Batch detail",
                    key,
                    key="priority" + key,
                    icon=":material/arrow_outward:",
                )
    with right, st.container(border=True):
        st.subheader("Residue by region")
        st.caption("Total recorded weight at each collection region.")
        volumes = {}
        for b in records.values():
            volumes[b.region] = volumes.get(b.region, 0) + b.weight_t
        rows = [
            f'<div class="barrow"><span>{escape(region(r))}</span><div class="track"><i style="width:{100 * w / max(volumes.values()):.2f}%"></i></div><b>{w:,.1f} t</b></div>'
            for r, w in sorted(volumes.items(), key=lambda p: -p[1])
        ]
        st.markdown(
            '<div class="bars">' + "".join(rows) + "</div>", unsafe_allow_html=True
        )


def batch_list():
    st.title("Batches")
    navbutton("Add batch", "Add batch", type="primary", icon=":material/add:")
    query = (
        st.text_input(
            "Search by batch ID or region", placeholder="e.g. B0008 or Madinah"
        )
        .strip()
        .casefold()
        .replace("-", "")
    )
    matches = [
        k
        for k in sorted(records, key=lambda k: (records[k].date or "", k), reverse=True)
        if query in k.casefold().replace("-", "")
        or query in records[k].region.casefold().replace("-", "")
    ]
    if not matches:
        st.info("No matching batches. Try another batch ID or region.")
        return
    st.caption(f"{len(matches):,} matching batches")
    with st.container(key="register_box", height=520, border=True):
        for key in matches:
            entry = records[key]
            with st.container(border=True):
                info, action = st.columns([4, 1], vertical_alignment="center")
                info.markdown(f"**{key} · {region(entry.region)}**")
                info.caption(f"{entry.weight_t:g} t · Collected {entry.date}")
                with action:
                    navbutton("Open", "Batch detail", key, key="open_" + key)


def batch_form(edit=False):
    b = batch if edit else None
    navbutton(
        "Back to batch" if edit else "Back to batches",
        "Batch detail" if edit else "Batches",
        type="tertiary",
        icon=":material/arrow_back:",
    )
    st.title("Update measurements" if edit else "Add batch")
    if edit:
        st.caption(f"{bid} · {region(batch.region)}")
        for reason in evaluate(batch, cfg)["review_reasons"]:
            st.warning(reason)
    with st.container(border=True):
        st.subheader("Collection")
        a, c = st.columns(2)
        reg = a.selectbox(
            "Collection region",
            D.regions,
            index=D.regions.index(b.region) if b else 0,
            format_func=region,
        )
        dt = c.date_input(
            "Collection date", value=date.fromisoformat(b.date) if b else date.today()
        )
        st.subheader("Measurements")
        a, c = st.columns(2)
        wt = a.number_input(
            "Batch weight (t)", min_value=0.0, value=b.weight_t if b else None
        )
        moist = c.number_input(
            "Moisture (%)", 0.0, 100.0, value=b.moisture_pct if b else None
        )
        contam = a.number_input(
            "Contamination (%)", 0.0, 100.0, value=b.contamination_pct if b else None
        )
        fl = c.number_input(
            "Fibre length (cm, optional)",
            min_value=0.0,
            value=b.fiber_length_cm if b else None,
            help="Required to assess textile fibre.",
        )
        st.subheader("Material composition")
        mode = st.selectbox(
            "Available evidence",
            ["Measured shares", "Main material only"],
            index=1 if b and b.composition is None else 0,
        )
        comp = dominant = None
        if mode == "Measured shares":
            st.caption(
                "Enter each share by weight. Use zero for materials absent from the batch."
            )
            cols = st.columns(3)
            comp = {
                k: cols[i % 3].number_input(
                    NAMES[k] + " (%)",
                    0.0,
                    100.0,
                    value=float(b.composition[k]) if b and b.composition else 0.0,
                    step=0.1,
                )
                for i, k in enumerate(COMP)
            }
            st.caption(f"Total measured share · {sum(comp.values()):g}% of 100%")
        else:
            dominant = st.selectbox(
                "Main material",
                COMP,
                index=COMP.index(b.dominant_class)
                if b and b.dominant_class in COMP
                else 0,
                format_func=NAMES.get,
            )
            st.caption(
                "This produces a screening estimate. The operator must verify the shares before confirming a shipment."
            )
        if st.button(
            "Update and evaluate" if edit else "Add and evaluate", type="primary"
        ):
            if not wt or moist is None or contam is None or dt is None:
                st.error(
                    "Enter a positive weight, collection date, moisture, and contamination."
                )
            elif comp and abs(sum(comp.values()) - 100) > BASE.comp_sum_tolerance_pts:
                st.error(
                    f"Shares total {sum(comp.values()):g}%. Adjust the measurements to total 100%."
                )
            else:
                key = bid if edit else "PR-" + uuid4().hex[:8].upper()
                origin = "verified" if comp else "dominant_only"
                if b and comp == b.composition and comp:
                    origin = b.composition_source
                store.save_batch(
                    Batch(
                        reg,
                        wt,
                        moist,
                        comp,
                        fl,
                        contam,
                        origin,
                        dominant,
                        key,
                        dt.isoformat(),
                    )
                )
                go("Batch detail", key)
                st.rerun()


def banner(r):
    action = ACTIONS[r["outcome"]]
    best = next(iter(r["top_options"]), None)
    if r["outcome"] == SHIP:
        title = f"Ship to {best['plant']}"
        msg = f"{product(best['product']).capitalize()} gives the highest estimated net value among eligible routes."
    elif r["outcome"] == UNECONOMICAL:
        title = "Hold this batch"
        msg = f"Even the best individual route loses {abs(best['batch_net']):,.2f} SAR. {r['reasons'][0]}."
    elif r["outcome"] == NO_ELIGIBLE:
        title = "Hold for a suitable facility"
        msg = (
            "Every facility–product option fails a technical requirement. "
            + r["reasons"][0]
        )
    elif r["outcome"] == CONSOLIDATE:
        p = r["consolidation"]
        title = f"Combine loads for {p['plant']}"
        msg = (
            f"Sharing one fixed trip charge makes this {product(p['product'])} shipment profitable. Batches: "
            + ", ".join(p["batch_ids"])
        )
    else:
        title = "Review before routing"
        msg = (r["review_reasons"] or [r["clarification"] or r["headline"]])[0]
    tone = "review" if action == "Review" else "hold" if action == "Hold" else ""
    st.markdown(
        f'<section class="result {tone}"><div class="eyebrow">Recommendation · {action}</div><h2>{escape(title)}</h2><p>{escape(msg)}</p></section>',
        unsafe_allow_html=True,
    )
    for reason in r["review_reasons"][1:]:
        st.warning(reason)


def compare():
    navbutton(
        "Back to recommendation",
        "Batch detail",
        type="tertiary",
        icon=":material/arrow_back:",
    )
    st.title("Compare route costs")
    st.caption(f"{bid} · {region(batch.region)} · {batch.weight_t:g} t")
    st.write(
        "Would a different transport rate or trip charge change the recommendation?"
    )
    with st.form("costs-" + bid):
        cols = st.columns(3)
        values = {
            k: cols[i].number_input(
                t,
                min_value=0.0,
                value=float(getattr(cfg, k)),
                step=0.05 if i == 0 else 1.0,
                key="cost-" + k + bid,
            )
            for i, (k, t) in enumerate(COSTS.items())
        }
        if st.form_submit_button("Compare estimates", type="primary"):
            s.trial = values
    if "trial" in s:
        vs = s.trial
        st.caption(
            "The preview uses the submitted rates below. Compare again after editing a field."
        )
        for col, title, settings in zip(
            st.columns(2),
            ["Current estimate", "Trial estimate"],
            [cfg, cfg.replace(**vs)],
        ):
            with col, st.container(border=True):
                st.subheader(title)
                rr = evaluate(batch, settings)
                banner(rr)
                if rr["outcome"] == CONSOLIDATE:
                    st.write(
                        f"**Combined net · {rr['consolidation']['pooled_net']:,.2f} SAR**"
                    )
                if rr["top_options"]:
                    o = rr["top_options"][0]
                    st.write(
                        f"Best individual route · {o['plant']} · {product(o['product'])} · **{o['batch_net']:,.2f} SAR**"
                    )
                st.caption(
                    f"Transport {settings.transport_sar_per_t_km:g} SAR/t/km · Trip {settings.trip_sar:g} SAR · Loading {settings.loading_sar_per_t:g} SAR/t"
                )
        if st.button(
            "Apply trial to this batch",
            disabled=all(getattr(cfg, k) == v for k, v in vs.items()),
        ):
            store.apply_costs(bid, vs)
            go("Batch detail")
            st.rerun()
    if cfg != BASE and st.button("Restore standard costs"):
        store.apply_costs(bid, {})
        go("Batch detail")
        st.rerun()


def detail():
    navbutton("All batches", "Batches", type="tertiary", icon=":material/arrow_back:")
    st.markdown(
        f'<header class="batchhead"><h1>Batch {escape(bid)}</h1><div class="batchfacts"><span>Collection region <b>{escape(region(batch.region))}</b></span><span>Weight <b>{batch.weight_t:g} t</b></span><span>Collected <b>{escape(batch.date or "Unrecorded")}</b></span></div></header>',
        unsafe_allow_html=True,
    )
    r = evaluate(batch, cfg)
    st.space(12)
    banner(r)
    st.space(20)
    if cfg != BASE:
        st.caption("Using this batch’s applied trial costs.")
    opts = r["top_options"]
    if r["outcome"] == CONSOLIDATE:
        p = r["consolidation"]
        measures = [
            ("Combined net value", f"{p['pooled_net']:,.2f} SAR"),
            ("Combined weight", f"{p['total_weight_t']:g} t"),
            ("Intended product", product(p["product"])),
        ]
        st.caption(p["caveat"])
    elif opts:
        o = opts[0]
        measures = [
            (
                "Best individual net"
                if r["outcome"] != SHIP
                else "Estimated net value",
                f"{o['batch_net']:,.2f} SAR",
            ),
            ("Route distance", f"{o['km']:g} km"),
            ("Intended product", product(o["product"])),
        ]
    else:
        measures = []
    if measures:
        for col, (title, value) in zip(st.columns(3), measures):
            with col:
                stat(title, value)
    st.space(20)
    snap = store.snapshot(batch, cfg, r, D.file_hashes, s.operator)
    stamp = store.fingerprint(snap)
    saved = next(
        (entry for entry in history if entry.get("fingerprint") == stamp), None
    )
    price_review = (
        r["outcome"] == REVIEW
        and bool(r["review_reasons"])
        and all("margin is only" in reason for reason in r["review_reasons"])
    )
    with st.container(horizontal=True):
        if r["outcome"] == REVIEW and not price_review:
            navbutton(
                "Update measurements", "Edit measurements", type="primary", key="fix"
            )
        if saved is None and st.button(
            "Save decision",
            type="secondary" if r["outcome"] == REVIEW else "primary",
            icon=":material/bookmark:",
        ):
            store.save(snap)
            st.rerun()
        navbutton(
            "Compare costs",
            "Compare costs",
            icon=":material/tune:",
            type="primary" if price_review else "secondary",
        )
    if saved:
        st.success("Decision saved in history · " + saved["id"])
        if saved["confirmed_by"]:
            st.caption("Shipment plan confirmed by " + saved["confirmed_by"])
        elif r["outcome"] == SHIP:
            with st.expander("Confirm shipment plan"):
                checked = st.checkbox(
                    "I have checked the destination and estimated value.",
                    key="check" + saved["id"],
                )
                if st.button("Confirm shipment plan", disabled=not checked):
                    store.confirm(saved["id"], s.operator)
                    st.rerun()
    st.space(24)
    if opts:
        st.subheader("Route comparison")
        st.caption(
            "Best three or fewer, ranked by estimated net value for this individual batch."
        )
        rows = []
        for opt in opts:
            value = opt["batch_net"]
            tone = "gain" if value >= 0 else "loss"
            rows.append(
                f'<tr><th scope="row">{escape(opt["plant"])}</th><td>{escape(product(opt["product"]))}</td><td>{opt["km"]:g} km</td><td><strong class="{tone}">{value:+,.2f} SAR</strong></td></tr>'
            )
        st.markdown(
            '<div class="routepanel"><table><thead><tr><th>Facility</th><th>Product</th><th>Distance</th><th>Batch net</th></tr></thead><tbody>'
            + "".join(rows)
            + "</tbody></table></div>",
            unsafe_allow_html=True,
        )
        st.space(16)
        with st.expander("Revenue and cost breakdown"):
            i = st.selectbox(
                "Route",
                range(len(opts)),
                format_func=lambda i: (
                    opts[i]["plant"] + " · " + product(opts[i]["product"])
                ),
                key="ledger" + bid,
            )
            o = opts[i]
            items = [
                ("Sales revenue", o["revenue_total"]),
                ("Processing", -o["processing_total"]),
                ("Transport", -o["transport_total"]),
                ("Loading", -o["loading_total"]),
                ("Fixed trip charge", -o["trip_total"]),
                ("Estimated net value", o["batch_net"]),
            ]
            scale = max(abs(v) for _, v in items) or 1
            ledger = []
            for name, v in items:
                tone = "income" if v >= 0 else "expense"
                ledger.append(
                    f'<div class="costrow"><span>{name}</span><div class="rail"><i class="{tone}" style="width:{abs(v) / scale * 100:.1f}%"></i></div><b>{v if v else 0:,.2f} SAR</b></div>'
                )
            st.markdown(
                '<div class="costledger">' + "".join(ledger) + "</div>",
                unsafe_allow_html=True,
            )
            if batch.composition:
                nearest = baseline_nearest(batch, D, cfg)
                st.markdown("**Nearest-facility comparison**")
                plant = D.plants[nearest["plant_id"]]["name"]
                if nearest["ships"]:
                    st.write(
                        f"The nearest eligible facility is {plant}. Its best product is {product(nearest['product'])}, with an estimated net of {nearest['batch_net']:,.2f} SAR."
                    )
                else:
                    st.write(
                        f"The nearest eligible facility is {plant}. Its best individual shipment would lose money or break even, so the nearest-facility policy holds the batch."
                    )
    with st.expander(f"Excluded facility and product options ({len(r['rejections'])})"):
        if r["rejections"]:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Facility": o["plant"],
                            "Product": product(o["product"]),
                            "Reason": o["detail"],
                        }
                        for o in r["rejections"]
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
        else:
            st.write("No exclusions recorded.")
    with st.expander("Batch measurements and sources"):
        st.write(
            f"Moisture **{batch.moisture_pct:g}%** · Contamination **{batch.contamination_pct:g}%** · Fibre length **{str(batch.fiber_length_cm) + ' cm' if batch.fiber_length_cm is not None else 'Unmeasured'}**"
        )
        if batch.composition:
            st.markdown("**Material composition by weight**")
            bars = [
                f'<div class="costrow"><span>{NAMES[k]}</span><div class="rail"><i class="income" style="width:{v}%"></i></div><b>{v:g}%</b></div>'
                for k, v in batch.composition.items()
            ]
            st.markdown(
                '<div class="costledger">' + "".join(bars) + "</div>",
                unsafe_allow_html=True,
            )
        else:
            st.write("Main material only · " + NAMES[batch.dominant_class])
        navbutton("Edit measurements", "Edit measurements")
        st.caption(
            "Collection records: data/batches.csv. Operator entries and edits: workspace database. Facilities: plants.csv. Distances: distances_km.csv. Yields, prices and processing costs: products.csv. Transport, loading and trip charges: config.json or the applied batch trial."
        )


def decision_history():
    st.title("Decision history")
    st.caption(
        "Saved recommendations and operator confirmations, newest first. Times are UTC."
    )
    if not history:
        st.info(
            "No decisions saved yet. Open a batch and choose Save decision to create the first record."
        )
        navbutton("Browse batches", "Batches", type="primary")
        return
    q = (
        st.text_input(
            "Find a saved decision", placeholder="Batch ID, region or record ID"
        )
        .strip()
        .lower()
        .replace("-", "")
    )
    seen = False
    for e in history:
        b, r = e["inputs"], e["result"]
        if q not in (b["batch_id"] + b["region"] + e["id"]).lower().replace("-", ""):
            continue
        seen = True
        with st.expander(
            f"{ACTIONS[r['outcome']]} · {b['batch_id']} · {region(b['region'])} · {e['ts'][:19].replace('T', ' ')} UTC"
        ):
            st.write(r["headline"])
            st.caption(
                f"Record {e['id']} · Saved by {e['operator']} · "
                + (
                    "Confirmed by " + e["confirmed_by"]
                    if e["confirmed_by"]
                    else "No shipment confirmation"
                )
            )
            if r.get("consolidation", {}).get("status") == "credible":
                st.write("Shared trip · " + ", ".join(r["consolidation"]["batch_ids"]))
            with st.expander("Saved inputs and cost assumptions"):
                st.json(
                    {
                        "measurements": {
                            k: v for k, v in b.items() if k != "composition_source"
                        },
                        "costs": {k: e["config"][k] for k in COSTS},
                        "source_file_hashes": e["data_hashes"],
                    },
                    expanded=True,
                )
            if b["batch_id"] in records:
                navbutton(
                    "Open current batch",
                    "Batch detail",
                    b["batch_id"],
                    key="history" + e["id"],
                )
    if not seen:
        st.info("No saved decisions match this search.")


if page == "Overview":
    overview()
elif page == "Batches":
    batch_list()
elif page in {"Add batch", "Edit measurements"}:
    batch_form(page == "Edit measurements")
elif page == "Compare costs":
    compare()
elif page == "Decision history":
    decision_history()
else:
    detail()
st.divider()
st.caption(
    "PalmRoute · Estimates use illustrative facility, yield and cost assumptions."
)
