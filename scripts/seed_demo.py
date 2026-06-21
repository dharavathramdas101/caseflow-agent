"""Seed demo data into the DB for dashboard demo."""
import os
import sys
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv
load_dotenv()

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from caseflow.db import Base, CaseModel, EscalationModel, StageEventModel, create_all_tables

DB_URL = os.environ.get("DATABASE_URL", "postgresql://caseflow:caseflow@127.0.0.1:5599/caseflow")
engine = create_engine(DB_URL)
create_all_tables(engine)
Session = sessionmaker(bind=engine)
now = datetime.now(timezone.utc)

with Session() as s:
    cases = [
        CaseModel(case_id="DEMO-001", client_name="Jane Doe",      current_stage="closed",       simulated_day=18, created_at=now-timedelta(days=5), updated_at=now-timedelta(days=1)),
        CaseModel(case_id="DEMO-002", client_name="John Smith",    current_stage="escalated",    simulated_day=15, created_at=now-timedelta(days=4), updated_at=now-timedelta(hours=12)),
        CaseModel(case_id="DEMO-003", client_name="Maria Garcia",  current_stage="insurance",    simulated_day=12, created_at=now-timedelta(days=3), updated_at=now-timedelta(hours=6)),
        CaseModel(case_id="DEMO-004", client_name="Robert Lee",    current_stage="verification", simulated_day=5,  created_at=now-timedelta(days=2), updated_at=now-timedelta(hours=3)),
        CaseModel(case_id="DEMO-005", client_name="Sarah Connor",  current_stage="doc_collection", simulated_day=3, created_at=now-timedelta(days=1), updated_at=now-timedelta(hours=1)),
    ]
    for c in cases:
        s.merge(c)

    escs = [
        EscalationModel(case_id="DEMO-002", reason="Client failed to submit documents by deadline (day 14). Manual follow-up required.", stage_at_esc="doc_collection", simulated_day=15, resolved=False, created_at=now-timedelta(hours=12)),
        EscalationModel(case_id="DEMO-006", reason="Verification failed: documents appear inconsistent with police report.", stage_at_esc="verification", simulated_day=8, resolved=True, resolved_at=now-timedelta(hours=2), resolution="Requested additional docs. Proceeding to insurance.", created_at=now-timedelta(days=1)),
    ]
    for e in escs:
        s.add(e)

    events = [
        StageEventModel(case_id="DEMO-001", stage="intake",        entered_day=0,  exited_day=1,  created_at=now-timedelta(days=5)),
        StageEventModel(case_id="DEMO-001", stage="doc_collection",entered_day=1,  exited_day=5,  created_at=now-timedelta(days=5)),
        StageEventModel(case_id="DEMO-001", stage="verification",   entered_day=5,  exited_day=6,  created_at=now-timedelta(days=4)),
        StageEventModel(case_id="DEMO-001", stage="insurance",      entered_day=6,  exited_day=18, created_at=now-timedelta(days=4)),
        StageEventModel(case_id="DEMO-001", stage="closed",         entered_day=18, exited_day=18, created_at=now-timedelta(days=1)),
        StageEventModel(case_id="DEMO-002", stage="intake",         entered_day=0,  exited_day=1,  created_at=now-timedelta(days=4)),
        StageEventModel(case_id="DEMO-002", stage="doc_collection", entered_day=1,  exited_day=15, created_at=now-timedelta(days=4)),
        StageEventModel(case_id="DEMO-002", stage="escalated",      entered_day=15, exited_day=None, created_at=now-timedelta(hours=12)),
    ]
    for e in events:
        s.add(e)

    s.commit()
    print(f"Seeded DB at {DB_URL}")
    r = s.execute(text("SELECT COUNT(*) FROM cases")).fetchone()
    print(f"  cases: {r[0]}")
    r2 = s.execute(text("SELECT COUNT(*) FROM escalation_queue")).fetchone()
    print(f"  escalations: {r2[0]}")
