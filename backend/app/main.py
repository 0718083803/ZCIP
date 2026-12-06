from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from sqlalchemy import text
from fastapi.middleware.cors import CORSMiddleware

from .database import init_db, SessionLocal
from .models import CommunityProblem
from .api import clusters, dashboard, locations, problems
from .models import Province
from .services.geography import import_geography


SEED_PROBLEMS = [
    {
        "title": "Shared borehole supply interruptions",
        "description": "A rural community experiences recurring interruptions to a shared borehole, limiting reliable access to clean water.",
        "province": "Lusaka",
        "district": "Chongwe",
        "community": "Synthetic Demo Community A",
        "sector": "Water and sanitation",
        "affected_population": "Households served by the shared borehole",
        "existing_attempts": "Informal maintenance arrangements have been attempted.",
        "additional_context": "Synthetic seed record for interface and dashboard testing. No AI analysis was generated.",
        "people_affected": 420,
    },
    {
        "title": "Post-harvest maize losses",
        "description": "Smallholder farmers in a demo district report losses after harvest because of limited drying and storage capacity.",
        "province": "Central",
        "district": "Kabwe",
        "community": "Synthetic Demo Community B",
        "sector": "Agriculture",
        "affected_population": "Smallholder farming households",
        "existing_attempts": "Farmers use shared sacks and covered drying areas.",
        "additional_context": "Synthetic seed record for interface and dashboard testing. No AI analysis was generated.",
        "people_affected": 280,
    },
    {
        "title": "Unreliable rural learning connectivity",
        "description": "A demo community learning centre has irregular internet access and limited devices for digital learning.",
        "province": "Copperbelt",
        "district": "Kitwe",
        "community": "Synthetic Demo Community C",
        "sector": "Education",
        "affected_population": "Learners and volunteer instructors",
        "existing_attempts": "The centre uses periodic mobile data access.",
        "additional_context": "Synthetic seed record for interface and dashboard testing. No AI analysis was generated.",
        "people_affected": 135,
    },
]


def seed_demo_data():
    db = SessionLocal()
    try:
        if db.query(CommunityProblem).count() == 0:
            for item in SEED_PROBLEMS:
                db.add(CommunityProblem(**item, status="PENDING_ANALYSIS", verification_status="UNVERIFIED", is_demo=True, analysis_status="SEEDED_WITHOUT_AI", analysis_error="Synthetic demo original: no provider analysis was generated"))
            db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        if db.query(Province).count() == 0:
            import_geography()
    finally:
        db.close()
    seed_demo_data()
    yield


app = FastAPI(title="ZCIP API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://zcip.sandebrandon13.workers.dev",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "X-Admin-Key"],
)

app.include_router(problems.router)
app.include_router(dashboard.router)
app.include_router(locations.router)
app.include_router(clusters.router)


@app.get("/health")
def health():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception:
        return Response(content='{"status":"degraded","database":"unavailable"}', status_code=503, media_type="application/json")
    finally:
        db.close()
