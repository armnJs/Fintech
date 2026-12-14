import asyncio
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.routers import admin, agent, analytics, auth, cases, nudges, payments
from app.services.seed import seed_database

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Recover-IQ API",
    description="Auditable, mobile-first debt collections platform for banks and NBFCs.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"(http://(localhost|127\.0\.0\.1)(:\d+)?|https://.*\.vercel\.app)",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(cases.router)
app.include_router(agent.router)
app.include_router(nudges.router)
app.include_router(payments.router)
app.include_router(analytics.router)


@app.get("/api/stream")
async def stream_events(once: bool = Query(default=False)):
    async def event_generator():
        yield f"data: {json.dumps({'event': 'connected'})}\n\n"
        if once:
            return
        while True:
            await asyncio.sleep(15)
            yield f"data: {json.dumps({'event': 'heartbeat'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
app.include_router(admin.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "recover-iq-api"}
