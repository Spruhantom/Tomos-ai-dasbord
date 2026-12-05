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
