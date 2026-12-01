import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import initialize_indexes
from app.services.agent_workspace import evaluate_sla_notifications
from app.routes.agent_workspace import router as agent_workspace_router
from app.routes.auth import router as auth_router
from app.routes.dashboard import router as dashboard_router
from app.routes.health import router as health_router
from app.routes.customer import router as customer_router
from app.routes.admin import router as admin_router
from app.routes.knowledge import router as knowledge_router
from app.routes.tickets import router as tickets_router

logger = logging.getLogger(__name__)


async def _run_sla_monitor() -> None:
    while True:
        try:
            await asyncio.to_thread(evaluate_sla_notifications)
        except Exception as exc:
            logger.error("SLA monitor iteration failed (%s)", type(exc).__name__)
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(initialize_indexes)
    monitor = asyncio.create_task(_run_sla_monitor())
    try:
        yield
    finally:
        monitor.cancel()
        try:
            await monitor
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="SupportOps API",
    description="API foundation for the SupportOps customer-support platform.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(agent_workspace_router, prefix="/api")
app.include_router(dashboard_router, prefix="/api")
app.include_router(tickets_router, prefix="/api")
app.include_router(customer_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(knowledge_router, prefix="/api")
