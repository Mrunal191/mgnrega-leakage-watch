"""Collusion-ring detection with NetworkX.

Graph: nodes = workers (W), bank accounts (A), mates (M).
       edges = worker-account (wages credited), worker-mate (days on that mate's muster rolls).
Single bad records are caught by the anomaly model; *rings* show up as dense clusters where
several flagged workers share accounts and sit under the same mate.

Steps
1. Keep the "suspicious subgraph": flagged workers, accounts used by 2+ job cards, and mates.
2. Louvain community detection (weighted) on that subgraph.
3. Score each community: avg worker risk, shared accounts, and how concentrated it is under one mate.
"""
from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd


def build_graph(t: dict[str, pd.DataFrame]) -> nx.Graph:
    G = nx.Graph()
    pay = t["payments"].merge(t["workers"][["worker_id", "job_card_no"]], on="worker_id")
    for (w, a), amt in pay.groupby(["worker_id", "account_no"]).amount.sum().items():
        G.add_edge(f"W:{w}", f"A:{a}", weight=float(amt) / 1000, kind="paid_to")
    att = t["attendance"].merge(t["muster_rolls"][["msr_no", "mate_id"]], on="msr_no")
    for (w, m), d in att.groupby(["worker_id", "mate_id"]).days.sum().items():
        G.add_edge(f"W:{w}", f"M:{m}", weight=float(d) / 10, kind="mustered_by")
    return G


def detect_rings(t: dict[str, pd.DataFrame], ws: pd.DataFrame, seed: int = 7) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    G = build_graph(t)
    flagged = set("W:" + ws.loc[ws.flagged, "worker_id"])
    risk = dict(zip("W:" + ws.worker_id, ws.risk))
    pay = t["payments"].merge(t["workers"][["worker_id", "job_card_no"]], on="worker_id")
    shared_accts = set("A:" + pay.groupby("account_no").job_card_no.nunique().loc[lambda s: s >= 2].index)

    keep = set(flagged) | {a for a in shared_accts if any(n in flagged for n in G.neighbors(a))}
    for w in flagged:
        keep |= {n for n in G.neighbors(w) if n.startswith("M:")}
    H = G.subgraph(keep).copy()
    H.remove_nodes_from([n for n in list(H) if H.degree(n) == 0])

    comms = nx.community.louvain_communities(H, weight="weight", resolution=1.0, seed=seed) if len(H) else []
    rings, nodes, edges = [], [], []
    officials = t["officials"].set_index("official_id")
    gp_names = t["panchayats"].set_index("gp_id").panchayat
    # number rings by descending score so RING-001 is always the strongest (stable IDs across re-runs)
    def _pre(c):
        wk = [n for n in c if n.startswith("W:")]
        return -float(np.mean([risk.get(w, 0) for w in wk])) * len(wk) if wk else 0
    comms = sorted(comms, key=_pre)
    rid = 0
    for c in comms:
        wk = [n for n in c if n.startswith("W:")]
        mates = [n for n in c if n.startswith("M:")]
        accts = [n for n in c if n.startswith("A:") and n in shared_accts]
        # a collusion *ring* moves money: require at least one account shared across job cards
        if len(wk) < 4 or not mates or not accts:
            continue
        sub = H.subgraph(c)
        mate_days = {m: sum(sub[m][w]["weight"] for w in sub.neighbors(m) if w.startswith("W:")) for m in mates}
        top_mate = max(mate_days, key=mate_days.get)
        conc = mate_days[top_mate] / max(1e-9, sum(mate_days.values()))
        avg_risk = float(np.mean([risk.get(w, 0) for w in wk]))
        score = 100 * (0.45 * avg_risk / 100 + 0.30 * min(1, len(accts) / 3) + 0.25 * conc)
        rid += 1
        ring_id = f"RING-{rid:03d}"
        mid = top_mate[2:]
        gp = officials.at[mid, "gp_id"] if mid in officials.index else None
        wages = float(ws.loc[ws.worker_id.isin([w[2:] for w in wk]), "amount_under_review"].sum())
        rings.append({"ring_id": ring_id, "score": round(score, 1), "n_workers": len(wk), "n_shared_accounts": len(accts),
                      "n_mates": len(mates), "lead_mate": mid, "lead_mate_name": officials.at[mid, "name"] if mid in officials.index else "",
                      "mate_concentration": round(conc, 3), "avg_worker_risk": round(avg_risk, 1), "gp_id": gp,
                      "panchayat": gp_names.get(gp, ""), "amount_under_review": round(wages, 0),
                      "density": round(nx.density(sub), 4)})
        pos = nx.spring_layout(sub, seed=seed, weight="weight", k=0.6)
        xs = np.array([p[0] for p in pos.values()]); ys = np.array([p[1] for p in pos.values()])
        nx_ = lambda v, arr: float((v - arr.min()) / max(1e-9, arr.max() - arr.min()))
        for n, (x, y) in pos.items():
            kind = {"W": "worker", "A": "account", "M": "mate"}[n[0]]
            nodes.append({"ring_id": ring_id, "node": n, "kind": kind, "label": n[2:], "x": round(nx_(x, xs), 4),
                          "y": round(nx_(y, ys), 4), "risk": risk.get(n, None), "flagged": n in flagged,
                          "shared": n in shared_accts})
        for u, v, d in sub.edges(data=True):
            edges.append({"ring_id": ring_id, "source": u, "target": v, "kind": d["kind"], "weight": round(d["weight"], 3)})
    ring_cols = ["ring_id", "score", "n_workers", "n_shared_accounts", "n_mates", "lead_mate", "lead_mate_name",
                 "mate_concentration", "avg_worker_risk", "gp_id", "panchayat", "amount_under_review", "density"]
    rdf = pd.DataFrame(rings, columns=ring_cols)          # keep a schema even when no ring is found
    if len(rdf):
        rdf = rdf.sort_values("score", ascending=False).reset_index(drop=True)
    return (rdf, pd.DataFrame(nodes, columns=["ring_id", "node", "kind", "label", "x", "y", "risk", "flagged", "shared"]),
            pd.DataFrame(edges, columns=["ring_id", "source", "target", "kind", "weight"]))
