"""Aggregates feature routers. Probes at the root, features under /api/v1."""

from fastapi import APIRouter

from kaghaz.modules.admin.router import router as admin_router
from kaghaz.modules.agent.router import router as agent_router
from kaghaz.modules.api_keys.router import router as api_keys_router
from kaghaz.modules.audit.router import router as audit_router
from kaghaz.modules.auth.router import router as auth_router
from kaghaz.modules.chat.router import router as chat_router
from kaghaz.modules.documents.router import router as documents_router
from kaghaz.modules.feedback.router import router as feedback_router
from kaghaz.modules.health.router import router as health_router
from kaghaz.modules.judgments.router import router as judgments_router
from kaghaz.modules.lookup.router import router as lookup_router
from kaghaz.modules.notices.router import router as notices_router
from kaghaz.modules.tenants.router import router as tenants_router
from kaghaz.modules.users.router import router as users_router

api_router = APIRouter()
api_router.include_router(health_router)

v1 = APIRouter(prefix="/api/v1")
for feature_router in (
    auth_router,
    tenants_router,
    users_router,
    audit_router,
    documents_router,
    chat_router,
    agent_router,
    feedback_router,
    notices_router,
    judgments_router,
    admin_router,
    api_keys_router,
    lookup_router,
):
    v1.include_router(feature_router)
api_router.include_router(v1)
