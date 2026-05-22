"""模式实现层（Layer 2 Executors + Action Generators）。

按 docs/v4/02-Action协议.md 设计：
- link/: NavigationAction（Link + Embed）—— Phase 1.2
- inline/: RenderAction（Chart/Table/Card/Text/Code/Json）—— Phase 2
- interactive/: InteractiveAction（Confirm/Choice/Input/Form/FileUpload）—— Phase 4
- workflow/: WorkflowAction（Plan/Progress/Receipt）—— Phase 4
- tool/: ToolExecutor（http_proxy / chain / custom_python）—— Phase 3
"""
