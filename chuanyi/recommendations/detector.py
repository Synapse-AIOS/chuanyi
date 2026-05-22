"""硬件 + 网络 + Ollama 探测。

设计要点：
- 全平台：macOS / Linux / Windows
- 不依赖 nvidia-smi 也能跑（捕获 FileNotFoundError）
- 网络探测用 httpx 短超时，避免卡住 CLI
- 所有探测都不抛异常 —— 失败时返回 None / False，由推荐器决定降级
"""

from __future__ import annotations

import asyncio
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Literal

import httpx

from chuanyi.observability import get_logger

logger = get_logger(__name__)


GpuKind = Literal["apple-silicon", "nvidia", "amd", "none", "unknown"]


@dataclass
class HardwareInfo:
    """主机配置 + 网络可达性快照。"""

    os_name: str = ""
    """如 'Darwin' / 'Linux' / 'Windows'。"""
    os_version: str = ""

    cpu_arch: str = ""
    """如 'arm64' / 'x86_64'。"""
    cpu_count: int = 0
    cpu_model: str = ""

    ram_gb: int = 0
    """物理内存（向下取整 GB）。"""

    gpu_kind: GpuKind = "unknown"
    gpu_name: str = ""
    vram_gb: int = 0
    """单卡显存（NVIDIA）；Apple Silicon 共享内存这里填 0。"""

    has_ollama: bool = False
    """本机 11434 端口能 ping 通。"""
    ollama_models: list[str] = field(default_factory=list)

    # 网络可达性（True 代表能访问）
    can_reach_cn: bool = True
    """阿里 / 字节 / DeepSeek 等国内云。"""
    can_reach_global: bool = False
    """OpenAI / Anthropic / Google 等海外云。"""

    @property
    def is_apple_silicon(self) -> bool:
        return self.gpu_kind == "apple-silicon" or (
            self.os_name == "Darwin" and self.cpu_arch in ("arm64", "aarch64")
        )

    @property
    def has_strong_gpu(self) -> bool:
        """显存 ≥ 24G 或 Apple Silicon 内存 ≥ 32G。"""
        if self.gpu_kind == "nvidia":
            return self.vram_gb >= 24
        if self.is_apple_silicon:
            return self.ram_gb >= 32
        return False

    @property
    def has_decent_gpu(self) -> bool:
        """显存 ≥ 8G 或 Apple Silicon 内存 ≥ 16G。"""
        if self.gpu_kind == "nvidia":
            return self.vram_gb >= 8
        if self.is_apple_silicon:
            return self.ram_gb >= 16
        return False


# ============================================================================
# 探测主入口
# ============================================================================


async def detect(*, network_timeout: float = 2.5) -> HardwareInfo:
    """同步 + 异步混合探测，返回完整 HardwareInfo。"""
    info = HardwareInfo()

    # OS / CPU
    info.os_name = platform.system()
    info.os_version = platform.release()
    info.cpu_arch = platform.machine()
    info.cpu_count = os.cpu_count() or 0
    info.cpu_model = _detect_cpu_model()

    # RAM
    info.ram_gb = _detect_ram_gb()

    # GPU
    info.gpu_kind, info.gpu_name, info.vram_gb = _detect_gpu()

    # 网络 + Ollama 并发
    network_results = await asyncio.gather(
        _probe_url("https://api.deepseek.com", timeout=network_timeout),
        _probe_url("https://api.openai.com", timeout=network_timeout),
        _probe_ollama(timeout=1.0),
        return_exceptions=True,
    )
    cn_ok, global_ok, ollama = network_results
    info.can_reach_cn = bool(cn_ok) if not isinstance(cn_ok, BaseException) else True
    info.can_reach_global = bool(global_ok) if not isinstance(global_ok, BaseException) else False
    if isinstance(ollama, dict):
        info.has_ollama = ollama.get("running", False)
        info.ollama_models = ollama.get("models", []) or []

    return info


# ============================================================================
# CPU / RAM
# ============================================================================


def _detect_cpu_model() -> str:
    sys = platform.system()
    try:
        if sys == "Darwin":
            out = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
            ).strip()
            return out
        if sys == "Linux":
            try:
                with open("/proc/cpuinfo", "r", encoding="utf-8") as f:
                    for line in f:
                        if line.startswith("model name"):
                            return line.split(":", 1)[1].strip()
            except OSError:
                pass
        if sys == "Windows":
            out = subprocess.check_output(
                ["wmic", "cpu", "get", "Name"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
            )
            for line in out.splitlines():
                line = line.strip()
                if line and line.lower() != "name":
                    return line
    except Exception:  # noqa: BLE001
        return ""
    return ""


def _detect_ram_gb() -> int:
    sys = platform.system()
    try:
        if sys == "Darwin":
            out = subprocess.check_output(
                ["sysctl", "-n", "hw.memsize"], text=True, timeout=1.5
            ).strip()
            return int(int(out) / (1024**3))
        if sys == "Linux":
            try:
                with open("/proc/meminfo", "r", encoding="utf-8") as f:
                    for line in f:
                        if line.startswith("MemTotal:"):
                            kb = int(line.split()[1])
                            return int(kb / (1024**2))
            except OSError:
                return 0
        if sys == "Windows":
            out = subprocess.check_output(
                ["wmic", "computersystem", "get", "TotalPhysicalMemory"],
                text=True,
                timeout=2.0,
            )
            for line in out.splitlines():
                line = line.strip()
                if line.isdigit():
                    return int(int(line) / (1024**3))
    except Exception:  # noqa: BLE001
        return 0
    return 0


# ============================================================================
# GPU
# ============================================================================


def _detect_gpu() -> tuple[GpuKind, str, int]:
    """
    Returns:
        (kind, name, vram_gb)
    """
    sys = platform.system()
    arch = platform.machine()

    # macOS arm64 → Apple Silicon
    if sys == "Darwin" and arch in ("arm64", "aarch64"):
        # 拿 chip 名（M1 / M2 / M3 / M3 Pro / M4 等）
        try:
            out = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                text=True,
                timeout=1.5,
            ).strip()
            return ("apple-silicon", out, 0)
        except Exception:  # noqa: BLE001
            return ("apple-silicon", "Apple Silicon", 0)

    # nvidia-smi
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=name,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                timeout=2.5,
            ).strip()
            if out:
                first = out.splitlines()[0]
                parts = [p.strip() for p in first.split(",")]
                if len(parts) >= 2:
                    return ("nvidia", parts[0], int(int(parts[1]) / 1024))
        except Exception:  # noqa: BLE001
            pass

    # rocm-smi (AMD) — 简略
    if shutil.which("rocm-smi"):
        return ("amd", "AMD GPU", 0)

    return ("none", "", 0)


# ============================================================================
# Ollama
# ============================================================================


async def _probe_ollama(*, timeout: float = 1.0) -> dict:
    """探测本地 Ollama，列出已拉模型。"""
    url = "http://localhost:11434/api/tags"
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return {"running": False, "models": []}
            data = resp.json()
            return {
                "running": True,
                "models": [m.get("name", "") for m in data.get("models", [])],
            }
    except Exception:  # noqa: BLE001
        return {"running": False, "models": []}


# ============================================================================
# 网络可达性
# ============================================================================


async def _probe_url(url: str, *, timeout: float = 2.5) -> bool:
    """HEAD/GET 探测一个 URL。任何 HTTP 响应（即使 401/403）都视为可达。"""
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            try:
                resp = await client.head(url)
            except httpx.HTTPError:
                resp = await client.get(url)
            return 100 <= resp.status_code < 600
    except Exception:  # noqa: BLE001
        return False


__all__ = ["HardwareInfo", "detect"]
