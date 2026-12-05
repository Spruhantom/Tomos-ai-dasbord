from app.memory_store import MemoryStore


def test_memory_crud_and_search(tmp_path):
    store = MemoryStore(str(tmp_path / "vault.sqlite3"))
    saved = store.save({
        "title": "Project preference",
        "content": "TomOS should use a local-first architecture.",
        "category": "Projects",
        "tags": ["tomos", "architecture"],
        "source": "Conversation 12",
    })
    assert saved["id"]
    assert saved["tags"] == ["tomos", "architecture"]
    assert store.search("local-first")[0]["id"] == saved["id"]

    updated = store.save({**saved, "title": "Updated preference", "tags": ["tomos"]})
    assert updated["title"] == "Updated preference"
    assert store.get(saved["id"])["title"] == "Updated preference"
    assert store.delete(saved["id"]) is True
    assert store.get(saved["id"]) is None


def test_search_requires_all_terms_and_respects_category(tmp_path):
    store = MemoryStore(str(tmp_path / "vault.sqlite3"))
    store.save({"title": "AI project", "content": "Offline voice assistant", "category": "Projects"})
    store.save({"title": "Shopping", "content": "Buy a microphone", "category": "Personal"})
    assert len(store.search("offline voice")) == 1
    assert store.list(category="Personal")[0]["title"] == "Shopping"
