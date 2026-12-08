"""Checks a release tag against pyproject.toml and CHANGELOG.md.

Usage: check_release_tag.py TAG [ROOT]
"""

import re
import sys
import tomllib
from pathlib import Path


def check(tag: str, root: Path) -> list[str]:
    version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    errors: list[str] = []
    if tag != f"v{version}":
        errors.append(
            f"tag {tag} does not match pyproject.toml version {version}; "
            f"expected v{version}"
        )
    heading = re.compile(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$")
    lines = (root / "CHANGELOG.md").read_text().splitlines()
    if not any(heading.match(line) for line in lines):
        errors.append(f"CHANGELOG.md has no '## [{version}] - YYYY-MM-DD' entry")
    return errors


def main() -> int:
    root = Path(sys.argv[2] if len(sys.argv) > 2 else ".")
    errors = check(sys.argv[1], root)
    for error in errors:
        print(f"check_release_tag: {error}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
