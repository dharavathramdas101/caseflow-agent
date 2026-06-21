import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv; load_dotenv()
from sqlalchemy import create_engine, text
e = create_engine(os.environ.get("DATABASE_URL", "postgresql://caseflow:caseflow@127.0.0.1:5599/caseflow"))
with e.connect() as c:
    cols = c.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name='cases' ORDER BY ordinal_position")).fetchall()
    print("cases columns:", [r[0] for r in cols])
