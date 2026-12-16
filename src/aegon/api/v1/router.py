from fastapi import APIRouter

from aegon.api.v1 import account, alerts, audit, pr_review, triage

router = APIRouter(prefix="/v1")
router.include_router(account.router, tags=["Account"])
router.include_router(pr_review.router, tags=["Code Guardrail"])
router.include_router(triage.router, tags=["Vulnerability Triage"])
router.include_router(alerts.router, tags=["Alert Correlation"])
router.include_router(audit.router, tags=["Governance"])
