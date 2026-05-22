# 配置管理 —— 单一入口原则

ChuanYi 把配置分两个地方放，**职责完全不重叠**。这是 12-factor 应用的标准做法，也是开源后让贡献者一眼就懂去哪改的关键。

---

## TL;DR

| 你想改什么 | 改哪个文件 |
|---|---|
| 密码 / 密钥 / API key / Token | **`.env`** |
| 端口 / host / CORS / 超时 / 日志级别 | **`chuanyi.yaml`** |
| 启动行为（dev/prod 切换、workers 数） | **启动脚本参数**（`bash scripts/linux-up.sh --prod`） |

启动脚本（`scripts/linux-*.sh` / `scripts/mac-*.sh`）**不应该硬编码业务参数**。它们只做编排，所有可调项必须能在上面两个文件里找到。

---

## 1. `.env` —— 单一 SECRET 入口

只放**敏感信息**：

| 类别 | 例子 |
|---|---|
| 数据库密码 | `DB_PASSWORD` |
| 加密 key | `ENCRYPTION_KEY` |
| JWT secret | `JWT_SECRET` |
| 管理员密码 | `BOOTSTRAP_ADMIN_PASSWORD` |
| LLM API key | `OPENAI_API_KEY` / `DEEPSEEK_API_KEY` 等 |
| 业务系统 token | `ERP_API_TOKEN` 等 |

**规则**：

- ✅ 模板见 [`.env.example`](../.env.example)，按需复制为 `.env`
- ✅ `.env` 已被 `.gitignore`，**永远不要 commit**
- ✅ 加新 secret：在 `.env.example` 加一行（值留空），在你本机 `.env` 填真值
- ❌ 不要在 `.env` 里放端口、CORS、超时等非 secret 参数

**加密 key / JWT secret 怎么生成**：

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

---

## 2. `chuanyi.yaml` —— 单一非 SECRET 入口

放**所有可在不同环境间变化的非敏感配置**：

```yaml
server:
  host: 0.0.0.0
  port: 8000               # ← 改端口在这
  workers: 4
  request_timeout_seconds: 300

console:
  port: 8001               # 控制台单独端口
  auth:
    bootstrap_admin:
      password_env: BOOTSTRAP_ADMIN_PASSWORD   # ← 通过 env 引用 secret

storage:
  postgres:
    url_env: DATABASE_URL                       # ← 引用 .env 里的 URL
    password_env: DB_PASSWORD                   # ← 引用 .env 里的密码
    pool_size: 10
  redis:
    url: redis://localhost:6379/0
    pool_size: 50

security:
  encryption_key_env: ENCRYPTION_KEY            # ← 引用 .env
  jwt_secret_env: JWT_SECRET                    # ← 引用 .env
  api_key_min_length: 32

cors:
  enabled: true
  allow_origins:
    - "http://localhost:5173"                   # ← 改 CORS 在这
    - "http://localhost:9100"

logging:
  level: ${CHUANYI_LOG_LEVEL:-info}             # ← env 可覆盖
  format: json

rate_limit:
  per_user_qps: 10
  per_app_qps: 100
```

**规则**：

- ✅ 端口、host、CORS、超时、限流 / 日志 / 可观测性全在这
- ✅ 引用 secret 时用 `xxx_env: VAR_NAME`（值在 `.env`）
- ✅ 模板见 [chuanyi.example.yaml](../chuanyi.example.yaml)
- ❌ 不要把真 secret 写进 yaml（会进 git）

---

## 3. 启动脚本 —— 编排，不持有配置

`install.sh` / `run.sh` / `stop.sh` 只做编排：

- 检测 OS（mac / linux）
- 装依赖（uv / pnpm）
- 起 Docker（postgres / redis）
- 拉起 uvicorn / vite
- 端口从 `chuanyi.yaml` 读，secret 从 `.env` 读

**反例**（不要这样）：

```bash
# ❌ 错：硬编码端口
uvicorn chuanyi.main:app --port 9999

# ❌ 错：硬编码 secret
export JWT_SECRET="my-real-secret-here"
```

**正例**：

```bash
# ✓ 对：从 yaml 读端口
PORT=$(read_backend_port 8000)   # 见 scripts/_common.sh
uvicorn chuanyi.main:app --port "$PORT"

# ✓ 对：让 uvicorn 自动加载 .env
source .env
exec uvicorn chuanyi.main:app
```

---

## 4. 配置加载优先级

ChuanYi 后端按以下顺序加载（后面覆盖前面）：

```
1. chuanyi.yaml（默认值）
2. 环境变量（含 .env 里的）
3. 命令行参数（uvicorn --port 等）
```

例如：

| 设置 | 来源 | 实际生效 |
|---|---|---|
| `chuanyi.yaml: server.port: 8000` | yaml | 8000 |
| `chuanyi.yaml: server.port: 8000` + `CHUANYI_PORT=9000` env | env 覆盖 | 9000 |
| `chuanyi.yaml: server.port: 8000` + `uvicorn --port 8001` | 命令行 | 8001 |

---

## 5. 加新配置项的流程

### 加 secret（API key、密码等）

1. 在 `.env.example` 加一行（值留空）：
   ```
   NEW_VENDOR_API_KEY=
   ```
2. 在 `chuanyi.yaml` 引用：
   ```yaml
   new_vendor:
     api_key_env: NEW_VENDOR_API_KEY
   ```
3. 本机 `.env` 填真值
4. commit `.env.example` + `chuanyi.yaml`（**不要** commit `.env`）

### 加非 secret（端口、超时、CORS 等）

1. 在 `chuanyi.yaml` 加一节：
   ```yaml
   new_feature:
     timeout_seconds: 30
   ```
2. 后端用 pydantic Settings 模型加载
3. commit `chuanyi.yaml`

### 加启动行为开关（dev / prod 切换、workers 数）

加到 `scripts/linux-up.sh` 或 `scripts/mac-up.sh` 的 flag 解析里：

```bash
bash scripts/linux-up.sh --my-new-flag
```

不要塞进 `.env`。

---

## 6. 生产部署的 secret 管理

`.env` 文件适合 dev / 小规模生产。**大规模生产**建议：

- **Kubernetes**：用 `Secret` 资源，volume mount 到 `/etc/chuanyi/.env`
- **AWS**：用 Parameter Store / Secrets Manager，启动脚本 fetch 后写入 `.env`
- **HashiCorp Vault**：用 Vault Agent sidecar 注入

（K8s / Helm 部署模板由社区贡献，欢迎 PR；当前仓库只附带 systemd 部署模板，见 [deploy/systemd/](../deploy/systemd/)。）

---

## FAQ

**Q：为什么不把端口也放 .env？**
A：端口不是 secret，但又会随环境变化。放 yaml 比放 env 好：① 有结构 / 注释 ② 可以 commit 给团队看 ③ 不会跟密码搅在一起。

**Q：为什么 .env 里有 `NO_PROXY`？这是 secret 吗？**
A：不是，但它是 shell 级行为开关（影响所有进程的网络），不在 yaml 控制范围。例外情况，写在 .env 让 `source .env` 时被加载。

**Q：能不能用 `pydantic-settings` 直接读 yaml 不要 .env？**
A：技术上可以，但 12-factor 原则把 secret 跟代码 / 配置分离 —— `.env` 是为这个分离设计的。开源场景下 `.gitignore` `.env` 是行业惯例，新人一眼能懂。
