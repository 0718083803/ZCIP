from pathlib import Path
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'zcip.db'}")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)


@event.listens_for(engine, "connect")
def set_sqlite_foreign_keys(dbapi_connection, _connection_record):
    if DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    Base.metadata.create_all(bind=engine)
    if DATABASE_URL.startswith("sqlite"):
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")

        problem_columns = {
            "province_id": "TEXT",
            "district_id": "TEXT",
            "ward_id": "TEXT",
            "locality_id": "TEXT",
        }
        proposal_columns = {
            "problem_addressed": "TEXT",
            "proposed_approach": "TEXT",
            "technologies": "TEXT",
            "skills_required": "TEXT",
            "expected_beneficiaries": "TEXT",
            "implementation_plan": "TEXT",
            "potential_limitations": "TEXT",
        }
        with engine.begin() as connection:
            existing_problems = {
                row[1]
                for row in connection.exec_driver_sql("PRAGMA table_info(community_problems)").fetchall()
            }
            for column, sql_type in problem_columns.items():
                if column not in existing_problems:
                    connection.exec_driver_sql(
                        f"ALTER TABLE community_problems ADD COLUMN {column} {sql_type}"
                    )

            existing = {
                row[1]
                for row in connection.exec_driver_sql("PRAGMA table_info(solution_proposals)").fetchall()
            }
            for column, sql_type in proposal_columns.items():
                if column not in existing:
                    connection.exec_driver_sql(
                        f"ALTER TABLE solution_proposals ADD COLUMN {column} {sql_type}"
                    )
