"""Round-trip test for the real worker-level importer, using MIS-style column names and a saved HTML muster roll."""
import pandas as pd

from app.data import worker_import as wi


def _mis_style_csv(small_tables, folder):
    t = small_tables
    gp = t["panchayats"].gp_id.iloc[0]
    rolls = t["muster_rolls"].merge(t["works"][["work_id", "name", "gp_id"]], on="work_id")
    rolls = rolls[rolls.gp_id == gp]
    a = t["attendance"].merge(rolls, on="msr_no").merge(t["workers"][["worker_id", "job_card_no", "name", "account_no", "bank"]],
                                                         on="worker_id", suffixes=("_work", ""))
    mis = pd.DataFrame({"Muster Roll No": a.msr_no, "Job Card No.": a.job_card_no, "Name of Worker": a["name"],
                        "Total Attendance": a.days, "Work Code": a.work_id, "Work Name": a.name_work,
                        "Date From": pd.to_datetime(a.period_from).dt.strftime("%d/%m/%Y"),
                        "Date To": pd.to_datetime(a.period_to).dt.strftime("%d/%m/%Y"),
                        "A/C No": a.account_no, "Bank Name": a.bank, "Mate": a.mate_id})
    mis.to_csv(folder / "attendance.csv", index=False)
    return mis


def test_csv_import_runs_pipeline_without_labels(small_tables, tmp_path):
    mis = _mis_style_csv(small_tables, tmp_path)
    att, workers, pays, warns = wi.load_folder(tmp_path)
    assert {"msr_no", "job_card_no", "name", "days", "work_code", "period_from", "account_no"} <= set(att.columns)
    tables = wi.build_tables(att, workers, pays, gp="Test GP")
    assert len(tables["workers"]) == mis[["Job Card No.", "Name of Worker"]].drop_duplicates().shape[0]
    assert tables["attendance"].days.sum() == mis["Total Attendance"].sum()
    from app.pipeline.run import run
    meta = run(tables=tables, db_path=tmp_path / "rw.db", verbose=False, dataset="real (imported worker-level)")
    assert meta["evaluation"] == {}                      # no labels -> no fake accuracy numbers
    assert meta["totals"]["workers"] == len(tables["workers"])
    from app import db
    rows = db.query("SELECT * FROM worker_scores", path=tmp_path / "rw.db")
    assert all(not str(r["account_no"]).startswith("UNKNOWN") for r in rows)   # accounts came through
    # with no measurement data, no work may be flagged for productivity
    assert db.query_one("SELECT COUNT(*) n FROM work_scores WHERE productivity_ratio <> 1", path=tmp_path / "rw.db")["n"] == 0


def test_saved_html_muster_roll_is_parsed(tmp_path):
    html = """<html><body>
    <table><tr><td>Muster Roll No. : 3456/2025</td><td>Work Code : 1813009/WC/93393</td></tr>
    <tr><td>Work Name : Farm pond at Survey 12</td><td>From 07/04/2025 To 12/04/2025</td></tr></table>
    <table>
      <tr><td>S.No</td><td>Name/Age</td><td>Job Card No.</td><td>07/04</td><td>08/04</td><td>09/04</td><td>Total Attendance</td><td>A/C No</td></tr>
      <tr><td>1</td><td>Sunita Pawar</td><td>MH-18-001-002-003/45</td><td>P</td><td>P</td><td>A</td><td>5</td><td>1234567890</td></tr>
      <tr><td>2</td><td>Ramesh Jadhav</td><td>MH-18-001-002-003/46</td><td>P</td><td>P</td><td>P</td><td>6</td><td>1234567891</td></tr>
    </table></body></html>"""
    (tmp_path / "msr1.html").write_text(html, encoding="utf-8")
    df, warns = wi.parse_muster_page(tmp_path / "msr1.html")
    assert not warns
    assert list(df.days) == [5, 6]
    assert df.msr_no.iloc[0] == "3456/2025" and df.work_code.iloc[0] == "1813009/WC/93393"
    assert df.period_from.iloc[0] == "07/04/2025" and df.period_to.iloc[0] == "12/04/2025"
