"""Feature engineering: turn the raw record chain into leakage signals.

Every feature here is computable from public MIS-style records alone (no ground-truth columns
are ever read). Each feature maps to a documented leakage pattern - see FEATURE_DOCS.
"""
from __future__ import annotations

import pandas as pd
import numpy as np

from ..config import HOUSEHOLD_DAY_CAP

# feature -> (human label, leakage pattern it targets, sentence template for explanations)
WORKER_FEATURES = {
    "overlap_weeks":        ("Weeks with >6 days booked", "Muster roll manipulation",
                             "booked for more than 6 days in a single week across worksites ({v:.0f} week(s))"),
    "full_attendance_ratio": ("Share of rolls with full 6/6 attendance", "Muster roll manipulation / ghost",
                              "full 6-of-6 attendance on {v:.0%} of muster rolls (peer median {m:.0%})"),
    "acct_shared_cards":    ("Other job cards paid into same account", "Diverted payment / ghost",
                             "wages credited to an account also used by {v:.0f} other job card(s)"),
    "foreign_acct_ratio":   ("Share of wages to a non-registered account", "Diverted payment",
                             "{v:.0%} of wages credited to an account different from the registered one"),
    "duplicate_txns":       ("Duplicate wage transactions", "Duplicate payment",
                             "{v:.0f} duplicate payment(s) for the same muster roll"),
    "aadhaar_unseeded":     ("Aadhaar not seeded", "Ghost job card",
                             "Aadhaar not seeded with the job card / bank account"),
    "batch_registration":   ("Job cards registered same day in GP", "Ghost job card",
                             "job card issued in a batch of {v:.0f} cards on the same day"),
    "hh_days":              ("Household person-days in FY", "Ghost / inflation",
                             "household logged {v:.0f} person-days (statutory guarantee is 100)"),
    "total_days":           ("Worker person-days in FY", "Inflation",
                             "{v:.0f} person-days in the year (peer median {m:.0f})"),
    "n_mates":              ("Distinct mates", "Muster roll manipulation",
                             "appeared on rolls of {v:.0f} different mates"),
}

WORK_FEATURES = {
    "productivity_ratio":   ("Measured output / labour norm", "Measurement fraud",
                             "measured output is {v:.2f}x what the recorded labour could produce at the norm"),
    "measured_vs_sanctioned": ("Measured / sanctioned quantity", "Measurement fraud",
                               "measured quantity is {v:.0%} of the sanctioned quantity"),
    "full_att_share":       ("Share of attendance entries at 6/6", "Muster roll manipulation",
                             "{v:.0%} of attendance entries are full weeks (peer median {m:.0%})"),
    "shared_acct_share":    ("Wages to shared accounts", "Diverted payment",
                             "{v:.0%} of wages went to accounts shared across job cards"),
    "overlap_share":        ("Workers double-booked", "Muster roll manipulation",
                             "{v:.0%} of person-days are from workers double-booked that week"),
    "pd_per_week":          ("Person-days per week", "Inflation",
                             "{v:.0f} person-days per week (peer median {m:.0f})"),
}


def worker_features(t: dict[str, pd.DataFrame]) -> pd.DataFrame:
    workers, att, rolls, pay, cards = t["workers"], t["attendance"], t["muster_rolls"], t["payments"], t["job_cards"]
    a = att.merge(rolls[["msr_no", "work_id", "mate_id", "week"]], on="msr_no")

    a["full"] = (a.days >= 6).astype(float)
    g = a.groupby("worker_id")
    f = pd.DataFrame({
        "total_days": g.days.sum(),
        "n_rolls": g.size(),
        "n_works": g.work_id.nunique(),
        "n_mates": g.mate_id.nunique(),
        "full_attendance_ratio": g.full.mean(),
    })
    # a week has 6 working days: >6 days booked across rolls in one week is physically impossible
    # (splitting a week between two sites is legitimate, so we test total days, not number of sites)
    wk = a.groupby(["worker_id", "week"]).days.sum()
    f["overlap_weeks"] = (wk > 6).groupby("worker_id").sum()

    # account sharing across *different job cards* (joint household accounts are legitimate)
    p = pay.merge(workers[["worker_id", "job_card_no", "account_no"]].rename(columns={"account_no": "reg_acct"}), on="worker_id")
    cards_per_acct = p.groupby("account_no").job_card_no.nunique()
    p["acct_cards"] = p.account_no.map(cards_per_acct) - 1
    p["foreign_amt"] = p.amount.where(p.account_no != p.reg_acct, 0)
    pg = p.groupby("worker_id")
    f["acct_shared_cards"] = pg.acct_cards.max()
    f["foreign_acct_ratio"] = pg.foreign_amt.sum() / pg.amount.sum()
    f["duplicate_txns"] = pg.msr_no.size() - pg.msr_no.nunique()
    f["total_paid"] = pg.amount.sum()
    p["delay"] = (pd.to_datetime(p.credit_date) - pd.to_datetime(p.fto_date)).dt.days
    f["avg_payment_delay"] = p.groupby("worker_id").delay.mean()

    batch = cards.groupby(["gp_id", "registration_date"]).job_card_no.transform("count")
    cards = cards.assign(batch=batch)
    f = workers.set_index("worker_id")[["job_card_no", "gp_id", "aadhaar_seeded"]].join(f, how="inner")
    f["aadhaar_unseeded"] = (~f.aadhaar_seeded.astype(bool)).astype(int)
    f["batch_registration"] = f.job_card_no.map(cards.set_index("job_card_no").batch)
    f["hh_days"] = f.job_card_no.map(f.groupby("job_card_no").total_days.sum())
    f["over_cap"] = (f.hh_days > HOUSEHOLD_DAY_CAP).astype(int)
    f = f.drop(columns=["aadhaar_seeded"]).fillna(0)
    return f.reset_index()


def work_features(t: dict[str, pd.DataFrame], wf: pd.DataFrame) -> pd.DataFrame:
    works, att, rolls, pay = t["works"], t["attendance"], t["muster_rolls"], t["payments"]
    a = att.merge(rolls[["msr_no", "work_id", "week"]], on="msr_no")
    a["overlap"] = a.groupby(["worker_id", "week"]).days.transform("sum") > 6
    a["ov_days"] = a.days.where(a.overlap, 0)
    a["full"] = (a.days >= 6).astype(float)
    g = a.groupby("work_id")
    f = pd.DataFrame({
        "person_days": g.days.sum(),
        "n_workers": g.worker_id.nunique(),
        "n_weeks": g.week.nunique(),
        "full_att_share": g.full.mean(),
        "overlap_share": g.ov_days.sum() / g.days.sum(),
    })
    shared = set(wf.loc[wf.acct_shared_cards > 0, "worker_id"])
    pw = pay.merge(rolls[["msr_no", "work_id"]], on="msr_no")
    pw["shared_amt"] = pw.amount.where(pw.worker_id.isin(shared), 0)
    gp_ = pw.groupby("work_id")
    f["wages_paid"] = gp_.amount.sum()
    f["shared_acct_share"] = gp_.shared_amt.sum() / gp_.amount.sum()
    f = works.set_index("work_id")[["gp_id", "category", "unit", "sanctioned_units", "measured_units",
                                    "norm_units_per_pd", "material_amount", "sanctioned_amount"]].join(f, how="inner")
    f["productivity_ratio"] = f.measured_units / (f.person_days * f.norm_units_per_pd)
    f["measured_vs_sanctioned"] = f.measured_units / f.sanctioned_units
    f["pd_per_week"] = f.person_days / f.n_weeks
    return f.replace([np.inf, -np.inf], 0).fillna(0).reset_index()
