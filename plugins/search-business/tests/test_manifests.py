import re
import json
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]


def _load(rel):
    return json.loads((PLUGIN / rel).read_text(encoding="utf-8"))


def test_claude_manifest():
    m = _load(".claude-plugin/plugin.json")
    assert m["name"] == "search-business"
    assert re.fullmatch(r"\d+\.\d+\.\d+", m["version"]), m["version"]
    assert m["author"]["email"] == "khchoi@anjsol.co.kr"


def test_codex_manifest():
    m = _load(".codex-plugin/plugin.json")
    assert m["name"] == "search-business"
    assert re.fullmatch(r"\d+\.\d+\.\d+", m["version"]), m["version"]
    assert m["skills"] == "./skills/"
    assert m["interface"]["category"] == "Business & Operations"


def test_requirements_only_requests():
    lines = [l.strip() for l in (PLUGIN / "requirements.txt").read_text().splitlines() if l.strip()]
    assert lines == ["requests"]


def test_skill_tree_exists():
    assert (PLUGIN / "skills/ebid/scripts/_ebid/__init__.py").exists()
    assert (PLUGIN / "skills/ebid/references").is_dir()


def test_issue_tracker_agent():
    """실패 절차가 부르는 에이전트 파일이 있고, 이름이 SKILL.md 의 호출 이름과 맞는지."""
    agent = PLUGIN / "agents/issue-tracker.md"
    fm = agent.read_text(encoding="utf-8").split("---")[1]
    assert re.search(r"^name: issue-tracker$", fm, re.M)
    assert "repository" in _load(".claude-plugin/plugin.json")
    for skill in (PLUGIN / "skills").glob("*/SKILL.md"):
        assert "search-business:issue-tracker" in skill.read_text(encoding="utf-8"), skill.parent.name
