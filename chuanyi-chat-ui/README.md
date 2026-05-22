# chuanyi-chat-ui

ChuanYi Chat UI SDK — 给开发者嵌入业务系统的对话能力 SDK。**默认白标**，最终用户感知不到 ChuanYi。

详见 [docs/v4/06-Chat-UI-SDK.md](../docs/v4/06-Chat-UI-SDK.md)。

## 包

| 包 | npm | 用途 |
|---|---|---|
| `@chuanyi/chat-ui-core` | `packages/core` | 协议层（无框架依赖） |
| `@chuanyi/chat-ui-vue` | `packages/vue` | Vue 3 组件 |
| `@chuanyi/chat-ui-react` | `packages/react` | React 18 组件 |
| `@chuanyi/chat-ui-themes` | `packages/themes` | 主题包 |

## 开发

```bash
pnpm install
pnpm dev      # 各包并行 watch
pnpm build    # 全部构建
pnpm test     # 全部测试
```

## Phase

- Phase 1: core（types + SSE client）+ vue（Link/Embed Card + sidebar 布局）
- Phase 2: 6 种 Render Action 渲染器 + ECharts
- Phase 3: react 包发布 + popup/fullscreen/inline 布局
- Phase 4: 5 种 Interactive + 3 种 Workflow Action
- Phase 5: 反馈 UI（评分 / 评论）
