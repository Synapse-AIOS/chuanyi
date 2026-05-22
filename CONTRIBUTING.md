# 贡献 ChuanYi

谢谢你想来贡献！这份指南帮你少走弯路。

---

## 1. 起步

```bash
# fork + clone
git clone https://github.com/<you>/chuanyi.git
cd chuanyi

# 一键装（macOS / Linux 各走各的）
bash scripts/mac-install.sh        # macOS
bash scripts/linux-install.sh      # Linux

# 跑测试确认环境 OK
bash scripts/mac-test.sh           # macOS
bash scripts/linux-test.sh         # Linux
# 或直接 pytest tests/
```

详细环境与配置：[docs/Configuration.md](docs/Configuration.md)

---

## 2. 改什么、不改什么

| 类型 | 欢迎 PR | 备注 |
|---|---|---|
| 🐛 Bug 修复 | ✅ | 附复现步骤 |
| 📝 文档改进 | ✅ | typo / 翻译 / 补示例都接 |
| ✨ 新模型适配 | ✅ | 加到 `chuanyi/llm/adapters/`，参考 `openai_compat.py` |
| 🧩 新 Action 类型 | ⚠️ 先开 issue 讨论 | 影响 protocol，要协议级 RFC |
| 🔌 新 OpenAPI 扩展（x-cy-*） | ⚠️ 先开 issue 讨论 | 同上 |
| 🌍 i18n / 本地化 | ✅ | 见 `chuanyi-console/src/locales/` |
| 💡 集成 demo（如 ERP / OA 行业范例） | ✅ | 放 `demos/<your-demo>/` |
| 🧪 测试补充 | ✅ | 覆盖率越高越好 |

**不接受**：

- 破坏[三个不变量](README.md#-三个不变量不能破坏)的改动
- 把 ChuanYi 跟具体行业绑死的改动（如医疗、金融专属逻辑）
- 不带测试的破坏性 API 变更

---

## 3. 工程纪律（红线）

详见 [docs/Coding-Conventions.md](docs/Coding-Conventions.md)，几条核心：

- **后端依赖加包**：只改 `pyproject.toml`，**不改** `requirements.txt`（自动派生）
- **前端依赖加包**：`cd chuanyi-console && pnpm add <pkg>`
- **不要** commit `.env`、`venv/py_venv_*/`、`node_modules/`
- **不要** 硬编码本机路径（`/Users/...` / `/home/...`）
- **不要** 把端口、CORS 等非 secret 配置塞进 `.env`
- LLM 编排路径上的关键改动需要带 trace / audit 测试

---

## 4. 提 PR 流程

1. **先 issue** —— 大改动先讨论，避免白做
2. **fork → 分支**：`feat/short-description` 或 `fix/issue-123`
3. **写代码** + **写测试** + **写注释**（注释解释 "为什么"，不是 "做什么"）
4. **跑 lint + 测试**：
   ```bash
   ruff check chuanyi/         # 后端 lint
   pytest tests/               # 后端测试
   cd chuanyi-console && pnpm type-check && pnpm lint
   ```
5. **commit message 规范**（Conventional Commits）：
   ```
   feat(adapters): add OCI generative AI adapter
   fix(orchestration): prevent LLM hallucination when chart action has no data
   docs(configuration): clarify .env vs yaml boundary
   refactor(registry): split openapi_parser into 3 files
   ```
6. **PR 描述**：
   - 解决什么问题（链 issue 编号）
   - 改了什么（高层）
   - 怎么测的
   - 截图 / GIF（如果是 UI 改动）

---

## 5. 协议变更（RFC 流程）

涉及以下任何一项的改动必须先走 RFC：

- Action 类型新增 / 字段变更
- OpenAPI 扩展（`x-cy-*` / `x-chuanyi-*`）新增
- e-context 协议变更
- LLM 请求 / 响应格式变更
- Tool ↔ Adapter 接口变更

**RFC 流程**：

1. 在 `docs/rfc/` 加 `XXXX-short-name.md`（编号顺延）
2. 包含：问题陈述、方案、备选方案、向后兼容性、迁移步骤
3. 提 PR 标签 `rfc:proposed`
4. 至少 7 天讨论窗口
5. 维护者标 `rfc:accepted` 后才能合并实现 PR

---

## 6. 代码风格

**Python**：

- 用 `ruff` + `black`，配置在 `pyproject.toml`
- 函数 / 类必须有 docstring（中文 OK）
- 错误码字符串用 `snake_case`：`"tool_call_failed"`、`"no_active_model"`

**TypeScript / Vue**：

- ESLint + Prettier，配置在 `chuanyi-console/.eslintrc.*`
- 用 `<script setup lang="ts">`，不用 Options API
- props 用 `defineProps<{ ... }>` 类型化

**Shell**：

- 用 `bash`，开头 `set -euo pipefail`
- 函数 / 步骤注释说明意图
- 颜色 / 日志走 `scripts/_common.sh`

---

## 7. 安全披露

发现安全漏洞**不要开公开 issue**。请发邮件到 `<security@chuanyi.dev>`（占位），或 GitHub Private Vulnerability Reporting。

---

## 8. 行为准则

简单一条：**对人和善，对事严苛**。

- 别人代码烂可以指出，但说"这段代码烂"而不是"你烂"
- 评审 PR 时说明 "为什么"（"这样不好" → "这样并发会有竞态"）
- 维护者有最终决定权，但要给出 reasoning

---

## License

贡献的代码默认按 [AGPL v3](LICENSE) 协议发布。
