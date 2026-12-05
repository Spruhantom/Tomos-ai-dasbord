import pytest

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
    with pytest.raises(SkillValidationError):
        registry.create_draft(name="", description="desc", instructions="instructions", source_task="A valid source task.")
    with pytest.raises(SkillValidationError):
        registry.delete("missing")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", None),
        ("description", 42),
        ("instructions", "   "),
        ("source_task", None),
        ("source_task", "\\x00hidden control"),
        ("name", "x" * 81),
        ("description", "x" * 301),
        ("instructions", "x" * 6001),
        ("source_task", "x" * 12001),
    ],
)
def test_skill_draft_rejects_invalid_field_values(tmp_path, field, value):
    registry = SkillRegistry(str(tmp_path / "skills.sqlite3"))
    values = {
        "name": "Valid name",
        "description": "Valid description",
        "instructions": "Valid instructions",
        "source_task": "Valid source task",
    }
    values[field] = value

    with pytest.raises(SkillValidationError):
        registry.create_draft(**values)


def test_skill_draft_trims_text_and_allows_multiline_instructions(tmp_path):
    registry = SkillRegistry(str(tmp_path / "skills.sqlite3"))
    draft = registry.create_draft(
        name="  Research helper  ",
        description="  Organises research notes  ",
        instructions="  First step.\\nSecond step.  ",
        source_task="  Research this topic.  ",
    )

    assert draft["name"] == "Research helper"
    assert draft["description"] == "Organises research notes"
    assert draft["instructions"] == "First step.\\nSecond step."
    assert draft["source_task"] == "Research this topic."
