"""Tests for README.md: every link and picture that points into the repo leads to a file that exists, and the top of
the file has the live link and the English summary."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")

# Links in Markdown, [text](target) or ![text](target), and pictures in HTML, <img src="target">.
TARGETS = re.findall(r"\]\(([^)\s]+)\)", README) + re.findall(r'<img src="([^"]+)"', README)


def local(target: str) -> bool:
    """A link into the repo, not to a website or to a place on the same page."""
    return not target.startswith(("http://", "https://", "#"))


def test_links_and_pictures_lead_to_files_in_the_repo():
    """Every link and picture of the README that points into the repo has its file (so none is broken on GitHub)."""
    files = [target for target in TARGETS if local(target)]
    assert files, "the README has no links into the repo"
    missing = [target for target in files if not (ROOT / target).is_file()]
    assert missing == []


def test_the_pictures_of_the_readme():
    """The three screenshots are in docs/images, each small enough for the repo (under 300 KB)."""
    pictures = [target for target in TARGETS if target.startswith("docs/images/")]
    assert sorted(pictures) == ["docs/images/card-phone.png", "docs/images/card.png", "docs/images/question.png"]
    for picture in pictures:
        assert (ROOT / picture).stat().st_size < 300_000, picture


def test_top_of_the_readme():
    """The top of the README: the live link, and the English summary (Bagrut and external grammar exams), without
    the old words about LangGraph and RAG, which the project does not use."""
    top = README.split("## ")[0]
    assert "[https://shoresh-hebrew.onrender.com](https://shoresh-hebrew.onrender.com)" in top
    assert "Bagrut exam in Hebrew language and for external grammar exams" in top
    assert "LangGraph" not in README and "RAG" not in README


def test_the_copy_of_the_spec_says_it_is_a_copy():
    """docs/spec.md is a copy of the spec from Claude Docs, and says so at its top."""
    spec = (ROOT / "docs" / "spec.md").read_text(encoding="utf-8")
    assert spec.startswith("# Shoresh – אפיון פרויקט")
    assert "**עותק בריפו.**" in spec.split("## ")[0]
