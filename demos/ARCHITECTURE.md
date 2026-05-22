# Demos 边界声明

`demos/` 目录下的所有项目（含 LittleMart）都是**完全独立的外部系统**，用来演示 ChuanYi 如何对接第三方业务系统。

## 硬边界

```
┌────────────────────────────────────┐    HTTP only    ┌──────────────────┐
│  ChuanYi（中间件主体）             │ ─────────────►  │  LittleMart      │
│  port 8000 (api) + 5173 (console) │ ◄─────────────  │  port 9100       │
│                                    │                  │                  │
│  代码: /chuanyi/, /chuanyi-console/│                  │  代码: /demos/   │
│  依赖: pyproject.toml             │                  │  依赖: 自带的    │
│                                    │                  │  requirements.txt│
└────────────────────────────────────┘                  └──────────────────┘
```

**ChuanYi 不能 `import littlemart`**，反过来 **LittleMart 也不能 `import chuanyi`**。两边永远只通过 **HTTP** 交互。

## 校验

任何提交前都要确认（CI 可以 lint）：

```bash
# LittleMart 不能引用 chuanyi 包
grep -rn 'from chuanyi\|import chuanyi' demos/

# ChuanYi 主代码不能引用 demos
grep -rn 'littlemart\|demos\.' chuanyi/ migrations/
```

两条命令都应 **0 输出**。如果有输出，就是边界被破坏了，PR 拒绝。

## 为什么坚持这条边界

- **ChuanYi 是产品**：要面对千百个不同业务系统，不能因为某个 demo 而内嵌业务字段
- **Demo 是教材**：业务真实但仅供学习，不应进入产品依赖图
- **职责单一**：ChuanYi 只负责"传译协议"；业务系统只负责"业务"，互不越界
- **可替换**：用户拿走 LittleMart 换成自己的 ERP 后，ChuanYi 部分一行不用改

## demos 目录约定

| 子目录 | 含义 |
|---|---|
| `demos/littlemart/` | 小电商演示系统（FastAPI + SQLite + 前后端） |
| `demos/<future>/` | 任何后续 demo 都遵循同样的隔离原则 |

每个 demo 必须自带：

- `README.md` — 怎么跑、暴露什么端点
- `requirements.txt` — 自己的依赖
- 自己的入口（如 `python -m littlemart.app`）

## 配置 ChuanYi 接入 demo（用户视角）

不需要改 ChuanYi 任何代码，**只是导入 OpenAPI**：

1. 跑起 demo：`cd demos/littlemart && python -m littlemart.app` → port 9100
2. 进 ChuanYi Console → App 管理 → 导入 OpenAPI → URL `http://localhost:9100/openapi.json`
3. 立即生效

要换业务系统？停掉 LittleMart，把 OpenAPI URL 改成你自己业务的 → done。
