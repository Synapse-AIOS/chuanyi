"""ChuanYi 测试套件。

按 docs/v4/10-详细开发计划.md §9.2：
- unit/: 单元测试（SQLite in-memory，跑得快）
- integration/: 集成测试（需要 docker-compose 起 PG）
- e2e/: 端到端（完整环境 + LLM）

运行：
    bash scripts/linux-test.sh      # Linux：默认跑 unit/ + lint
    bash scripts/mac-test.sh        # macOS：同上
    pytest tests/                   # 直接全部
    pytest tests/unit/              # 仅单元测试
    pytest tests/integration/       # 仅集成测试（需 docker-compose 起 PG）
    pytest -m unit -k "test_health" # 按标记 + 关键字过滤
"""
