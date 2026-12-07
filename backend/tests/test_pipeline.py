import json

from app import db
from app.chat import sahayak, knowledge


# ---------------------------------------------------------------- data generator
def test_generator_record_chain(small_tables):
    t = small_tables
    assert set(t["attendance"].msr_no) <= set(t["muster_rolls"].msr_no)
    assert set(t["muster_rolls"].work_id) <= set(t["works"].work_id)
    assert set(t["payments"].worker_id) <= set(t["workers"].worker_id)
    assert t["workers"].worker_id.is_unique and t["job_cards"].job_card_no.is_unique


def test_accounts_not_shared_between_honest_job_cards(small_tables):
    w = small_tables["workers"]
    honest = w[w.gt_fraud == "none"]
    cards_per_acct = honest.groupby("account_no").job_card_no.nunique()
    assert cards_per_acct.max() == 1, "honest households must not collide on account numbers"


def test_all_patterns_planted(small_tables):
    kinds = set(small_tables["workers"].gt_fraud)
    assert {"ghost", "muster_inflation", "diverted_payment", "duplicate_payment"} <= kinds


def test_no_honest_impossible_week(small_tables):
    t = small_tables
    a = t["attendance"].merge(t["muster_rolls"][["msr_no", "week"]], on="msr_no")
    a = a.merge(t["workers"][["worker_id", "gt_fraud"]], on="worker_id")
    honest = a[a.gt_fraud == "none"].groupby(["worker_id", "week"]).days.sum()
    assert honest.max() <= 6


# ---------------------------------------------------------------- pipeline
def test_pipeline_detects_planted_leakage(pipeline_meta):
    ev = pipeline_meta["evaluation"]
    hy = ev["workers"]["hybrid (model OR rules)"]
    assert hy["recall"] >= 0.9
    assert hy["roc_auc"] >= 0.9
    assert ev["rings"]["recall"] >= 0.66


def test_every_flag_has_a_reason(pipeline_meta):
    rows = db.query("SELECT reasons FROM worker_scores WHERE flagged=1")
    assert rows and all(json.loads(r["reasons"]) for r in rows)


def test_honest_low_activity_not_flagged_for_low_values(pipeline_meta):
    # one-sided clipping: a worker with very few days must not be flagged by the model alone for that
    r = db.query_one("SELECT COUNT(*) n FROM worker_scores WHERE total_days <= 3 AND flag_model=1 AND n_rules=0 AND aadhaar_unseeded=0")
    assert r["n"] == 0


def test_cases_created_and_preserved(pipeline_meta, small_tables):
    from app.pipeline.run import run
    case = db.query_one("SELECT case_id FROM cases LIMIT 1")
    with db.session() as con:
        con.execute("UPDATE cases SET status='Confirmed', remarks='field visit' WHERE case_id=?", (case["case_id"],))
    run(tables={k: v.copy() for k, v in small_tables.items()}, verbose=False)
    again = db.query_one("SELECT status, remarks FROM cases WHERE case_id=?", (case["case_id"],))
    assert again == {"status": "Confirmed", "remarks": "field visit"}


# ---------------------------------------------------------------- API
def test_api_never_leaks_ground_truth(client):
    w = client.get("/api/workers?size=5").json()["items"]
    assert w and not any(k.startswith("gt_") for k in w[0])
    detail = client.get(f"/api/workers/{w[0]['worker_id']}").json()
    assert not any(k.startswith("gt_") for k in detail["worker"])
    k = client.get("/api/works?size=1").json()["items"][0]
    assert not any(x.startswith("gt_") for x in k)


def test_api_endpoints(client):
    for path in ["/api/health", "/api/overview", "/api/geo/districts", "/api/rings", "/api/cases", "/api/meta",
                 "/api/search?q=W0", "/api/export/flagged-workers.csv", "/api/sources"]:
        assert client.get(path).status_code == 200, path
    d = client.get("/api/geo/districts").json()[0]["district_id"]
    b = client.get(f"/api/geo/district/{d}").json()["blocks"][0]["block_id"]
    g = client.get(f"/api/geo/block/{b}").json()["panchayats"][0]["gp_id"]
    assert client.get(f"/api/geo/panchayat/{g}").status_code == 200


def test_case_update_requires_login(client):
    cid = client.get("/api/cases?size=1").json()["items"][0]["case_id"]
    assert client.patch(f"/api/cases/{cid}", json={"status": "Dismissed"}).status_code == 401
    assert client.post("/api/login", json={"username": "officer", "password": "wrong"}).status_code == 401
    tok = client.post("/api/login", json={"username": "officer", "password": "audit@123"}).json()["token"]
    r = client.patch(f"/api/cases/{cid}", json={"status": "Under Verification", "remarks": "test"},
                     headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200 and r.json()["status"] == "Under Verification"
    assert client.get(f"/api/cases/{cid}/log").json()[0]["by_user"] == "officer"
    bad = client.patch(f"/api/cases/{cid}", json={"status": "Hacked"}, headers={"Authorization": f"Bearer {tok}"})
    assert bad.status_code == 400


# ---------------------------------------------------------------- Sahayak
def test_chat_routes_worker_id(client):
    wid = client.get("/api/workers?flagged=true&size=1").json()["items"][0]["worker_id"]
    r = client.post("/api/chat", json={"message": f"why is {wid} flagged?", "use_llm": False}).json()
    assert r["mode"] == "rules" and wid in r["answer"] and r["sources"][0]["id"] == wid


def test_chat_ranking_and_kb(client):
    r = client.post("/api/chat", json={"message": "Which district has the highest leakage?", "use_llm": False}).json()
    assert "Top districts" in r["answer"]
    r = client.post("/api/chat", json={"message": "what is the rule for wage payment delay compensation?", "use_llm": False}).json()
    assert "0.05%" in r["answer"]


def test_chat_never_empty(client):
    r = client.post("/api/chat", json={"message": "hello", "use_llm": False}).json()
    assert r["answer"].strip()


def test_kb_search():
    assert knowledge.search("social audit by gram sabha")[0]["id"] == "social_audit"
    assert sahayak.llm_status()["available"] is False   # disabled in tests


# ---------------------------------------------------------------- real-data indicator logic (offline, tiny fixture)
def test_realdata_build_and_score():
    import pandas as pd
    from app.data import realdata
    n = 30
    base = {"lgd_dist": list(range(1, n + 1)), "dist": [f"D{i}" for i in range(n)], "state": ["S1"] * 15 + ["S2"] * 15}
    prog = pd.DataFrame({**base, "reghh_26": 1000, "regper_26": 2000, "jcdelhh_26": [10] * (n - 1) + [700], "edmhh_26": 500,
                         "eavhh_26": 400, "teavpd_26": 16000, "famc100_26": 5})
    must = pd.DataFrame({"lgd_dist": base["lgd_dist"], "mrunsisu26": 100, "mrunszer26": 10, "mrunsdel26": 1, "tmrunsfil26": 90, "wagmrcov26": 80})
    joint = pd.DataFrame({"lgd_dist": base["lgd_dist"], **{c: 0 for c in ("jtacbk7_26", "jtacbk9_26", "jtacpo7_26", "jtacpo9_26")}})
    period = pd.DataFrame({"lgd_dist": base["lgd_dist"], "thhe150_26": 2, "tahhe150_26": 0, "tdeae150_26": 0, "tadeae150_26": 0, "tathhe_26": 400})
    deleted = pd.DataFrame({"lgd_district_code": base["lgd_dist"], "workers_regis_tot": 2000, "workers_with_ac_nos_per": 1.0,
                            "workers_photo_perc": 1.0, "workers_with_ac_nos_no": 1, "workers_photo_no": 1})
    pattern = pd.DataFrame({"district": base["dist"], "state": base["state"], **{f"{m}_month_household": 50 for m in realdata.MONTHS}})
    ind = realdata.build({"progress": prog, "muster": must, "joint": joint, "period": period, "deleted": deleted, "pattern": pattern})
    assert abs(ind.loc[ind.lgd_dist == 30, "jc_deleted_pct"].iloc[0] - 70.0) < 1e-6
    assert (ind.days_vs_state.round(6) == 1.0).all()          # identical districts -> exactly state norm
    scored, meta = realdata.score(ind)
    top = scored.iloc[0]
    assert top.lgd_dist == 30 and "deleted" in top.reasons    # the planted outlier ranks first, with the right reason
