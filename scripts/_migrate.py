"""Run DB migration — add phone/email/incident_date columns to cases table."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv
load_dotenv()
from caseflow.db import get_engine, create_all_tables
engine = get_engine(os.environ.get("DATABASE_URL", "postgresql://caseflow:caseflow@127.0.0.1:5599/caseflow"))
create_all_tables(engine)
print("Migration complete.")
