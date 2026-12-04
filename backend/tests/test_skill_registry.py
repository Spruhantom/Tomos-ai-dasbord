from app.skill_registry import SkillRegistry, SkillValidationError


def test_skill_draft_requires_approval_and_persists(tmp_path):
    database = tmp_path / "skills.sqlite3"
    registry = SkillRegistry(str(database))
    draft = registry.create_draft(
        name="Research helper",
        description="Organises research notes",
        instructions="Summarise sources and distinguish facts from assumptions.",
        source_task="I need help researching and organising source notes.",
    )

    assert draft["status"] == "pending"
    assert registry.get_active(draft["id"]) is None
    assert "Research helper" not in registry.instructions_for([draft["id"]])

    restarted = SkillRegistry(str(database))
    approved = restarted.approve(draft["id"])
    assert approved["status"] == "active"
    assert "Summarise sources" in restarted.instructions_for([draft["id"]])


def test_skill_validation_and_missing_delete(tmp_path):
    registry = SkillRegistry(str(tmp_path / "skills.sqlite3"))
    try:
        registry.create_draft(name="", description="desc", instructions="instructions", source_task="A valid source task.")
        assert False, "Expected invalid skill name to be rejected"
    except SkillValidationError:
        pass

    try:
        registry.delete("missing")
        assert False, "Expected missing skill deletion to fail"
    except SkillValidationError:
        pass
