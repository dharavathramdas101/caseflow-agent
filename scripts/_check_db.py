from sqlalchemy import create_engine, text
e = create_engine("postgresql://caseflow:caseflow@127.0.0.1:5599/caseflow")
with e.connect() as c:
    cases = c.execute(text("SELECT case_id, client_name, current_stage FROM cases ORDER BY created_at DESC LIMIT 6")).fetchall()
    escs = c.execute(text("SELECT COUNT(*) FROM escalation_queue WHERE resolved=false")).scalar()
    chk = c.execute(text("SELECT COUNT(*) FROM checkpoints")).scalar()
    events = c.execute(text("SELECT COUNT(*) FROM stage_events")).scalar()
    print("CASES:")
    for r in cases: print(f"  {r[0]} | {r[1]} | {r[2]}")
    print(f"Open escalations: {escs}")
    print(f"Checkpoints (crash-safe state): {chk}")
    print(f"Stage events: {events}")
