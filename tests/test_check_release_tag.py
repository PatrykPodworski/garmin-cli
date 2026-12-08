import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "check_release_tag.py"

CHANGELOG = """# Changelog

## [Unreleased]

## [1.2.0] - 2026-01-31

### Added

- `garmin stats view`.
"""


def run(tag: str, root: Path) -> tuple[int, str]:
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(SCRIPT), tag, str(root)],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode, result.stdout + result.stderr


def write(root: Path, version: str, changelog: str = CHANGELOG) -> Path:
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "garmin-cli"\nversion = "{version}"\n'
    )
    (root / "CHANGELOG.md").write_text(changelog)
    return root


def test_passes_when_tag_version_and_changelog_match(tmp_path: Path) -> None:
    assert run("v1.2.0", write(tmp_path, "1.2.0")) == (0, "")


@pytest.mark.parametrize("tag", ["v1.2.1", "1.2.0", "v1.2.0-rc1"])
def test_fails_when_tag_does_not_match_version(tmp_path: Path, tag: str) -> None:
    assert run(tag, write(tmp_path, "1.2.0")) == (
        1,
        f"check_release_tag: tag {tag} does not match pyproject.toml version "
        "1.2.0; expected v1.2.0\n",
    )


@pytest.mark.parametrize(
    "changelog",
    [
        "# Changelog\n\n## [Unreleased]\n\n- `garmin stats view`.\n",
        "# Changelog\n\n## [1.2.0]\n",
        "# Changelog\n\n## [1.2.0] - unreleased\n",
        "# Changelog\n\n## [1.2.00] - 2026-01-31\n",
        "# Changelog\n\nSee ## [1.2.0] - 2026-01-31\n",
    ],
)
def test_fails_when_changelog_has_no_dated_entry(
    tmp_path: Path, changelog: str
) -> None:
    assert run("v1.2.0", write(tmp_path, "1.2.0", changelog)) == (
        1,
        "check_release_tag: CHANGELOG.md has no '## [1.2.0] - YYYY-MM-DD' entry\n",
    )


def test_reports_both_errors(tmp_path: Path) -> None:
    assert run("v2.0.0", write(tmp_path, "1.3.0")) == (
        1,
        "check_release_tag: tag v2.0.0 does not match pyproject.toml version "
        "1.3.0; expected v1.3.0\n"
        "check_release_tag: CHANGELOG.md has no '## [1.3.0] - YYYY-MM-DD' entry\n",
    )
