"""管理 API（Admin Console 后端）。

按 docs/v3/api/admin-api.md 实现。

Phase 1.2 - Sprint 2.1: apps / openapi 导入
Phase 3+: scripts（自定义 Python）
Phase 5+: insights
Phase 6+: advisor
"""

from fastapi import APIRouter

from chuanyi.api.admin.advisor import router as advisor_router
from chuanyi.api.admin.apps import router as apps_router
from chuanyi.api.admin.dev_key import router as dev_key_router
from chuanyi.api.admin.insights import router as insights_router
from chuanyi.api.admin.logs import router as logs_router
from chuanyi.api.admin.models import router as models_router
from chuanyi.api.admin.openapi import router as openapi_router
from chuanyi.api.admin.scripts import router as scripts_router
from chuanyi.api.admin.setup import router as setup_router
from chuanyi.api.admin.prompt_suggest import router as prompt_suggest_router
from chuanyi.api.admin.test_prompts import router as test_prompts_router

router = APIRouter(prefix="/admin", tags=["admin"])
router.include_router(apps_router)
router.include_router(openapi_router)
router.include_router(logs_router)
router.include_router(setup_router)
router.include_router(models_router)
router.include_router(insights_router)
router.include_router(advisor_router)
router.include_router(scripts_router)
router.include_router(dev_key_router)
router.include_router(test_prompts_router)
router.include_router(prompt_suggest_router)

__all__ = ["router"]
