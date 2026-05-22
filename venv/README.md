# venv/

ChuanYi 跨平台 Python 虚拟环境目录。

## 目录结构

```
venv/
├── README.md          # 本文档
├── py_venv_mac/       # macOS 的 Python venv（install.sh 自动生成）
└── py_venv_linux/     # Linux 的 Python venv（install.sh 自动生成）
```

每个子目录是一个**独立的 venv**，包含：

- `bin/python` —— Python 解释器（由 uv 管理；用户机器不需要预装 Python）
- `bin/pip` / `bin/uvicorn` / `bin/alembic` 等 —— 装好的命令行工具
- `lib/python3.12/site-packages/` —— 所有依赖包

## 为什么分两个目录

macOS 和 Linux 的某些包（如 `bcrypt` / `cryptography` / `httpx[http2]` 里的 native 扩展）编译产物**不能跨平台共享**。

如果只用一个 `venv/`：
- 你在 Mac 上 `install` 之后，把项目拷到 Linux，import 这些包会段错误或 ImportError
- 反之亦然

所以按平台分隔，彻底避免坑。

## 工具链：uv

依赖管理用 **[uv](https://github.com/astral-sh/uv)**（Astral 出品，Rust 写的），比 pip 快 10-100 倍，且能自动下载并管理 Python 解释器（不依赖系统 Python）。

`install.sh` 第一步会自动检测并安装 uv（一行命令搞定）。

## 手动操作

如果你想在脚本之外操作 venv：

```bash
# macOS
source venv/py_venv_mac/bin/activate

# Linux
source venv/py_venv_linux/bin/activate

# 然后正常用 pip / python / uvicorn / alembic
```

## 重建

如果某个 venv 出问题（依赖损坏、Python 版本要升级等）：

```bash
# 删掉对应目录
rm -rf venv/py_venv_mac/        # 或 py_venv_linux

# 重跑 install.sh —— 几秒钟就重装完
bash install.sh
```

## Git 忽略

`venv/py_venv_mac/` 和 `venv/py_venv_linux/` 都被 `.gitignore` 排除 —— 体积大（~500MB+），且每台机器都该自己生成。

只有本 `README.md` 进 git。
