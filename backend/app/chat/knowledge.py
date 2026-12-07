"""Small curated reference notes on MGNREGA rules used by the Sahayak assistant.

These are paraphrased summaries for orientation only. Before quoting any of them in a report,
verify against the bare Act (MGNREG Act, 2005, Schedules I & II) and the latest MoRD circulars /
Annual Master Circular on nrega.nic.in.
"""

KB = [
    {"id": "guarantee", "keys": ["100 day", "100-day", "hundred", "guarantee", "100 din", "सौ दिन", "100 दिन", "cap", "limit"],
     "title": "100-day guarantee",
     "text": "The Act guarantees at least 100 days of unskilled manual wage employment per rural household per financial year "
             "to adult members who volunteer (Section 3). Additional days may be notified, e.g. in drought/disaster-affected areas. "
             "In this tool, a household above 100 days without a recorded extension is treated as a risk signal, not proof."},
    {"id": "job_card", "keys": ["job card", "jobcard", "registration", "register", "जॉब कार्ड", "पंजीकरण"],
     "title": "Job cards",
     "text": "A household registers with the Gram Panchayat and is issued a job card with photographs of adult members, normally "
             "within 15 days of application. Ghost or duplicate job cards are a known leakage route; this tool looks for batch "
             "registrations, unseeded Aadhaar and accounts shared across job cards."},
    {"id": "work_15", "keys": ["unemployment", "allowance", "demand", "apply for work", "बेरोजगारी", "भत्ता"],
     "title": "Work on demand",
     "text": "Work must be provided within 15 days of the application for work; otherwise the applicant is entitled to an "
             "unemployment allowance (Section 7)."},
    {"id": "wage_delay", "keys": ["delay", "late payment", "compensation", "15 days", "wage payment", "देरी", "विलंब", "मुआवजा", "payment time"],
     "title": "Timely wage payment",
     "text": "Wages are to be paid within 15 days of the closure of the muster roll. For delays beyond that, workers are entitled "
             "to delay compensation at 0.05% of the unpaid wages per day of delay (Schedule II). This dashboard reports the share "
             "of payments credited more than 15 days after muster-roll closure."},
    {"id": "muster", "keys": ["muster", "attendance", "nmms", "हाजिरी", "मस्टर", "geotag", "photo"],
     "title": "Muster rolls & attendance",
     "text": "Attendance is recorded on e-muster rolls issued for each work; muster rolls must be available at the worksite for "
             "public inspection. Attendance through the NMMS app (time-stamped, geotagged photos) has been made mandatory for most "
             "works since 2023. Being booked for more than 6 days in a week across sites is physically impossible and is a hard rule here."},
    {"id": "payment_route", "keys": ["aadhaar", "abps", "bank", "account", "dbt", "fto", "आधार", "खाता", "बैंक"],
     "title": "Payment route",
     "text": "Wages are paid by electronic Fund Transfer Orders (FTO) directly into workers' bank/post-office accounts; the "
             "Aadhaar Based Payment System (ABPS) has been mandated as the primary route since 2024. Wages landing in an account "
             "not registered to the worker, or one account receiving wages for several job cards, are diversion signals."},
    {"id": "measurement", "keys": ["measurement", "measure", "mb ", "measurement book", "sor", "schedule of rates", "माप", "productivity"],
     "title": "Work measurement",
     "text": "Technical staff (Junior Engineer / Technical Assistant) measure completed work and record it in the Measurement Book; "
             "payments are linked to the Schedule of Rates (SoR). This tool compares measured output against what the recorded "
             "labour could plausibly produce at the norm, and against the sanctioned quantity."},
    {"id": "contractor", "keys": ["contractor", "machine", "60:40", "labour material", "ठेकेदार", "material"],
     "title": "No contractors; 60:40 ratio",
     "text": "Contractors and labour-displacing machinery are not permitted in MGNREGA works (Schedule I), and the labour to material "
             "cost ratio should be at least 60:40 at the Gram Panchayat level."},
    {"id": "social_audit", "keys": ["social audit", "gram sabha", "audit", "सामाजिक", "ग्राम सभा", "cag"],
     "title": "Social audit & CAG",
     "text": "The Gram Sabha conducts social audits of all works in the panchayat (Section 17), supported by State Social Audit Units. "
             "The CAG's performance audit of MGNREGA (Report No. 6 of 2013) reported irregularities in job cards, muster rolls, "
             "works records and payments - the same chain this tool analyses."},
    {"id": "method", "keys": ["how does", "method", "isolation", "model", "algorithm", "explain", "why flagged", "risk score",
                              "kaise", "कैसे", "मॉडल", "score"],
     "title": "How risk scores work",
     "text": "Each worker and work gets ~6-10 leakage features from the records. An Isolation Forest (unsupervised - no fraud labels "
             "needed) ranks how unusual each record is; the score is shown as a 0-100 percentile. Hard rules (e.g. >6 days in a week, "
             "duplicate payment, account shared by 3+ job cards) raise the score to at least 85. Every flag lists its reasons. A NetworkX "
             "graph of workers-accounts-mates then finds collusion rings. A flag means 'verify in the field', never 'proven fraud'."},
]


def search(text: str, k: int = 2) -> list[dict]:
    t = text.lower()
    scored = [(sum(1 for key in e["keys"] if key in t), e) for e in KB]
    return [e for s, e in sorted(scored, key=lambda x: -x[0]) if s > 0][:k]
