from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from .database import Base, engine
from .routers import auth, tickets, admin, documents

Base.metadata.create_all(bind=engine)
# Lightweight SQLite migration for databases created by earlier project versions.
if engine.dialect.name == "sqlite":
    from sqlalchemy import inspect, text
    columns = {column["name"] for column in inspect(engine).get_columns("users")}
    if "is_banned" not in columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE users ADD COLUMN is_banned BOOLEAN NOT NULL DEFAULT 0"))
app = FastAPI(title="Fixdesk", version="1.1.0",
              description="Equipment repair request management API")

@app.middleware("http")
async def no_cache_for_ui(request, call_next):
    # Never let the browser reuse an old copy of the interface.
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-store"
    return response

app.include_router(auth.router)
app.include_router(tickets.router)
app.include_router(admin.router)
app.include_router(documents.router)

STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")

@app.get("/health", tags=["System"])
def health():
    return {"status": "ok"}
