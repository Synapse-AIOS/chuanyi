"""Workflow 生成器（Plan/Progress/Receipt）测试。"""

from __future__ import annotations

import pytest

from chuanyi.modes.workflow.generators import (
    build_plan,
    build_progress,
    build_receipt,
)


@pytest.mark.unit
class TestBuildPlan:
    def test_basic(self):
        plan = build_plan(
            steps=[
                {"title": "下载数据", "tool_name": "exportData"},
                {"title": "发邮件", "tool_name": "sendMail"},
            ],
            title="批量导出",
            trace_id="t1",
        )
        assert plan.subtype == "plan"
        assert plan.title == "批量导出"
        assert len(plan.steps) == 2
        assert plan.steps[0].index == 0
        assert plan.steps[0].tool_name == "exportData"
        assert plan.status == "draft"
        assert plan.trace_id == "t1"

    def test_needs_confirmation(self):
        plan = build_plan(
            steps=[{"title": "Step 1"}],
            needs_confirmation=True,
        )
        assert plan.needs_confirmation is True


@pytest.mark.unit
class TestBuildProgress:
    def test_running(self):
        p = build_progress(
            current=2,
            total=10,
            label="处理客户",
            action_id="prog_1",
            status="running",
        )
        assert p.subtype == "progress"
        assert p.id == "prog_1"
        assert p.progress.current == 2
        assert p.progress.total == 10
        assert p.status == "running"

    def test_completed(self):
        p = build_progress(
            current=10, total=10, action_id="prog_1", status="completed"
        )
        assert p.status == "completed"

    def test_eta(self):
        p = build_progress(
            current=5, total=10, action_id="x", eta_seconds=30,
        )
        assert p.eta_seconds == 30


@pytest.mark.unit
class TestBuildReceipt:
    def test_basic(self):
        r = build_receipt(summary="完成 100 单导出", duration_ms=1234)
        assert r.subtype == "receipt"
        assert r.status == "success"
        assert r.summary == "完成 100 单导出"
        assert r.duration_ms == 1234

    def test_with_artifacts(self):
        r = build_receipt(
            summary="导出完成",
            artifacts=[
                {"type": "download", "title": "CSV", "url": "https://x/y.csv"},
                {"label": "PDF", "url": "https://x/z.pdf"},  # 用 label 也能识别
            ],
        )
        assert len(r.artifacts) == 2
        assert r.artifacts[0].type == "download"
        assert r.artifacts[1].title == "PDF"

    def test_with_details(self):
        r = build_receipt(
            summary="完成",
            details=[
                {"step": "fetch", "status": "ok", "message": "拿到数据"},
                {"step": "save", "status": "error", "message": "DB 写入失败"},
            ],
        )
        assert len(r.details) == 2
        assert r.details[1].status == "error"

    def test_artifact_skip_no_url(self):
        r = build_receipt(
            summary="x",
            artifacts=[{"title": "no url"}, {"url": "https://x"}],
        )
        # 第一个被跳过
        assert r.artifacts is not None
        assert len(r.artifacts) == 1
