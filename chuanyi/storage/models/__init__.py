"""SQLAlchemy ORM 模型。

按 docs/v3/schema.sql 实现。

模型一览：
- Phase 1.1（本 Sprint）: Model / App / Toolset / Tool / ApiKey / AdminUser
                           Session / Message / ToolCall / AuditLog / OpenApiSnapshot
- Phase 5: Feedback / InsightsCache
- Phase 6: AdvisorSuggestion
- Phase 3+: Script

所有模型继承 Base，含命名约定与 TimestampMixin。
"""

from chuanyi.storage.models.admin_user import AdminUser
from chuanyi.storage.models.api_key import ApiKey
from chuanyi.storage.models.app import App
from chuanyi.storage.models.audit_log import AuditLog
from chuanyi.storage.models.base import Base, TimestampMixin
from chuanyi.storage.models.feedback import Feedback, InsightsCache
from chuanyi.storage.models.message import Message
from chuanyi.storage.models.model import Model
from chuanyi.storage.models.openapi_snapshot import OpenApiSnapshot
from chuanyi.storage.models.pending_prompt import PendingPromptRow
from chuanyi.storage.models.script import Script, ScriptVersion
from chuanyi.storage.models.session import Session
from chuanyi.storage.models.tool import Tool
from chuanyi.storage.models.tool_call import ToolCall
from chuanyi.storage.models.toolset import Toolset

__all__ = [
    "AdminUser",
    "ApiKey",
    "App",
    "AuditLog",
    "Base",
    "Feedback",
    "InsightsCache",
    "Message",
    "Model",
    "OpenApiSnapshot",
    "PendingPromptRow",
    "Script",
    "ScriptVersion",
    "Session",
    "TimestampMixin",
    "Tool",
    "ToolCall",
    "Toolset",
]
