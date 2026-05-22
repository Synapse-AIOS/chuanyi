"""存储层。

按 docs/v4/11-基础设施与部署.md ADR-0013：
- PostgreSQL 主存（生产 + 开发）
- SQLite in-memory 仅 pytest 单测用
- Redis 用于会话缓存 + 限流

Phase 1.1: db engine + redis client + 基础 ORM 模型
Phase 1.2: tools / sessions / messages 完整模型
Phase 5: feedback / insights_cache 模型
Phase 6: advisor_suggestions 模型
"""

from chuanyi.storage.db import get_engine, get_session

__all__ = ["get_engine", "get_session"]
