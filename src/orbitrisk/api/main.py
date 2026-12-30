from fastapi import FastAPI

from orbitrisk.api.cadastre import router as cadastre_router
from orbitrisk.api.routes import router, v2_router

app = FastAPI(
    title="OrbitRisk API",
    version="0.1.0",
    description="Risk-as-a-Service API for parametric crop insurance.",
)

app.include_router(router)
app.include_router(v2_router)
app.include_router(cadastre_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
