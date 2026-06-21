"""Idempotent DB initialisation — creates all tables if they don't exist."""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv()

from caseflow.db import get_engine, create_all_tables

def main():
    engine = get_engine()
    create_all_tables(engine)
    print("CaseFlow tables created (or already exist).")

if __name__ == "__main__":
    main()
