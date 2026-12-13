GATEWAY LATENCY EARLY WARNING - CODE (SYNTHETIC DATA, CLEANING, JOIN, EDA, DETECTION, SPAN STITCHING)
----------------------------------------------------------
Status: PROTOTYPE. All data here is SYNTHETIC. Profiles (row counts, status mix, percentiles, lag ranges, duplicate and null rates) follow the project walkthrough. Injected incidents are ground truth for evaluation only and are never model features.
Ids: trace_id, span_id and parent_span_id are all 16 hex characters (same shape as the b3 trace id). The real span and parent field names are TO CONFIRM; the script assumes spanId and parentId in the CFS/PCI JSON and spanId on DPS.
Files: gateway_latency_ews.py (script below), eda_overview.png (6-panel EDA figure), run_output.txt (captured run).
Run: python gateway_latency_ews.py   (needs pandas, numpy, matplotlib, scikit-learn; seed 42)
----------------------------------------------------------
PART MAP
Part 1 config: counts, uri shares, three injected incidents on 2026-12-11 ET (cfs_slowdown 02:00-02:40, pci_error_burst 08:00-08:20, dps_overhead_spike 12:00-12:20).
Part 2 generate: latent truth per request, then three Splunk-shaped raw sources. DPS native fields (TimeStamp, b3TraceId, endpoints, httpCode, responseTimeMs, spanId). CFS and PCI as JSON _raw strings with trace-id, spanId, parentId and a message holding STATUS=[..] and duration=.. ms, so the regex step is exercised. Child spans start 2-25 ms after the DPS request and overlap. PCI gets 329 traces with a second span (child of the first PCI span) and 90 rows with the STATUS token missing.
Part 3 clean: rename, resolution-safe epoch-ms, regex extraction, PCI dedupe (longest duration, first non-null status per trace), -1 fill.
Part 4 join: DPS spine, left joins to CFS and PCI on trace_id.
Part 5 EDA: per-source profile, duplicate and null rates, join coverage, DPS-to-child lag, latency and status by uri, fail-fast check, log-correlation, plots.
Part 6 features and detection: feature matrix with a key frame (trace_id, time, uri kept out of X), Layer 1 robust-z on 10-minute windows with downstream-first attribution, Layer 2 Isolation Forest compared three ways (request-only, same-window context which leaks, trailing-window context which an online system could use).
Part 7 span stitching: span table from all three sources, tree per trace_id from span_id and parent_span_id, self time per span (duration minus the union of child intervals), hop localization (error origin if a span has 5xx and no 5xx child, otherwise the span whose self time is most above its service's normal), evaluated against the injected truth.
Part 8 lessons learnt: the earlier hand-weighted additive score (2 * gated_error + 3 * latency_extreme + 4 * app_related_error, alert if score > threshold) tested on the same synthetic data with one-factor sweeps and a 135-configuration grid. The exact term definitions are TO CONFIRM; the script uses stated ASSUMPTIONS (gated_error = window has at least gate_n requests and at least 3 5xx; latency_extreme = at least 2 requests slower than lat_cut ms; app_related_error = at least 2 DPS 5xx with no downstream 5xx) so the brittleness can be demonstrated, not so it can be claimed as the original rule.
----------------------------------------------------------
SCRIPT
```python
"""
Gateway latency early warning: synthetic data, cleaning, join, EDA, baseline detection.
Everything here is SYNTHETIC. Profiles mimic the counts and percentiles seen in the walkthrough.
"""
import json
import re
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import IsolationForest
from sklearn.metrics import roc_auc_score, average_precision_score

SEED = 42
rng = np.random.default_rng(SEED)
ET = "America/New_York"
START = pd.Timestamp("2026-12-10 18:50", tz=ET)
END = pd.Timestamp("2026-12-11 16:00", tz=ET)

# ------------------------------------------------------------------
# Part 1: configuration (profiles copied from the walkthrough)
# ------------------------------------------------------------------
N_DPS = 3552
N_DUP_PCI_TRACES = 329       # PCI traces that appear twice
N_PCI_NULL_STATUS = 90       # PCI rows where STATUS=[..] regex misses
P_HAS_CFS = 3363 / 3552      # CFS rows are one per trace, no duplicates
P_HAS_PCI = 3394 / 3552      # PCI unique traces

DPS_URIS = {   # uri : (share, own_overhead_median_ms, p_parallel)
    "/digital-loan-submissions/activities/v3":        (0.30, 90, 0.5),
    "/digital-loan-submissions/eligible-accounts/v4": (0.25, 40, 0.5),
    "/digital-loan-submissions/loans/v4":             (0.30, 60, 0.0),
    "/digital-loan-submissions/preferences/v1":       (0.15, 50, 1.0),   # 4th path is a placeholder
}
CFS_URIS = {"/mychase-loan/offers": 1704 / 3363, "/mychase-loan/request": 1659 / 3363}
PCI_URIS = {"/pci/account-lookup": 1889 / 3723, "/pci/tokenize": 1834 / 3723}

# injected incidents (ground truth for evaluation only, never a model feature)
INCIDENTS = [
    dict(name="cfs_slowdown", layer="cfs", start="2026-12-11 02:00", end="2026-12-11 02:40", mult=4.0),
    dict(name="pci_error_burst", layer="pci", start="2026-12-11 08:00", end="2026-12-11 08:20", p_err=0.35),
    dict(name="dps_overhead_spike", layer="dps", start="2026-12-11 12:00", end="2026-12-11 12:20", mult=3.0),
]
for inc in INCIDENTS:
    inc["start"] = pd.Timestamp(inc["start"], tz=ET)
    inc["end"] = pd.Timestamp(inc["end"], tz=ET)


def lognormal_from_quantiles(p50, p95, size):
    mu = np.log(p50)
    sigma = (np.log(p95) - mu) / 1.645
    return rng.lognormal(mu, sigma, size)


def hex16(n):
    """16-hex-char ids (64-bit), same shape as the b3 trace id; used for trace, span and parent span ids."""
    v = rng.integers(0, 2**32, (n, 2), dtype=np.uint64)
    return [f"{a:08x}{b:08x}" for a, b in v]


# ------------------------------------------------------------------
# Part 2: generate the three raw sources
# ------------------------------------------------------------------
def diurnal_times(n):
    minutes = int((END - START).total_seconds() // 60)
    mins = np.arange(minutes)
    hours = ((START + pd.to_timedelta(mins, unit="m")).hour).to_numpy()
    w = 0.4 + 0.6 * np.exp(-((hours - 14) ** 2) / 40.0)       # busier mid-afternoon
    w = w / w.sum()
    picks = rng.choice(mins, n, p=w)
    ms = rng.integers(0, 60000, n)
    t = START + pd.to_timedelta(picks, unit="m") + pd.to_timedelta(ms, unit="ms")
    return pd.Series(t).sort_values().reset_index(drop=True)


def in_window(t, inc):
    return (t >= inc["start"]) & (t < inc["end"])


def generate_truth():
    """One row per customer request with all latent values. Raw sources are derived from this."""
    t = diurnal_times(N_DPS)
    uris = list(DPS_URIS)
    uri = rng.choice(uris, N_DPS, p=[DPS_URIS[u][0] for u in uris])
    df = pd.DataFrame({"t": t, "trace_id": hex16(N_DPS), "dps_uri": uri})
    df["span_dps"] = hex16(N_DPS)
    df["has_cfs"] = rng.random(N_DPS) < P_HAS_CFS
    df["has_pci"] = rng.random(N_DPS) < P_HAS_PCI
    df["span_cfs"] = hex16(N_DPS); df["span_pci"] = hex16(N_DPS); df["span_pci2"] = hex16(N_DPS)
    df["cfs_off"] = rng.uniform(2, 20, N_DPS)          # child span starts 2-20 ms (CFS) / 2-25 ms (PCI) after DPS
    df["pci_off"] = rng.uniform(2, 25, N_DPS)
    df["pci2_off"] = rng.uniform(2, 25, N_DPS)         # second PCI span starts after its parent (first PCI span)
    df["has_pci2"] = False
    df.loc[rng.choice(df.index[df.has_pci].to_numpy(), N_DUP_PCI_TRACES, replace=False), "has_pci2"] = True

    # downstream durations: base lognormal plus a slow tail mixture
    base_cfs = lognormal_from_quantiles(137, 380, N_DPS)
    slow = rng.random(N_DPS) < 0.02
    base_cfs[slow] = lognormal_from_quantiles(600, 1400, slow.sum())
    df["cfs_ms"] = np.clip(base_cfs, 20, 3490)
    df["pci_ms"] = np.clip(lognormal_from_quantiles(77, 221, N_DPS), 9, 1141)
    df["overhead_ms"] = [lognormal_from_quantiles(DPS_URIS[u][1], DPS_URIS[u][1] * 2.2, 1)[0] for u in df.dps_uri]

    df["cfs_uri"] = rng.choice(list(CFS_URIS), N_DPS, p=list(CFS_URIS.values()))
    df["pci_uri"] = rng.choice(list(PCI_URIS), N_DPS, p=list(PCI_URIS.values()))
    df["cfs_status"] = rng.choice([200, 500, 400, 503, 404], N_DPS, p=[.9806, .0077, .0059, .0048, .0010])
    p = np.array([.9663, .0040, .0038, .0035, .0008]); p = p / p.sum()
    df["pci_status"] = rng.choice([200, 500, 400, 503, 404], N_DPS, p=p)

    df["pci2_ms"] = np.clip(df.pci_ms * rng.uniform(0.3, 0.9, N_DPS), 9, None)
    df["incident"] = ""
    df["pci_extra_err"] = False
    for inc in INCIDENTS:
        m = in_window(df.t, inc)
        df.loc[m, "incident"] = inc["name"]
        if inc["layer"] == "cfs":
            df.loc[m, "cfs_ms"] = np.clip(df.loc[m, "cfs_ms"] * inc["mult"], 20, 3490)
        if inc["layer"] == "dps":
            df.loc[m, "overhead_ms"] = df.loc[m, "overhead_ms"] * inc["mult"]
        if inc["layer"] == "pci":
            hit = m & (rng.random(N_DPS) < inc["p_err"])
            df.loc[hit, "pci_status"] = 503
            df.loc[hit, "pci_extra_err"] = True

    # DPS duration = own overhead + end of the latest child span (children overlap, starting 2-25 ms in)
    c_end = np.where(df.has_cfs, df.cfs_off + df.cfs_ms, 0.0)
    q_end = np.where(df.has_pci, df.pci_off + df.pci_ms, 0.0)
    df["dps_ms"] = (df.overhead_ms + 20 + np.maximum(c_end, q_end)).round().astype(int)

    # DPS status: baseline errors (2.2% 5xx, 0.3% 4xx, mostly eligible-accounts) plus propagated PCI burst
    r = rng.random(N_DPS)
    elig = df.dps_uri.str.contains("eligible-accounts")
    p5 = np.where(elig, 0.045, 0.0095)
    status = np.full(N_DPS, 200)
    status[r < p5] = rng.choice([500, 502, 503], (r < p5).sum())
    status[(r >= p5) & (r < p5 + 0.003)] = 400
    prop = df.pci_extra_err.to_numpy() & (rng.random(N_DPS) < 0.7)
    status[prop] = 502
    df["dps_status"] = status
    fast = df.dps_status >= 500
    df.loc[fast, "dps_ms"] = rng.integers(80, 210, fast.sum())   # fail fast
    # ground truth hop (evaluation only): the span an incident actually degraded
    df["truth_hop"] = ""
    df.loc[(df.incident == "cfs_slowdown") & df.has_cfs, "truth_hop"] = "cfs"
    df.loc[df.pci_extra_err & df.has_pci, "truth_hop"] = "pci"
    df.loc[df.incident == "dps_overhead_spike", "truth_hop"] = "dps"
    return df


def fmt_iso(ts, utc=False):
    ts = ts.dt.tz_convert("UTC") if utc else ts
    s = ts.dt.strftime("%Y-%m-%dT%H:%M:%S.%f").str[:-3]
    return s + ("Z" if utc else ts.dt.strftime("%z"))


def build_raw(df):
    # ---- DPS: native Splunk fields (spanId is SYNTHETIC; real field name unconfirmed)
    dps = pd.DataFrame({
        "TimeStamp": fmt_iso(df.t), "b3TraceId": df.trace_id, "endpoints": df.dps_uri,
        "httpCode": df.dps_status, "responseTimeMs": df.dps_ms, "spanId": df.span_dps,
    })

    # ---- CFS: JSON log, one row per trace, parent is the DPS span
    cf = df[df.has_cfs].copy()
    cf["t2"] = cf.t + pd.to_timedelta(cf.cfs_off, unit="ms")
    cf["dur"] = cf.cfs_ms.round().astype(int)
    raw = [json.dumps({"timestamp": a, "trace-id": b, "spanId": sp, "parentId": pa, "requestURI": c,
                       "message": f"... STATUS=[{s}] ... duration={d} ms"})
           for a, b, sp, pa, c, s, d in zip(fmt_iso(cf.t2, utc=True), cf.trace_id, cf.span_cfs, cf.span_dps,
                                            cf.cfs_uri, cf.cfs_status, cf.dur)]
    cfs = pd.DataFrame({"_raw": raw, "sourcetype": "cfs_mychase_loan_request_aws_st"})
    cfs.loc[cf.cfs_uri.str.endswith("offers").to_numpy(), "sourcetype"] = "cfs_mychase_loan_offers_aws_st"

    # ---- PCI: first span (parent = DPS span); 329 traces also log a second span (parent = first PCI span)
    p1 = df[df.has_pci].copy()
    p1["t2"] = p1.t + pd.to_timedelta(p1.pci_off, unit="ms")
    p1["dur"] = p1.pci_ms.round().astype(int); p1["sp"] = p1.span_pci; p1["pa"] = p1.span_dps
    p2 = df[df.has_pci2].copy()
    p2["t2"] = p2.t + pd.to_timedelta(p2.pci_off + p2.pci2_off, unit="ms")
    p2["dur"] = p2.pci2_ms.round().astype(int); p2["sp"] = p2.span_pci2; p2["pa"] = p2.span_pci
    pc = pd.concat([p1, p2]).sort_values("t2").reset_index(drop=True)
    miss = np.zeros(len(pc), bool); miss[rng.choice(len(pc), N_PCI_NULL_STATUS, replace=False)] = True
    msgs = [f"... duration={d} ms" if m else f"... STATUS=[{s}] ... duration={d} ms"
            for d, s, m in zip(pc.dur, pc.pci_status, miss)]
    raw = [json.dumps({"@timestamp": a, "trace-id": b, "spanId": sp, "parentId": pa, "message": m})
           for a, b, sp, pa, m in zip(fmt_iso(pc.t2, utc=True), pc.trace_id, pc.sp, pc.pa, msgs)]
    pci = pd.DataFrame({"_raw": raw, "requestURI": ["POST " + u + " HTTP/1.1" for u in pc.pci_uri],
                        "sourcetype": "ci_pci_ci_mcl_aws_hec_st"})
    return dps, cfs, pci


# ------------------------------------------------------------------
# Part 3: clean (mirror the rex / rename / epoch-ms logic from the SPL)
# ------------------------------------------------------------------
EPOCH = pd.Timestamp("1970-01-01", tz="UTC")


def to_epoch_ms(s, fmt=None):
    """Resolution-safe epoch milliseconds (pandas 3 may parse to us or s, not ns)."""
    return (pd.to_datetime(s, utc=True, format=fmt) - EPOCH) // pd.Timedelta(milliseconds=1)


def clean_dps(raw):
    d = raw.dropna(subset=["TimeStamp", "b3TraceId", "endpoints", "httpCode", "responseTimeMs"]).copy()
    d = d.rename(columns={"TimeStamp": "t", "b3TraceId": "trace_id", "endpoints": "uri",
                          "httpCode": "status_code", "responseTimeMs": "duration_ms", "spanId": "span_id"})
    d["parent_span_id"] = np.nan                         # DPS is the root span
    d["time"] = to_epoch_ms(d.t.str.replace(r"([+-]\d{2})(\d{2})$", r"\1:\2", regex=True))
    return d[["time", "trace_id", "span_id", "parent_span_id", "uri", "status_code", "duration_ms"]].reset_index(drop=True)


def parse_json_logs(raw, ts_key, uri_from):
    rows = []
    for _, r in raw.iterrows():
        j = json.loads(r["_raw"])
        msg = j["message"]
        st = re.search(r"STATUS=\[([^\]]+)\]", msg)
        du = re.search(r"duration=(\d+)\s*ms", msg)
        uri = j["requestURI"] if uri_from == "json" else re.search(r"(/[^\s]+)", r["requestURI"]).group(1)
        rows.append({"time": to_epoch_ms(pd.Series([j[ts_key]])).iloc[0], "trace_id": j["trace-id"], "uri": uri,
                     "span_id": j.get("spanId"), "parent_span_id": j.get("parentId"),
                     "status_code": float(st.group(1)) if st else np.nan,
                     "duration_ms": int(du.group(1)) if du else np.nan, "message": msg})
    return pd.DataFrame(rows)


def dedupe_pci(p):
    """Keep the longest duration and the first non-null status per trace_id."""
    p = p.sort_values("time")
    first_status = p.groupby("trace_id")["status_code"].first()          # first() skips NaN
    keep = p.sort_values("duration_ms", ascending=False).drop_duplicates("trace_id").copy()
    keep["status_code"] = keep.trace_id.map(first_status)
    keep["status_code"] = keep.status_code.fillna(-1).astype(int)
    return keep.sort_values("time").reset_index(drop=True)


# ------------------------------------------------------------------
# Part 4: join
# ------------------------------------------------------------------
def join_three(dps, cfs, pci):
    j = dps.add_prefix("dps_").rename(columns={"dps_trace_id": "trace_id"})
    j = j.merge(cfs[["trace_id", "time", "uri", "status_code", "duration_ms"]].add_prefix("cfs_")
                .rename(columns={"cfs_trace_id": "trace_id"}), on="trace_id", how="left")
    j = j.merge(pci[["trace_id", "time", "uri", "status_code", "duration_ms"]].add_prefix("pci_")
                .rename(columns={"pci_trace_id": "trace_id"}), on="trace_id", how="left")
    j["t_et"] = (EPOCH + pd.to_timedelta(j.dps_time, unit="ms")).dt.tz_convert(ET)
    return j


# ------------------------------------------------------------------
# Part 5: EDA helpers
# ------------------------------------------------------------------
def profile(name, d):
    q = d.duration_ms.quantile([.5, .95, .99])
    st = d.status_code.value_counts(dropna=False).sort_index()
    print(f"\n[{name}] rows={len(d):,} unique_trace={d.trace_id.nunique():,} uri_values={d.uri.nunique()}")
    print(f"  duration_ms min={d.duration_ms.min():.0f} p50={q[.5]:.0f} p95={q[.95]:.0f} p99={q[.99]:.0f} max={d.duration_ms.max():.0f}")
    print("  status:", {int(k) if pd.notna(k) else "null": int(v) for k, v in st.items()})


# ------------------------------------------------------------------
# Part 7: span stitching and hop localization (trace_id -> span tree -> exact hop)
# ------------------------------------------------------------------
def build_span_table(dps, cfs, pci_all):
    cols = ["trace_id", "span_id", "parent_span_id", "service", "uri", "start_ms", "duration_ms", "status_code"]
    parts = []
    for name, d in (("dps", dps), ("cfs", cfs), ("pci", pci_all)):
        p = d.rename(columns={"time": "start_ms"}).assign(service=name)
        parts.append(p[cols])
    sp = pd.concat(parts, ignore_index=True)
    return sp.drop_duplicates(["trace_id", "span_id"])            # same span_id twice = repeated log line, not a new call


def merged_length(intervals):
    total, cur_s, cur_e = 0.0, None, None
    for s_, e_ in sorted(intervals):
        if cur_e is None or s_ > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s_, e_
        else:
            cur_e = max(cur_e, e_)
    if cur_e is not None:
        total += cur_e - cur_s
    return total


def span_self_times(sp):
    """Self time = span duration minus the time covered by its children (union of child intervals, so overlap is handled)."""
    rows = []
    for tid, g in sp.groupby("trace_id", sort=False):
        ids = set(g.span_id)
        kids = {}
        for r in g.itertuples():
            if isinstance(r.parent_span_id, str) and r.parent_span_id in ids:
                kids.setdefault(r.parent_span_id, []).append(r)
        n_roots = sum(1 for r in g.itertuples() if not (isinstance(r.parent_span_id, str) and r.parent_span_id in ids))
        for r in g.itertuples():
            lo, hi = r.start_ms, r.start_ms + r.duration_ms
            iv = [(max(c.start_ms, lo), min(c.start_ms + c.duration_ms, hi)) for c in kids.get(r.span_id, [])]
            iv = [(a, b) for a, b in iv if b > a]
            has_err_child = any(c.status_code >= 500 for c in kids.get(r.span_id, []))
            rows.append((tid, r.span_id, r.parent_span_id, r.service, r.uri, r.duration_ms, r.status_code,
                         max(r.duration_ms - merged_length(iv), 0.0), has_err_child, n_roots))
    return pd.DataFrame(rows, columns=["trace_id", "span_id", "parent_span_id", "service", "uri", "duration_ms",
                                       "status_code", "self_ms", "err_child", "n_roots"])


def localize_hop(st, base_self):
    """Hop = error origin if any span has 5xx and no 5xx child; otherwise the span whose self time is most
    above its service's normal self time."""
    st = st.copy()
    st["ratio"] = st.self_ms / st.service.map(base_self)
    st["err_origin"] = (st.status_code >= 500) & (~st.err_child)
    out = []
    for tid, g in st.groupby("trace_id", sort=False):
        pick = g[g.err_origin].sort_values("self_ms", ascending=False) if g.err_origin.any() else g.sort_values("ratio", ascending=False)
        h = pick.iloc[0]
        root_dur = g.duration_ms.max()
        out.append((tid, h.service, h.uri, h.span_id, h.parent_span_id, h.self_ms, h.self_ms / root_dur,
                    "error_origin" if g.err_origin.any() else "self_time", int(g.n_roots.iloc[0]) > 1))
    return pd.DataFrame(out, columns=["trace_id", "hop_service", "hop_uri", "hop_span_id", "hop_parent_span_id",
                                      "hop_self_ms", "hop_share", "hop_rule", "partial_tree"])


# ------------------------------------------------------------------
# Part 8: lessons learnt - the earlier hand-weighted additive score, and why it was brittle
#   score = 2 * gated_error + 3 * latency_extreme + 4 * app_related_error ; alert if score > T
# The exact term definitions are TO CONFIRM; the definitions below are ASSUMPTIONS used to test the idea on synthetic data.
# ------------------------------------------------------------------
def legacy_score_windows(f, freq="10min", gate_n=20, lat_cut=1000, lat_min=2, err_min=3, app_min=2):
    g = f.assign(win=f.t_et.dt.floor(freq))
    cs, ps = g.cfs_status_code.fillna(0), g.pci_status_code.fillna(0)
    down5 = (cs >= 500) | (ps >= 500)
    g["e5"] = (g.dps_status_code >= 500) | down5                     # any 5xx in the request
    g["app5"] = (g.dps_status_code >= 500) & ~down5                  # DPS 5xx with no downstream 5xx: the application itself
    g["lat"] = g.dps_duration_ms > lat_cut
    a = g.groupby("win").agg(n=("trace_id", "size"), e5=("e5", "sum"), app5=("app5", "sum"), lat=("lat", "sum"),
                             inc=("incident", lambda x: (x != "").mean()))
    a["gated_error"] = ((a.n >= gate_n) & (a.e5 >= err_min)).astype(int)          # gate: minimum volume and error count
    a["latency_extreme"] = (a.lat >= lat_min).astype(int)
    a["app_related_error"] = (a.app5 >= app_min).astype(int)
    a["score"] = 2 * a.gated_error + 3 * a.latency_extreme + 4 * a.app_related_error
    a["is_incident"] = a.inc >= 0.5
    return a


def legacy_eval(a, T):
    al = a.score > T
    tp = int((al & a.is_incident).sum()); fp = int((al & ~a.is_incident).sum()); fn = int((~al & a.is_incident).sum())
    return tp, fp, fn


def run_legacy_study(f):
    base = dict(freq="10min", gate_n=20, lat_cut=1000, lat_min=2, err_min=3, app_min=2); T0 = 4
    a = legacy_score_windows(f, **base)
    tp, fp, fn = legacy_eval(a, T0)
    print(f"\n=== LESSONS LEARNT: hand-weighted score 2*gated_error + 3*latency_extreme + 4*app_related_error (alert if score > {T0}) ===")
    print(f"default config {base}: windows={len(a)} incident_windows={int(a.is_incident.sum())} TP={tp} FP={fp} FN={fn}")
    inc_rows = a[a.is_incident][["n", "e5", "app5", "lat", "gated_error", "latency_extreme", "app_related_error", "score"]]
    print(inc_rows.to_string())
    print("score values seen across all windows:", a.score.value_counts().sort_index().to_dict())
    print("\none-factor sweeps (everything else at default); columns TP FP FN")
    sweeps = {"threshold T": [("T", v) for v in (2, 3, 4, 5, 6, 8)],
              "gate_n (min requests)": [("gate_n", v) for v in (5, 10, 20, 30, 40)],
              "lat_cut (ms)": [("lat_cut", v) for v in (600, 800, 1000, 1500, 2000)],
              "window size": [("freq", v) for v in ("5min", "10min", "15min", "30min")]}
    grid_rows = []
    for title, opts in sweeps.items():
        line = []
        for k, v in opts:
            cfg = dict(base); T = T0
            if k == "T": T = v
            else: cfg[k] = v
            aa = legacy_score_windows(f, **cfg); t_, f_, n_ = legacy_eval(aa, T)
            line.append(f"{k}={v}: {t_}/{f_}/{n_}")
        print(f"  {title:24s} " + " | ".join(line))
    for T in (2, 3, 4, 5, 6):
        for gate_n in (10, 20, 30):
            for lat_cut in (800, 1000, 1500):
                for freq in ("5min", "10min", "15min"):
                    aa = legacy_score_windows(f, freq=freq, gate_n=gate_n, lat_cut=lat_cut)
                    t_, f_, n_ = legacy_eval(aa, T)
                    grid_rows.append((T, gate_n, lat_cut, freq, t_, f_, n_, t_ / max(t_ + n_, 1), t_ / max(t_ + f_, 1)))
    gr = pd.DataFrame(grid_rows, columns=["T", "gate_n", "lat_cut", "freq", "TP", "FP", "FN", "recall", "precision"])
    print(f"\ngrid of {len(gr)} reasonable configurations: recall ranges {gr.recall.min():.2f}-{gr.recall.max():.2f}, "
          f"false alerts per run {gr.FP.min()}-{gr.FP.max()}; configs with recall >= 0.8 and FP <= 2: {int(((gr.recall >= .8) & (gr.FP <= 2)).sum())} of {len(gr)}")
    by_inc = []
    for name in ("cfs_slowdown", "pci_error_burst", "dps_overhead_spike"):
        w_ = f.assign(win=f.t_et.dt.floor("10min"))
        wins = w_[w_.incident == name].win.unique()
        fired = int((a.loc[a.index.isin(wins), "score"] > T0).sum())
        by_inc.append(f"{name}: {fired}/{len(wins)} windows fired")
    print("default config, windows fired per injected incident:", "; ".join(by_inc))


def main():
    truth = generate_truth()
    dps_raw, cfs_raw, pci_raw = build_raw(truth)
    print("RAW SHAPES  dps", dps_raw.shape, " cfs", cfs_raw.shape, " pci", pci_raw.shape)
    print(cfs_raw._raw.iloc[0]); print(pci_raw._raw.iloc[0], "|", pci_raw.requestURI.iloc[0])

    dps = clean_dps(dps_raw)
    cfs = parse_json_logs(cfs_raw, "timestamp", "json")
    pci_all = parse_json_logs(pci_raw, "@timestamp", "requestURI")
    pci = dedupe_pci(pci_all)

    print("\n=== PROFILE (before dedupe) ===")
    profile("DPS", dps); profile("CFS", cfs); profile("PCI raw", pci_all)
    print(f"\nPCI duplicate traces: {int(pci_all.trace_id.duplicated().sum())} "
          f"({pci_all.trace_id.duplicated().sum() / pci_all.trace_id.nunique():.1%} of unique traces)")
    print(f"PCI null status rows: {int(pci_all.status_code.isna().sum())} ({pci_all.status_code.isna().mean():.1%})")
    print("\n=== PROFILE (after dedupe + -1 fill) ===")
    profile("PCI clean", pci)

    j = join_three(dps, cfs, pci)
    print(f"\nJOIN rows={len(j):,}  dps->cfs coverage={j.cfs_time.notna().mean():.1%}  dps->pci coverage={j.pci_time.notna().mean():.1%}")
    lag_c = (j.cfs_time - j.dps_time).dropna(); lag_p = (j.pci_time - j.dps_time).dropna()
    print(f"lag ms: cfs min={lag_c.min():.0f} max={lag_c.max():.0f}   pci min={lag_p.min():.0f} max={lag_p.max():.0f}")

    print("\n=== LATENCY BY DPS URI ===")
    print(j.groupby("dps_uri").dps_duration_ms.describe(percentiles=[.5, .95, .99]).round(0).to_string())
    print("\n=== STATUS BY DPS URI ===")
    print(pd.crosstab(j.dps_uri, j.dps_status_code, normalize="index").round(4).to_string())
    ok = j[j.dps_status_code < 400]; bad = j[j.dps_status_code >= 500]
    print(f"\nfail-fast check: median dps ms ok={ok.dps_duration_ms.median():.0f}  5xx={bad.dps_duration_ms.median():.0f}")
    print("\n=== CORRELATION (log durations, rows with both children) ===")
    both = j.dropna(subset=["cfs_duration_ms", "pci_duration_ms"])
    print(np.log(both[["dps_duration_ms", "cfs_duration_ms", "pci_duration_ms"]]).corr().round(2).to_string())

    # ---------------- features
    f = j.copy()
    f["has_cfs"] = f.cfs_duration_ms.notna().astype(int); f["has_pci"] = f.pci_duration_ms.notna().astype(int)
    f["cfs_ms"] = f.cfs_duration_ms.fillna(0); f["pci_ms"] = f.pci_duration_ms.fillna(0)
    f["cfs_share"] = f.cfs_ms / f.dps_duration_ms; f["pci_share"] = f.pci_ms / f.dps_duration_ms
    f["dps_minus_max"] = f.dps_duration_ms - np.maximum(f.cfs_ms, f.pci_ms)
    f["is_5xx_dps"] = (f.dps_status_code >= 500).astype(int)
    f["is_err_cfs"] = (f.cfs_status_code >= 400).astype(int); f["is_err_pci"] = (f.pci_status_code >= 400).astype(int)
    f["status_missing_pci"] = (f.pci_status_code == -1).astype(int)
    h = f.t_et.dt.hour + f.t_et.dt.minute / 60
    f["hour_sin"] = np.sin(2 * np.pi * h / 24); f["hour_cos"] = np.cos(2 * np.pi * h / 24)
    lg = np.log(f.dps_duration_ms)
    med = lg.groupby(f.dps_uri).transform("median"); mad = (lg - med).abs().groupby(f.dps_uri).transform("median") * 1.4826
    f["dps_z_uri"] = (lg - med) / mad
    FEATURES = ["dps_duration_ms", "cfs_ms", "pci_ms", "cfs_share", "pci_share", "dps_minus_max", "has_cfs", "has_pci",
                "is_5xx_dps", "is_err_cfs", "is_err_pci", "status_missing_pci", "hour_sin", "hour_cos", "dps_z_uri"]
    key = f[["trace_id", "t_et", "dps_uri"]].copy()          # key frame, same row order as X
    X = f[FEATURES].copy()

    # ground truth from injected incidents (evaluation only)
    inc = truth.set_index("trace_id")["incident"]
    key["incident"] = key.trace_id.map(inc).fillna("")
    th = truth.set_index("trace_id")["truth_hop"]
    key["truth_hop"] = key.trace_id.map(th).fillna("")
    y = (key.truth_hop != "").astype(int).to_numpy()          # request actually degraded by an incident
    print(f"\nfeature matrix {X.shape}; requests actually affected by an injected incident = {y.sum()} ({y.mean():.1%}); "
          f"requests inside an incident window = {int((key.incident != '').sum())}")

    # ---------------- window context (10-minute windows across all uris)
    f["win"] = f.t_et.dt.floor("10min")
    f["incident"] = key.incident.to_numpy()
    cf_nz = f.cfs_ms.where(f.has_cfs == 1)
    w = pd.DataFrame({
        "n": f.groupby("win").size(),
        "dps_z_med": f.groupby("win").dps_z_uri.median(),
        "cfs_p95": cf_nz.groupby(f.win).quantile(.95),
        "pci_err": f.groupby("win").is_err_pci.mean(),
        "dps_5xx": f.groupby("win").is_5xx_dps.mean(),
        "inc_frac": f.groupby("win").incident.agg(lambda s: (s != "").mean()),
    })
    w["cfs_p95"] = np.log1p(w.cfs_p95)


    def rz(s):
        m = s.median(); d = (s - m).abs().median() * 1.4826
        return (s - m) / (d if d > 0 else s.std() + 1e-6)


    for c in ("dps_z_med", "cfs_p95", "pci_err", "dps_5xx"):
        w[c + "_z"] = rz(w[c])
    zc = w[["dps_z_med_z", "cfs_p95_z", "pci_err_z", "dps_5xx_z"]]
    w["alert_L1"] = zc.max(axis=1) > 4.0
    # downstream-first attribution: a slow CFS also slows DPS (corr 0.75), so check the downstream signals before DPS
    w["layer_hat"] = np.select([w.pci_err_z > 4, w.cfs_p95_z > 2, w.dps_z_med_z > 4], ["pci", "cfs", "dps"], default="none")
    truth_layer = {"cfs_slowdown": "cfs", "pci_error_burst": "pci", "dps_overhead_spike": "dps"}
    w["layer_true"] = f.groupby("win").incident.agg(lambda s: truth_layer.get(s[s != ""].mode().iloc[0], "") if (s != "").any() else "")
    w["is_incident_win"] = w.inc_frac >= 0.5
    tp = int((w.alert_L1 & w.is_incident_win).sum()); fp = int((w.alert_L1 & ~w.is_incident_win).sum())
    fn = int((~w.alert_L1 & w.is_incident_win).sum())
    print(f"\nLAYER 1 (10-min windows, robust z>4): windows={len(w)} alerts={int(w.alert_L1.sum())} "
          f"TP={tp} FP={fp} FN={fn} precision={tp / max(tp + fp, 1):.2f} recall={tp / max(tp + fn, 1):.2f}")
    hit = w[w.alert_L1 & w.is_incident_win]
    print(f"bottleneck attribution accuracy on detected incident windows: {(hit.layer_hat == hit.layer_true).mean():.2f} ({len(hit)} windows)")
    print(w[w.alert_L1 | w.is_incident_win][["n", "inc_frac", "dps_z_med_z", "cfs_p95_z", "pci_err_z", "dps_5xx_z", "alert_L1", "layer_hat", "layer_true"]]
          .round(2).to_string())

    # ---------------- Layer 2: Isolation Forest on request features (+ window context)
    ctx = w[["dps_z_med_z", "cfs_p95_z", "pci_err_z", "dps_5xx_z"]].add_prefix("win_")
    full = pd.date_range(ctx.index.min(), ctx.index.max(), freq="10min")
    ctx_trail = ctx.reindex(full).shift(1).fillna(0.0)          # previous window only: what an online system would know
    Xs = {"request-only": X,
          "request + SAME-window context (leaky)": X.join(f[["win"]].join(ctx, on="win").drop(columns="win")),
          "request + TRAILING-window context": X.join(f[["win"]].join(ctx_trail, on="win").drop(columns="win"))}
    scores = {}
    print()
    for name, Xm in Xs.items():
        iso = IsolationForest(n_estimators=300, contamination="auto", random_state=SEED).fit(Xm)
        scores[name] = -iso.score_samples(Xm)
        print(f"LAYER 2 {name:42s}: ROC-AUC={roc_auc_score(y, scores[name]):.3f} PR-AUC={average_precision_score(y, scores[name]):.3f}")
    print(f"base rate of affected requests = {y.mean():.3f}")
    score = scores["request + TRAILING-window context"]
    key["score"] = score                                       # re-attach by position
    top = key.sort_values("score", ascending=False).head(10)
    print("\ntop-10 scored requests (trace_id, uri tail, truth_hop):")
    print(top.assign(uri=top.dps_uri.str.split("/").str[-2:].str.join("/"))[["trace_id", "uri", "truth_hop", "score"]].round(3).to_string(index=False))

    # ---------------- Part 7: span stitching and hop localization
    spans = build_span_table(dps, cfs, pci_all)
    print(f"\n=== SPAN TABLE === rows={len(spans):,} traces={spans.trace_id.nunique():,} "
          f"id lengths={sorted(set(spans.span_id.str.len()) | set(spans.trace_id.str.len()))}  "
          f"orphan parents={int((spans.parent_span_id.notna() & ~spans.parent_span_id.isin(spans.span_id)).sum())}")
    print(spans[spans.trace_id == spans[spans.service == 'pci'].groupby('trace_id').size().loc[lambda x: x > 1].index[0]]
          .sort_values("start_ms").assign(start_ms=lambda d: d.start_ms - d.start_ms.min()).to_string(index=False))
    st = span_self_times(spans)
    base_self = st.groupby("service").self_ms.median()
    print("median self time ms by service (normal baseline):", base_self.round(0).to_dict())
    hops = localize_hop(st, base_self).merge(key[["trace_id", "truth_hop", "incident"]], on="trace_id")
    aff = hops[hops.truth_hop != ""]
    acc = (aff.hop_service == aff.truth_hop)
    print(f"\nHOP LOCALIZATION, oracle set (all affected traces, n={len(aff)}): accuracy={acc.mean():.3f}")
    print(aff.assign(ok=acc).groupby("truth_hop").ok.agg(["mean", "size"]).round(3).rename(columns={"mean": "accuracy", "size": "n"}).to_string())
    print("confusion (rows=truth, cols=predicted):")
    print(pd.crosstab(aff.truth_hop, aff.hop_service).to_string())
    topn = key.sort_values("score", ascending=False).head(300)[["trace_id"]].merge(hops, on="trace_id")
    ta = topn[topn.truth_hop != ""]
    print(f"\nDETECTOR-DRIVEN: top-300 Isolation Forest traces -> {len(ta)} truly affected (precision {len(ta) / 300:.2f}); "
          f"hop accuracy on those = {(ta.hop_service == ta.truth_hop).mean():.3f}")
    ex = aff[aff.hop_service == aff.truth_hop].head(3)[["trace_id", "truth_hop", "hop_service", "hop_uri", "hop_span_id", "hop_parent_span_id", "hop_self_ms", "hop_share", "hop_rule"]]
    print("example hop reports:"); print(ex.round(2).to_string(index=False))
    norm = hops[(hops.incident == "") ]
    print("hop service mix on non-incident traces:", norm.hop_service.value_counts(normalize=True).round(3).to_dict())
    print(f"partial trees (more than one root): {int(hops.partial_tree.sum())}")

    run_legacy_study(f)

    # ---------------- plots
    fig, ax = plt.subplots(2, 3, figsize=(16, 8))
    for u, g in j.groupby("dps_uri"):
        ax[0, 0].hist(np.log10(g.dps_duration_ms), bins=40, alpha=.5, label=u.split("/")[-2] + "/" + u.split("/")[-1])
    ax[0, 0].set_title("DPS latency by uri (log10 ms)"); ax[0, 0].legend(fontsize=7)
    ax[0, 1].hist(np.log10(cfs.duration_ms), bins=40, alpha=.6, label="CFS")
    ax[0, 1].hist(np.log10(pci.duration_ms), bins=40, alpha=.6, label="PCI"); ax[0, 1].legend(); ax[0, 1].set_title("Downstream latency (log10 ms)")
    ts = f.set_index("t_et").dps_duration_ms.resample("15min").quantile(.95)
    ax[0, 2].plot(ts.index, ts.values); ax[0, 2].set_title("DPS p95 per 15 min"); ax[0, 2].tick_params(axis="x", rotation=30)
    ct = f.set_index("t_et").cfs_ms.replace(0, np.nan).resample("15min").quantile(.95)
    pt = f.set_index("t_et").pci_ms.replace(0, np.nan).resample("15min").quantile(.95)
    ax[1, 0].plot(ct.index, ct.values, label="CFS p95"); ax[1, 0].plot(pt.index, pt.values, label="PCI p95")
    ax[1, 0].legend(); ax[1, 0].set_title("Downstream p95 per 15 min"); ax[1, 0].tick_params(axis="x", rotation=30)
    ax[1, 1].scatter(both.cfs_duration_ms, both.dps_duration_ms, s=4, alpha=.4); ax[1, 1].set_xscale("log"); ax[1, 1].set_yscale("log")
    ax[1, 1].set_title("DPS vs CFS duration"); ax[1, 1].set_xlabel("cfs ms"); ax[1, 1].set_ylabel("dps ms")
    ax[1, 2].hist(score[y == 0], bins=50, alpha=.6, density=True, label="normal"); ax[1, 2].hist(score[y == 1], bins=50, alpha=.6, density=True, label="affected")
    ax[1, 2].legend(); ax[1, 2].set_title("Isolation Forest score")
    plt.tight_layout(); plt.savefig("eda_overview.png", dpi=110)
    print("\nsaved eda_overview.png")
    return dps, cfs, pci, j, X, key, w


if __name__ == "__main__":
    main()
```
----------------------------------------------------------
CAPTURED OUTPUT (seed 42)
```text
RAW SHAPES  dps (3552, 6)  cfs (3353, 2)  pci (3725, 3)
{"timestamp": "2026-12-10T23:50:05.619Z", "trace-id": "2567c6b7b8ceb660", "spanId": "8c44a961c2b3f794", "parentId": "19a4f0231cf7f4e4", "requestURI": "/mychase-loan/request", "message": "... STATUS=[200] ... duration=44 ms"}
{"@timestamp": "2026-12-10T23:50:05.625Z", "trace-id": "2567c6b7b8ceb660", "spanId": "799287b7acb13eb0", "parentId": "19a4f0231cf7f4e4", "message": "... STATUS=[200] ... duration=61 ms"} | POST /pci/tokenize HTTP/1.1

=== PROFILE (before dedupe) ===

[DPS] rows=3,552 unique_trace=3,552 uri_values=4
  duration_ms min=73 p50=255 p95=574 p99=935 max=3475
  status: {200: 3464, 400: 11, 500: 20, 502: 35, 503: 22}

[CFS] rows=3,353 unique_trace=3,353 uri_values=2
  duration_ms min=20 p50=139 p95=459 p99=905 max=3421
  status: {200: 3285, 400: 26, 404: 7, 500: 27, 503: 8}

[PCI raw] rows=3,725 unique_trace=3,396 uri_values=2
  duration_ms min=9 p50=74 p95=215 p99=332 max=841
  status: {200: 3580, 400: 3, 404: 3, 500: 11, 503: 38, 'null': 90}

PCI duplicate traces: 329 (9.7% of unique traces)
PCI null status rows: 90 (2.4%)

=== PROFILE (after dedupe + -1 fill) ===

[PCI clean] rows=3,396 unique_trace=3,396 uri_values=2
  duration_ms min=9 p50=77 p95=221 p99=333 max=841
  status: {-1: 75, 200: 3270, 400: 3, 404: 3, 500: 10, 503: 35}

JOIN rows=3,552  dps->cfs coverage=94.4%  dps->pci coverage=95.6%
lag ms: cfs min=2 max=19   pci min=2 max=24

=== LATENCY BY DPS URI ===
                                                 count   mean    std   min    50%    95%     99%     max
dps_uri                                                                                                 
/digital-loan-submissions/activities/v3         1058.0  321.0  155.0  92.0  285.0  592.0   768.0  2273.0
/digital-loan-submissions/eligible-accounts/v4   864.0  270.0  202.0  73.0  224.0  558.0  1104.0  3475.0
/digital-loan-submissions/loans/v4              1105.0  295.0  180.0  86.0  255.0  586.0   936.0  2923.0
/digital-loan-submissions/preferences/v1         525.0  280.0  157.0  88.0  241.0  518.0   928.0  1520.0

=== STATUS BY DPS URI ===
dps_status_code                                    200     400     500     502     503
dps_uri                                                                               
/digital-loan-submissions/activities/v3         0.9849  0.0028  0.0028  0.0047  0.0047
/digital-loan-submissions/eligible-accounts/v4  0.9433  0.0046  0.0162  0.0208  0.0150
/digital-loan-submissions/loans/v4              0.9828  0.0036  0.0027  0.0072  0.0036
/digital-loan-submissions/preferences/v1        0.9924  0.0000  0.0000  0.0076  0.0000

fail-fast check: median dps ms ok=257  5xx=140

=== CORRELATION (log durations, rows with both children) ===
                 dps_duration_ms  cfs_duration_ms  pci_duration_ms
dps_duration_ms             1.00             0.75             0.21
cfs_duration_ms             0.75             1.00            -0.00
pci_duration_ms             0.21            -0.00             1.00

feature matrix (3552, 15); requests actually affected by an injected incident = 159 (4.5%); requests inside an incident window = 211

LAYER 1 (10-min windows, robust z>4): windows=127 alerts=9 TP=8 FP=1 FN=0 precision=0.89 recall=1.00
bottleneck attribution accuracy on detected incident windows: 1.00 (8 windows)
                            n  inc_frac  dps_z_med_z  cfs_p95_z  pci_err_z  dps_5xx_z  alert_L1 layer_hat layer_true
win                                                                                                                 
2026-12-10 23:50:00-05:00  16       0.0         0.01       0.26       0.00       4.86      True      none           
2026-12-11 02:00:00-05:00  27       1.0         7.89       4.62       0.00       1.92      True       cfs        cfs
2026-12-11 02:10:00-05:00  13       1.0        10.60       4.38       0.00       0.00      True       cfs        cfs
2026-12-11 02:20:00-05:00  13       1.0        13.57       6.15       0.00       0.00      True       cfs        cfs
2026-12-11 02:30:00-05:00  22       1.0        11.78       3.54       1.09       1.18      True       cfs        cfs
2026-12-11 08:00:00-05:00  32       1.0        -3.12      -1.56       7.47       6.48      True       pci        pci
2026-12-11 08:10:00-05:00  36       1.0        -1.69      -0.12       7.30       5.04      True       pci        pci
2026-12-11 12:00:00-05:00  36       1.0         5.90      -0.35       0.00       0.00      True       dps        dps
2026-12-11 12:10:00-05:00  32       1.0         5.50       1.31       0.00       0.81      True       dps        dps

LAYER 2 request-only                              : ROC-AUC=0.764 PR-AUC=0.194
LAYER 2 request + SAME-window context (leaky)     : ROC-AUC=0.894 PR-AUC=0.383
LAYER 2 request + TRAILING-window context         : ROC-AUC=0.819 PR-AUC=0.292
base rate of affected requests = 0.045

top-10 scored requests (trace_id, uri tail, truth_hop):
        trace_id                  uri truth_hop  score
7fdd77866d9f4eaf eligible-accounts/v4       pci  0.714
84e1d785d070918e eligible-accounts/v4       pci  0.709
3029c4be93039018       preferences/v1       pci  0.691
c857cb27685ea65e             loans/v4       pci  0.688
4b94c774fc5456bb        activities/v3       pci  0.686
1e804a4c7c43c2ab        activities/v3            0.679
9eb6860303f74b06 eligible-accounts/v4       cfs  0.664
9edb111f1c749afa        activities/v3       pci  0.658
e2a5b31ed927eb2a             loans/v4       pci  0.633
bbce14acdff414a4             loans/v4       pci  0.631

=== SPAN TABLE === rows=10,630 traces=3,552 id lengths=[16]  orphan parents=0
        trace_id          span_id   parent_span_id service                                            uri  start_ms  duration_ms  status_code
003fe9a31b957cd6 1e4b07e9a4329a3f              NaN     dps /digital-loan-submissions/eligible-accounts/v4         0          430        200.0
003fe9a31b957cd6 3a38355e60fde99a 1e4b07e9a4329a3f     cfs                           /mychase-loan/offers         6          375        200.0
003fe9a31b957cd6 e88160667f8c8542 1e4b07e9a4329a3f     pci                                  /pci/tokenize        24           26        200.0
003fe9a31b957cd6 5d96ce9e50ba74c3 e88160667f8c8542     pci                                  /pci/tokenize        46           22        200.0
median self time ms by service (normal baseline): {'cfs': 139.0, 'dps': 89.0, 'pci': 70.0}

HOP LOCALIZATION, oracle set (all affected traces, n=159): accuracy=0.836
           accuracy   n
truth_hop              
cfs           0.829  70
dps           0.794  68
pci           1.000  21
confusion (rows=truth, cols=predicted):
hop_service  cfs  dps  pci
truth_hop                 
cfs           58    4    8
dps            9   54    5
pci            0    0   21

DETECTOR-DRIVEN: top-300 Isolation Forest traces -> 68 truly affected (precision 0.23); hop accuracy on those = 0.882
example hop reports:
        trace_id truth_hop hop_service               hop_uri      hop_span_id hop_parent_span_id  hop_self_ms  hop_share  hop_rule
9855ade2b6691fb1       cfs         cfs /mychase-loan/request 02c9206d5798449b   524a23d834397406       1209.0       0.92 self_time
e3f3f504805b68de       cfs         cfs /mychase-loan/request e33bcbc4041edff0   d0b1462491ac3f02        951.0       0.89 self_time
9f10f6ff9962a05f       cfs         cfs /mychase-loan/request c420fb9fd224563b   7954d291227270a8        165.0       0.69 self_time
hop service mix on non-incident traces: {'pci': 0.369, 'dps': 0.315, 'cfs': 0.315}
partial trees (more than one root): 0

=== LESSONS LEARNT: hand-weighted score 2*gated_error + 3*latency_extreme + 4*app_related_error (alert if score > 4) ===
default config {'freq': '10min', 'gate_n': 20, 'lat_cut': 1000, 'lat_min': 2, 'err_min': 3, 'app_min': 2}: windows=127 incident_windows=8 TP=2 FP=9 FN=6
                            n  e5  app5  lat  gated_error  latency_extreme  app_related_error  score
win                                                                                                 
2026-12-11 02:00:00-05:00  27   2     2    5            0                1                  1      7
2026-12-11 02:10:00-05:00  13   0     0    3            0                1                  0      3
2026-12-11 02:20:00-05:00  13   0     0    4            0                1                  0      3
2026-12-11 02:30:00-05:00  22   3     1    3            1                1                  0      5
2026-12-11 08:00:00-05:00  32  10     0    0            1                0                  0      2
2026-12-11 08:10:00-05:00  36  12     1    0            1                0                  0      2
2026-12-11 12:00:00-05:00  36   0     0    0            0                0                  0      0
2026-12-11 12:10:00-05:00  32   1     1    1            0                0                  0      0
score values seen across all windows: {0: 105, 2: 4, 3: 3, 4: 4, 5: 1, 6: 9, 7: 1}

one-factor sweeps (everything else at default); columns TP FP FN
  threshold T              T=2: 4/14/4 | T=3: 2/13/6 | T=4: 2/9/6 | T=5: 1/9/7 | T=6: 1/0/7 | T=8: 0/0/8
  gate_n (min requests)    gate_n=5: 2/10/6 | gate_n=10: 2/10/6 | gate_n=20: 2/9/6 | gate_n=30: 1/7/7 | gate_n=40: 1/3/7
  lat_cut (ms)             lat_cut=600: 2/11/6 | lat_cut=800: 2/9/6 | lat_cut=1000: 2/9/6 | lat_cut=1500: 1/9/7 | lat_cut=2000: 0/9/8
  window size              freq=5min: 1/0/15 | freq=10min: 2/9/6 | freq=15min: 2/11/4 | freq=30min: 1/17/2

grid of 135 reasonable configurations: recall ranges 0.06-0.50, false alerts per run 0-20; configs with recall >= 0.8 and FP <= 2: 0 of 135
default config, windows fired per injected incident: cfs_slowdown: 2/4 windows fired; pci_error_burst: 0/2 windows fired; dps_overhead_spike: 0/2 windows fired

saved eda_overview.png
```
----------------------------------------------------------
FINDINGS FROM THIS RUN (synthetic)
- Join: DPS 3,552 rows; CFS coverage 94.4%, PCI coverage 95.6%. Child lag CFS 2-19 ms, PCI 2-24 ms.
- PCI quality problems reproduce: 329 duplicate traces (9.7% of unique traces) and 90 null-status rows (2.4%). After dedupe and fill, 75 rows carry status -1 (15 null rows were filled from the other span of the same trace).
- Latency is heavy-tailed and tied to CFS: log-correlation DPS-CFS 0.75, DPS-PCI 0.21, CFS-PCI 0.00. A slow CFS therefore shows up in DPS, which is why attribution checks downstream signals first.
- Errors fail fast: median DPS 257 ms for OK versus 140 ms for 5xx. A latency-only rule misses them. eligible-accounts/v4 carries most 5xx (about 5.2%).
- Layer 1 (10-minute windows, robust z > 4): 9 alerts over 127 windows, 8 true incident windows caught, 1 false alert, 0 missed. Precision 0.89, recall 1.00. Attribution 8 of 8 on the detected incident windows. The one false alert is a 16-request window whose DPS 5xx rate spiked (z 4.86), a realistic small-sample false positive.
- Layer 2 Isolation Forest on the 159 requests actually affected (base rate 0.045): request-only ROC-AUC 0.764 (PR-AUC 0.194); same-window context 0.894 (0.383, leaks the incident); trailing-window context 0.819 (0.292, the honest early-warning number).
- Span stitching: 10,630 spans over 3,552 traces, all ids 16 hex, 0 orphan parents. Median normal self time: CFS 139 ms, DPS 89 ms, PCI 70 ms.
- Hop localization on all 159 affected traces: accuracy 0.836 (CFS 0.829, DPS 0.794, PCI 1.000). Errors: 8 CFS cases blamed on PCI and 4 on DPS; 9 DPS cases blamed on CFS and 5 on PCI. Driven by the detector instead (top-300 Isolation Forest traces, precision 0.23): hop accuracy 0.882 on the 68 that were truly affected.
- Without a fault the hop output is arbitrary (hop mix on non-incident traces: PCI 0.37, DPS 0.32, CFS 0.32). Hop localization is only meaningful on traces the detector has flagged.
- Lessons learnt, hand-weighted score (assumed term definitions, threshold 4, 10-minute windows): 2 of 8 incident windows caught, 9 false alerts, 6 missed. Windows fired per incident: CFS slowdown 2 of 4, PCI error burst 0 of 2, DPS overhead spike 0 of 2. Cause by incident: the PCI burst scores only 2 because its DPS 5xx have a downstream 503, so the app-related term stays 0; the DPS overhead spike (about 3x overhead) rarely exceeds the extreme-latency cut; the 9 false alerts are baseline DPS 5xx on eligible-accounts that have no downstream error and are scored as app-related.
- Sensitivity: threshold sweep 2 to 8 moves TP/FP/FN from 4/14/4 to 0/0/8. Window size alone swings the result from 1/0/15 (5 minutes) to 1/17/2 (30 minutes). Across 135 reasonable configurations recall ranges 0.06-0.50 and false alerts per run 0-20, and none reaches recall >= 0.8 with at most 2 false alerts. There is no stable setting, which is the brittleness.
----------------------------------------------------------
CAVEATS (read before quoting any number)
- Layer 1 scores reflect large, clean synthetic incidents (4x CFS latency, 35% PCI errors on affected traces, 3x DPS overhead). Real data will be harder. Do not report them as performance.
- The trailing-window figure is the one that respects what an online system knows. The same-window figure leaks incident information and must not be quoted.
- Hop accuracy depends on the synthetic span timings (children start 2-25 ms in and overlap) and on log timestamps being span start times. Both are TO CONFIRM against real logs.
- Hop attribution is a calibrated-looking rule on synthetic data only; the self-time ratio and error-origin rule need calibration on labeled real incidents.
- DPS profile differs from the walkthrough: synthetic DPS p50 is 255 ms, p95 574 ms; CFS p95 is 459 ms (walkthrough 380) because the injected slowdown adds tail.
- The 4th DPS uri (/preferences/v1) is a placeholder; only three DPS paths are visible in the walkthrough.
- The Part 8 result tests the shape of the rule (additive hand weights over gated and binary terms), not its true definitions, which are TO CONFIRM. Quote it only as a lessons-learnt illustration on synthetic data.
- Alerts here are evaluation output only. No Splunk, SplunkConnector or alerts/manager.py code is exercised.
----------------------------------------------------------
NEXT STEPS
1. Replace the generator with the real Splunk pull and re-profile before trusting any threshold.
2. Time-based train/test split and a replay harness over frozen windows.
3. Predict_window target (breach in the next window) and lead-time measurement.
4. Per-uri baselines with hour-of-day, and false-alert burden per day after the cooldown.
5. Calibrate hop localization on labeled real incidents; add late-arriving and missing-span cases.