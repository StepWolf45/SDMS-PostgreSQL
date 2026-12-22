from fastapi import FastAPI

from app import __version__

app = FastAPI(title="SDMS", version=__version__)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
