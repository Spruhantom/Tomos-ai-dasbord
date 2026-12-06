import pytest

from app.coding_workspace import CodingError, CodingWorkspace


def test_rejects_non_github_repository_urls(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_DATA_DIR", str(tmp_path))
    manager = CodingWorkspace()
    for url in ("file:///tmp/project", "https://evil.example/owner/repo", "https://github.com/owner"):
        try:
            manager.connect(url)
        except CodingError:
            pass
        else:
            raise AssertionError(f"Unsafe repository URL was accepted: {url}")


def test_workspace_paths_cannot_escape_repository(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_DATA_DIR", str(tmp_path))
    manager = CodingWorkspace()
    workspace = manager.root / "sample"
    workspace.mkdir()
    (workspace / "README.md").write_text("hello")
    manager.items["sample"] = {"id": "sample", "name": "owner/repo", "url": "https://github.com/owner/repo"}
    assert manager.read("sample", "README.md")["content"] == "hello"
    for path in ("../outside", ".git/config", "/etc/passwd"):
        try:
            manager.read("sample", path)
        except CodingError:
            pass
        else:
            raise AssertionError(f"Unsafe path was accepted: {path}")


def test_generated_code_requires_explicit_approval(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_DATA_DIR", str(tmp_path))
    manager = CodingWorkspace()
    try:
        manager.apply_plan("missing-plan", False)
    except CodingError as exc:
        assert "approval" in str(exc).lower()
    else:
        raise AssertionError("Unapproved code application was accepted")


def test_project_commands_are_allowlisted(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_DATA_DIR", str(tmp_path))
    manager = CodingWorkspace()
    try:
        manager.run_check("unknown", "rm -rf /", True)
    except CodingError as exc:
        assert "supported" in str(exc).lower()
    else:
        raise AssertionError("Arbitrary shell command was accepted")


def test_branch_creation_requires_approval(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_DATA_DIR", str(tmp_path))
    manager = CodingWorkspace()
    try:
        manager.create_branch("unknown", "feature/test", False)
    except CodingError as exc:
        assert "approval" in str(exc).lower()
    else:
        raise AssertionError("Unapproved branch creation was accepted")


def test_approved_project_check_fails_closed_without_sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TOMOS_SANDBOX_ENABLED", "0")
    manager = CodingWorkspace()
    workspace = manager.root / "sample"
    workspace.mkdir()
    manager.items["sample"] = {"id": "sample", "name": "owner/repo", "url": "https://github.com/owner/repo"}
    try:
        manager.run_check("sample", "pytest", True)
    except CodingError as exc:
        assert "sandbox" in str(exc).lower() or "bubblewrap" in str(exc).lower()
    else:
        raise AssertionError("Approved check must not fall back to host execution")


def test_rea_execution_is_disabled_until_sandbox_integration(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_DATA_DIR", str(tmp_path))
    manager = CodingWorkspace()
    status = manager.rea_status()
    assert status["available"] is False
    assert status["execution_enabled"] is False
    try:
        manager.rea_analyze("unused", ".", "javascript", True)
    except CodingError as exc:
        assert "sandbox" in str(exc).lower()
    else:
        raise AssertionError("REA must remain disabled until sandboxed")


def test_plan_application_requires_per_file_selection_and_keeps_unapproved_edits(tmp_path, monkeypatch):
    monkeypatch.setenv("TOMOS_DATA_DIR", str(tmp_path))
    manager = CodingWorkspace()
    root = manager.root / "sample"
    root.mkdir()
    (root / "one.py").write_text("old one")
    (root / "two.py").write_text("old two")
    manager.items["sample"] = {"id": "sample", "name": "owner/repo", "url": "https://github.com/owner/repo"}
    manager.plans["plan-1"] = {
        "id": "plan-1", "workspace_id": "sample",
        "edits": [
            {"path": "one.py", "content": "new one", "is_new": False},
            {"path": "two.py", "content": "new two", "is_new": False},
        ],
    }

    result = manager.apply_plan("plan-1", True, ["one.py"])
    assert result["paths"] == ["one.py"]
    assert result["remaining_paths"] == ["two.py"]
    assert (root / "one.py").read_text() == "new one"
    assert (root / "two.py").read_text() == "old two"
    with pytest.raises(CodingError, match="not part"):
        manager.apply_plan("plan-1", True, ["../outside"])



def test_agent_outline_is_bounded_and_does_not_edit_workspace(tmp_path, monkeypatch):
    import asyncio
    import json

    monkeypatch.setenv("TOMOS_DATA_DIR", str(tmp_path))
    manager = CodingWorkspace()
    root = manager.root / "sample"
    root.mkdir()
    (root / "README.md").write_text("Existing project")
    manager.items["sample"] = {
        "id": "sample", "name": "owner/repo",
        "url": "https://github.com/owner/repo",
    }

    class OutlineProvider:
        async def chat_completion(self, **kwargs):
            return {"choices": [{"message": {"content": json.dumps({
                "summary": "Improve project safely",
                "steps": ["Inspect current behavior", "Implement a focused fix", "Add regression tests"],
            })}}]}

    outline = asyncio.run(manager.outline(
        "sample", "Improve the project safely", "ollama", "test-model",
        ["README.md"], OutlineProvider(),
    ))
    assert len(outline["steps"]) == 3
    assert (root / "README.md").read_text() == "Existing project"


def test_agent_outline_rejects_invalid_model_step_count(tmp_path, monkeypatch):
    import asyncio

    monkeypatch.setenv("TOMOS_DATA_DIR", str(tmp_path))
    manager = CodingWorkspace()
    root = manager.root / "sample"
    root.mkdir()
    (root / "README.md").write_text("Existing project")
    manager.items["sample"] = {
        "id": "sample", "name": "owner/repo",
        "url": "https://github.com/owner/repo",
    }

    class InvalidOutlineProvider:
        async def chat_completion(self, **kwargs):
            return {"choices": [{"message": {"content": '{"summary":"too short","steps":["Only one"]}'}}]}

    with pytest.raises(CodingError, match="invalid multi-step outline"):
        asyncio.run(manager.outline(
            "sample", "Improve the project safely", "ollama", "test-model",
            ["README.md"], InvalidOutlineProvider(),
        ))
