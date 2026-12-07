"""Synthetic MGNREGA dataset generator with planted (ground-truth) leakage patterns.

WHY SYNTHETIC?  Real MIS data on nrega.nic.in has no "this is fraud" label, so it can be used
for risk *ranking* but not for measuring detection accuracy. This generator mirrors the MIS
record chain (job card -> worker -> muster roll -> attendance -> payment; works -> measurement)
and plants the five leakage patterns documented in CAG performance audits, so we can measure
how well the unsupervised pipeline recovers them. All places and people are fictional.

Planted patterns (ground truth column `gt_fraud`):
  ghost              - fictitious workers on batch-registered job cards, paid into middleman accounts
  muster_inflation   - real workers marked present at two worksites in the same week
  diverted_payment   - real workers whose wages are credited to an account controlled by a middleman
  duplicate_payment  - the same muster-roll wage paid twice
  measurement        - (works) measured quantity recorded far above what the labour could produce
  ring               - (officials) mates who run a collusion ring (ghosts + middleman accounts)
Hard negatives are planted too: shared household accounts, legitimate registration camps,
genuinely hard-working households near the 100-day cap, and blocks with chronic payment delays.
"""
from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd

from ..config import WAGE_RATE, HOUSEHOLD_DAY_CAP

FY_START = dt.date(2025, 4, 7)      # first Monday of FY 2025-26
N_WEEKS = 50

DISTRICTS = ["Amrapur", "Bhimgad", "Chandanwadi", "Dharanpur", "Indrayani"]
BLOCKS = ["Ambeghar", "Borgaon", "Chikhali", "Devrukh", "Ekalvadi", "Fursungi", "Ghatmatha",
          "Harsul", "Inamgaon", "Jambhul", "Kalamb", "Lonavale", "Malegaon Kh.", "Nandgaon",
          "Osargaon", "Pimpalner", "Rajur", "Sangvi", "Talegaon Bk.", "Umbraj"]
GP_STEMS = ["Akole", "Bavdhan", "Chas", "Dongarwadi", "Erandol", "Ghodegaon", "Hivre", "Junnar",
            "Kasari", "Khed", "Loni", "Mandve", "Narayangaon", "Otur", "Pargaon", "Ranjangaon",
            "Shirur", "Takali", "Vadgaon", "Wadi", "Yeola", "Zari", "Kusur", "Belhe", "Alkuti"]
FIRST_M = ["Ramesh", "Suresh", "Ganesh", "Vitthal", "Balu", "Dattatray", "Sopan", "Kisan", "Namdev",
           "Tukaram", "Maruti", "Sandip", "Anil", "Popat", "Shankar", "Bhausaheb", "Raju", "Somnath"]
FIRST_F = ["Sunita", "Kamal", "Lata", "Mangal", "Sarika", "Rekha", "Sindhu", "Parvati", "Jyoti",
           "Asha", "Shobha", "Rukmini", "Savita", "Vandana", "Nirmala", "Chhaya", "Usha", "Hirabai"]
SURNAMES = ["Pawar", "Jadhav", "Shinde", "Gaikwad", "More", "Kale", "Bhosale", "Thorat", "Kadam",
            "Salunkhe", "Wagh", "Mane", "Sonawane", "Gholap", "Dhumal", "Borate", "Lokhande", "Kshirsagar"]
BANKS = ["SBI", "Bank of Maharashtra", "District Co-op Bank", "India Post Payments Bank", "Grameen Bank"]
CATEGORIES = ["SC", "ST", "OBC", "General"]

# category: (unit, units per person-day norm, material Rs per unit, sanctioned-unit range)
WORK_TYPES = {
    "Farm Pond":                ("cum", 3.0, 40, (300, 900)),
    "Continuous Contour Trench": ("rmt", 4.0, 0, (800, 2500)),
    "Rural Connectivity Road":  ("rmt", 1.2, 350, (200, 700)),
    "Plantation":               ("pits", 8.0, 25, (1500, 5000)),
    "Desilting of Tank":        ("cum", 2.5, 0, (400, 1200)),
    "Land Development":         ("sqm", 12.0, 5, (3000, 9000)),
    "Cattle Shed":              ("units", 0.02, 45000, (1, 2)),
}


def _gp_name(i: int) -> str:
    suffix = ["", " Kh.", " Bk.", " Tarf", " Budruk", " Khurd"]
    rnd = i // len(GP_STEMS)
    return GP_STEMS[i % len(GP_STEMS)] + (suffix[rnd] if rnd < len(suffix) else f" {rnd}")


def _date(week: int, day: int = 0) -> dt.date:
    return FY_START + dt.timedelta(weeks=week, days=day)


def generate(seed: int = 42, n_districts: int = 5, blocks_per_district: int = 4,
             gps_per_block: int = 5, n_rings: int = 8) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    pick = lambda seq: seq[int(rng.integers(len(seq)))]

    districts, blocks, gps, officials = [], [], [], []
    households, workers, works, rolls, attendance, payments = [], [], [], [], [], []

    acct_seq = iter(range(1, 10**9))
    new_acct = lambda: f"{int(rng.integers(10, 99))}{next(acct_seq):09d}"   # unique by construction

    # ------------------------------------------------------------------ geography & people
    blk_names = iter(BLOCKS)
    gp_counter = 0
    for d in range(n_districts):
        d_id = f"D{d + 1:02d}"
        districts.append({"district_id": d_id, "district": DISTRICTS[d]})
        for b in range(blocks_per_district):
            b_id = f"{d_id}B{b + 1:02d}"
            delay_mu = float(rng.choice([6, 8, 10, 22], p=[0.35, 0.3, 0.2, 0.15]))  # chronic-delay blocks
            blocks.append({"block_id": b_id, "district_id": d_id, "block": next(blk_names), "delay_mu": delay_mu})
            camp_gp = int(rng.integers(gps_per_block))           # one legit registration camp per block
            ta_id = f"TA-{b_id}"
            officials.append({"official_id": ta_id, "name": f"{pick(FIRST_M)} {pick(SURNAMES)}",
                              "role": "Technical Assistant", "gp_id": None, "block_id": b_id, "gt_ring": None})
            for g in range(gps_per_block):
                gp_id = f"{b_id}G{g + 1:02d}"
                gps.append({"gp_id": gp_id, "block_id": b_id,
                            "panchayat": _gp_name(gp_counter),
                            "ta_id": ta_id})
                gp_counter += 1
                for m in range(3):
                    officials.append({"official_id": f"M-{gp_id}-{m + 1}", "name": f"{pick(FIRST_M)} {pick(SURNAMES)}",
                                      "role": "Mate", "gp_id": gp_id, "block_id": b_id, "gt_ring": None})
                n_hh = int(rng.integers(35, 60))
                camp_date = _date(-int(rng.integers(20, 200)))
                for h in range(n_hh):
                    jc = f"DM-{d + 1:02d}-{b + 1:03d}-{g + 1:03d}/{h + 1:03d}"
                    in_camp = g == camp_gp and h < 15
                    reg = camp_date if in_camp else dt.date(int(rng.integers(2008, 2025)), int(rng.integers(1, 13)), int(rng.integers(1, 28)))
                    surname = pick(SURNAMES)
                    n_mem = int(rng.choice([1, 2, 3, 4], p=[0.25, 0.4, 0.25, 0.1]))
                    joint = rng.random() < 0.3
                    hh_acct = new_acct()
                    households.append({"job_card_no": jc, "gp_id": gp_id, "head_name": "", "category": pick(CATEGORIES),
                                       "registration_date": reg.isoformat(), "gt_fraud": "none"})
                    for k in range(n_mem):
                        female = rng.random() < 0.55
                        name = f"{pick(FIRST_F) if female else pick(FIRST_M)} {surname}"
                        if k == 0:
                            households[-1]["head_name"] = name
                        workers.append({"worker_id": f"W{len(workers) + 1:06d}", "job_card_no": jc, "gp_id": gp_id,
                                        "name": name, "gender": "F" if female else "M", "age": int(rng.integers(18, 66)),
                                        "account_no": hh_acct if joint else new_acct(), "bank": pick(BANKS),
                                        "aadhaar_seeded": bool(rng.random() < 0.93), "gt_fraud": "none", "gt_ring": None})

    W = {w["worker_id"]: w for w in workers}
    gp_workers: dict[str, list[str]] = {}
    for w in workers:
        gp_workers.setdefault(w["gp_id"], []).append(w["worker_id"])
    gp_block = {g["gp_id"]: g["block_id"] for g in gps}
    blk_delay = {b["block_id"]: b["delay_mu"] for b in blocks}

    # ------------------------------------------------------------------ collusion rings
    ring_gps = list(rng.choice([g["gp_id"] for g in gps], size=n_rings, replace=False))
    rings = {}
    for r, gp_id in enumerate(ring_gps):
        ring_id = f"R{r + 1:02d}"
        mate = f"M-{gp_id}-{int(rng.integers(1, 4))}"
        for o in officials:
            if o["official_id"] == mate:
                o["gt_ring"] = ring_id
        mid_accts = [new_acct() for _ in range(int(rng.integers(2, 5)))]
        batch_date = _date(-int(rng.integers(10, 120)))
        ghosts = []
        n_ghost_hh = int(rng.integers(5, 10))
        base = len([h for h in households if h["gp_id"] == gp_id])
        for h in range(n_ghost_hh):
            parts = gp_id  # D01B02G03
            d_, b_, g_ = int(parts[1:3]), int(parts[4:6]), int(parts[7:9])
            jc = f"DM-{d_:02d}-{b_:03d}-{g_:03d}/{base + h + 1:03d}"
            households.append({"job_card_no": jc, "gp_id": gp_id, "head_name": "", "category": pick(CATEGORIES),
                               "registration_date": batch_date.isoformat(), "gt_fraud": "ghost"})
            surname = pick(SURNAMES)
            for k in range(int(rng.integers(1, 3))):
                female = rng.random() < 0.5
                wid = f"W{len(workers) + 1:06d}"
                name = f"{pick(FIRST_F) if female else pick(FIRST_M)} {surname}"
                if k == 0:
                    households[-1]["head_name"] = name
                acct = pick(mid_accts) if rng.random() < 0.75 else new_acct()
                rec = {"worker_id": wid, "job_card_no": jc, "gp_id": gp_id, "name": name,
                       "gender": "F" if female else "M", "age": int(rng.integers(18, 66)), "account_no": acct,
                       "bank": pick(BANKS), "aadhaar_seeded": bool(rng.random() < 0.3), "gt_fraud": "ghost", "gt_ring": ring_id}
                workers.append(rec)
                W[wid] = rec
                ghosts.append(wid)
        real = [w for w in gp_workers[gp_id] if W[w]["gt_fraud"] == "none"]
        diverted = list(rng.choice(real, size=min(len(real), int(rng.integers(3, 8))), replace=False))
        for wid in diverted:
            W[wid]["gt_fraud"] = "diverted_payment"
            W[wid]["gt_ring"] = ring_id
        rings[ring_id] = {"gp_id": gp_id, "mate": mate, "accounts": mid_accts, "ghosts": ghosts, "diverted": set(diverted)}
    ring_by_mate = {v["mate"]: k for k, v in rings.items()}

    # ------------------------------------------------------------------ works & muster rolls
    busy: dict[str, dict[int, int]] = {}   # worker -> {week: days already booked}
    hh_days: dict[str, int] = {}
    roll_seq = 0
    for gp in gps:
        gp_id = gp["gp_id"]
        n_works = int(rng.integers(6, 11))
        mates = [f"M-{gp_id}-{m + 1}" for m in range(3)]
        for k in range(n_works):
            cat = pick(list(WORK_TYPES))
            unit, norm, mat_rate, (lo, hi) = WORK_TYPES[cat]
            sanc_units = float(rng.integers(lo, hi + 1))
            est_pd = math.ceil(sanc_units / norm)
            mate = pick(mates)
            corrupt = [m for m in mates if m in ring_by_mate]
            if corrupt and k < 2:          # a ring's mate always runs at least two works in its GP
                mate = corrupt[0]
            ring_id = ring_by_mate.get(mate)
            meas_fraud = ring_id is None and rng.random() < 0.05
            start = int(rng.integers(0, N_WEEKS - 12))
            work_id = f"WK-{gp_id}-{k + 1:02d}"
            real_pd, ghost_pd, week = 0, 0, start
            target = est_pd * rng.normal(0.97, 0.06)
            while real_pd < target and week < N_WEEKS:
                roll_seq += 1
                msr = f"MSR{roll_seq:07d}"
                rolls.append({"msr_no": msr, "work_id": work_id, "mate_id": mate, "week": week,
                              "period_from": _date(week).isoformat(), "period_to": _date(week, 5).isoformat()})
                # free workers, plus a few who worked <=3 days elsewhere this week (legitimate split week)
                pool = [w for w in gp_workers[gp_id] if hh_days.get(W[w]["job_card_no"], 0) <= HOUSEHOLD_DAY_CAP - 6
                        and (busy.get(w, {}).get(week, 0) == 0 or (busy[w][week] <= 3 and rng.random() < 0.08))]
                need = max(1, math.ceil((target - real_pd) / 4.8))
                crew = rng.choice(pool, size=min(len(pool), int(rng.integers(8, 20)), need), replace=False) if pool else []
                for wid in crew:
                    used = busy.get(wid, {}).get(week, 0)
                    days = int(max(1, rng.binomial(6, 0.8))) if used == 0 else int(rng.integers(1, 6 - used + 1))
                    attendance.append({"msr_no": msr, "worker_id": wid, "days": days})
                    busy.setdefault(wid, {})[week] = used + days
                    hh_days[W[wid]["job_card_no"]] = hh_days.get(W[wid]["job_card_no"], 0) + days
                    real_pd += days
                if ring_id:   # ghosts are "present" on every roll of the corrupt mate, nearly full week
                    gs = rings[ring_id]["ghosts"]
                    for wid in rng.choice(gs, size=max(1, int(len(gs) * rng.uniform(0.5, 1.0))), replace=False):
                        days = int(rng.choice([5, 6], p=[0.2, 0.8]))
                        attendance.append({"msr_no": msr, "worker_id": wid, "days": days})
                        busy.setdefault(wid, {})[week] = busy.get(wid, {}).get(week, 0) + days
                        ghost_pd += days
                week += 1
            produced = real_pd * norm * rng.normal(1.0, 0.07)
            measured = produced * rng.uniform(1.7, 2.5) if meas_fraud else produced
            if ring_id:   # ring inflates measurement to cover ghost days (but not fully)
                measured = produced * rng.uniform(1.1, 1.4)
            measured = round(measured if unit != "units" else max(1, round(measured)), 1)
            total_pd = real_pd + ghost_pd
            works.append({"work_id": work_id, "gp_id": gp_id, "category": cat, "unit": unit,
                          "name": f"{cat} at {gp['panchayat']} ({k + 1})", "mate_id": mate, "ta_id": gp["ta_id"],
                          "sanctioned_units": sanc_units, "measured_units": measured,
                          "sanctioned_amount": round(est_pd * WAGE_RATE + sanc_units * mat_rate, 0),
                          "material_amount": round(measured * mat_rate, 0),
                          "start_date": _date(start).isoformat(), "end_date": _date(max(start, week - 1), 5).isoformat(),
                          "status": "Completed" if week < N_WEEKS - 2 else "Ongoing",
                          "norm_units_per_pd": norm, "gt_fraud": "measurement" if meas_fraud else ("ring" if ring_id else "none"),
                          "gt_real_pd": real_pd, "gt_total_pd": total_pd})

    roll_df = pd.DataFrame(rolls)
    att_df = pd.DataFrame(attendance)

    # ------------------------------------------------------------------ muster inflation (non-ring)
    roll_info = roll_df.set_index("msr_no")
    work_gp = {w["work_id"]: w["gp_id"] for w in works}
    rolls_by_gp_week = roll_df.assign(gp=roll_df.work_id.map(work_gp)).groupby(["gp", "week"]).msr_no.apply(list).to_dict()
    candidates = [w for w in att_df.worker_id.unique() if W[w]["gt_fraud"] == "none"]
    extra = []
    for wid in rng.choice(candidates, size=int(len(candidates) * 0.025), replace=False):
        their = att_df[att_df.worker_id == wid].msr_no.tolist()
        hits = 0
        for msr in rng.permutation(their):
            wk, wk_work = roll_info.at[msr, "week"], roll_info.at[msr, "work_id"]
            others = [m for m in rolls_by_gp_week.get((W[wid]["gp_id"], wk), []) if roll_info.at[m, "work_id"] != wk_work]
            if others:
                extra.append({"msr_no": pick(others), "worker_id": wid, "days": int(rng.choice([5, 6]))})
                hits += 1
            if hits >= int(rng.integers(2, 5)):
                break
        if hits:
            W[wid]["gt_fraud"] = "muster_inflation"
    att_df = pd.concat([att_df, pd.DataFrame(extra)], ignore_index=True)
    inflated_pairs = {(e["msr_no"], e["worker_id"]) for e in extra}

    # ------------------------------------------------------------------ payments
    rng_dup = set(rng.choice([w for w in att_df.worker_id.unique() if W[w]["gt_fraud"] == "none"],
                             size=int(att_df.worker_id.nunique() * 0.006), replace=False))
    ring_of_gp = {v["gp_id"]: (k, v) for k, v in rings.items()}
    txn = 0
    dup_done = set()
    for row in att_df.itertuples(index=False):
        r = roll_info.loc[row.msr_no]
        wk = W[row.worker_id]
        mu = blk_delay[gp_block[wk["gp_id"]]]
        fto = _date(int(r.week), 6) + dt.timedelta(days=int(rng.integers(2, 8)))
        credit = fto + dt.timedelta(days=int(max(1, rng.normal(mu, mu * 0.35))))
        acct = wk["account_no"]
        gt = "none"
        if wk["gt_fraud"] == "diverted_payment" and rng.random() < 0.8:
            acct = pick(ring_of_gp[wk["gp_id"]][1]["accounts"])
            gt = "diverted_payment"
        elif wk["gt_fraud"] == "ghost":
            gt = "ghost"
        elif (row.msr_no, row.worker_id) in inflated_pairs:
            gt = "muster_inflation"
        txn += 1
        base = {"worker_id": row.worker_id, "msr_no": row.msr_no, "amount": row.days * WAGE_RATE,
                "account_no": acct, "fto_date": fto.isoformat(), "credit_date": credit.isoformat()}
        payments.append({"txn_id": f"TX{txn:08d}", **base, "gt_fraud": gt})
        if row.worker_id in rng_dup and row.worker_id not in dup_done and rng.random() < 0.5:
            dup_done.add(row.worker_id)
            wk["gt_fraud"] = "duplicate_payment"
            txn += 1
            later = credit + dt.timedelta(days=int(rng.integers(3, 20)))
            payments.append({"txn_id": f"TX{txn:08d}", **{**base, "credit_date": later.isoformat()},
                             "gt_fraud": "duplicate_payment"})

    gp_df = pd.DataFrame(gps)
    return {
        "districts": pd.DataFrame(districts),
        "blocks": pd.DataFrame(blocks).drop(columns=["delay_mu"]),
        "panchayats": gp_df,
        "officials": pd.DataFrame(officials),
        "job_cards": pd.DataFrame(households),
        "workers": pd.DataFrame(workers),
        "works": pd.DataFrame(works),
        "muster_rolls": roll_df,
        "attendance": att_df,
        "payments": pd.DataFrame(payments),
    }


if __name__ == "__main__":
    t = generate()
    for k, v in t.items():
        print(f"{k:14s} {len(v):>8,d} rows")
    print(t["workers"].gt_fraud.value_counts())
