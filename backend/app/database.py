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
        problem_columns = {
            "country_id": "TEXT",
            "province_id": "TEXT",
            "district_id": "TEXT",
            "ward_id": "TEXT",
            "locality_id": "TEXT",
            "analysis_retry_status": "TEXT",
            "analysis_retry_started_at": "DATETIME",
            "analysis_retry_attempt_count": "INTEGER",
            "analysis_retry_window_started_at": "DATETIME",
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

        raw = engine.raw_connection()
        cursor = raw.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=OFF")

            existing_problems = {row[1] for row in cursor.execute("PRAGMA table_info(community_problems)").fetchall()}
            for column, sql_type in problem_columns.items():
                if column not in existing_problems:
                    cursor.execute(f"ALTER TABLE community_problems ADD COLUMN {column} {sql_type}")

            country_row = cursor.execute("SELECT id FROM countries WHERE code = 'ZW' LIMIT 1").fetchone()
            if country_row:
                country_id = country_row[0]
                cursor.execute(
                    "UPDATE community_problems SET country_id = ? "
                    "WHERE country_id IS NULL AND province_id IS NOT NULL "
                    "AND EXISTS (SELECT 1 FROM provinces WHERE provinces.id = community_problems.province_id AND provinces.country_id = ?)",
                    (country_id, country_id),
                )
                cursor.execute(
                    "UPDATE community_problems SET country_id = ? "
                    "WHERE country_id IS NULL AND district_id IS NOT NULL "
                    "AND EXISTS (SELECT 1 FROM districts JOIN provinces ON provinces.id = districts.province_id WHERE districts.id = community_problems.district_id AND provinces.country_id = ?)",
                    (country_id, country_id),
                )

            existing_problem_columns = {row[1] for row in cursor.execute("PRAGMA table_info(community_problems)").fetchall()}
            country_foreign_keys = {row[2] for row in cursor.execute("PRAGMA foreign_key_list(community_problems)").fetchall()}

            if "countries" not in country_foreign_keys:
                cursor.execute("PRAGMA legacy_alter_table=ON")
                cursor.execute("ALTER TABLE community_problems RENAME TO community_problems_p1_old")
                cursor.execute("""
                    CREATE TABLE community_problems (
                        id TEXT PRIMARY KEY,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        country_id TEXT,
                        title TEXT NOT NULL,
                        description TEXT NOT NULL,
                        province TEXT NOT NULL,
                        district TEXT NOT NULL,
                        community TEXT,
                        province_id TEXT,
                        district_id TEXT,
                        ward_id TEXT,
                        locality_id TEXT,
                        sector TEXT NOT NULL,
                        affected_population TEXT,
                        existing_attempts TEXT NOT NULL DEFAULT '',
                        additional_context TEXT NOT NULL DEFAULT '',
                        people_affected INTEGER,
                        status TEXT NOT NULL DEFAULT 'PENDING_ANALYSIS',
                        verification_status TEXT NOT NULL DEFAULT 'UNVERIFIED',
                        is_demo BOOLEAN NOT NULL DEFAULT 0,
                        analysis_status TEXT NOT NULL DEFAULT 'PENDING_ANALYSIS',
                        analysis_error TEXT,
                        analysis_retry_status TEXT NOT NULL DEFAULT 'IDLE',
                        analysis_retry_started_at DATETIME,
                        analysis_retry_attempt_count INTEGER NOT NULL DEFAULT 0,
                        analysis_retry_window_started_at DATETIME,
                        FOREIGN KEY(country_id) REFERENCES countries(id),
                        FOREIGN KEY(province_id) REFERENCES provinces(id),
                        FOREIGN KEY(district_id) REFERENCES districts(id),
                        FOREIGN KEY(ward_id) REFERENCES wards(id),
                        FOREIGN KEY(locality_id) REFERENCES localities(id)
                    )
                """)
                common_columns = [
                    column for column in (
                        "id", "created_at", "updated_at", "country_id", "title", "description",
                        "province", "district", "community", "province_id", "district_id", "ward_id",
                        "locality_id", "sector", "affected_population", "existing_attempts",
                        "additional_context", "people_affected", "status", "verification_status",
                        "is_demo", "analysis_status", "analysis_error",
                    ) if column in existing_problem_columns
                ]
                columns_sql = ", ".join(common_columns)
                cursor.execute(
                    f"INSERT INTO community_problems ({columns_sql}) "
                    f"SELECT {columns_sql} FROM community_problems_p1_old"
                )
                cursor.execute("DROP TABLE community_problems_p1_old")
                cursor.execute("PRAGMA legacy_alter_table=OFF")
                cursor.execute("CREATE INDEX IF NOT EXISTS ix_community_problems_country_id ON community_problems(country_id)")
                cursor.execute("CREATE INDEX IF NOT EXISTS ix_community_problems_province_id ON community_problems(province_id)")
                cursor.execute("CREATE INDEX IF NOT EXISTS ix_community_problems_district_id ON community_problems(district_id)")
                cursor.execute("CREATE INDEX IF NOT EXISTS ix_community_problems_ward_id ON community_problems(ward_id)")

            existing = {row[1] for row in cursor.execute("PRAGMA table_info(solution_proposals)").fetchall()}
            for column, sql_type in proposal_columns.items():
                if column not in existing:
                    cursor.execute(f"ALTER TABLE solution_proposals ADD COLUMN {column} {sql_type}")

            raw.commit()
            cursor.execute("PRAGMA foreign_keys=ON")
        except Exception:
            raw.rollback()
            raise
        finally:
            cursor.close()
            raw.close()
