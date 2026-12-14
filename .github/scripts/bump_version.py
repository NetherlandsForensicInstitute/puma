"""
Starts the next minor version after a release: sets it in puma/version.py and adds it at the top of RELEASE_NOTES.
Used by the publish workflow, which commits the result to main.

Usage: python .github/scripts/bump_version.py <released version>
"""
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def next_minor_version(version: str) -> str:
    """
    Get the next minor version of a semantic version, e.g. 7.1.2 becomes 7.2.0.
    :param version: The version to bump.
    :return: The next minor version.
    """
    major, minor, _ = version.split('.')
    return f'{major}.{int(minor) + 1}.0'


def bump_version(released_version: str, root: Path = PROJECT_ROOT) -> str | None:
    """
    Start the next minor version in puma/version.py and RELEASE_NOTES, if the code still has the released version.
    :param released_version: The version that was just released.
    :param root: The root of the project.
    :return: The new version, or None when the code already has a different version.
    """
    version_file = root / 'puma' / 'version.py'
    version_code = version_file.read_text()
    current_version = re.search(r'version = "(.+)"', version_code).group(1)
    if current_version != released_version:
        return None
    new_version = next_minor_version(released_version)
    version_file.write_text(version_code.replace(f'"{current_version}"', f'"{new_version}"'))
    release_notes = root / 'RELEASE_NOTES'
    header = f'Version {new_version}'
    release_notes.write_text(f'{header}\n{"-" * len(header)}\n\n{release_notes.read_text()}')
    return new_version


if __name__ == '__main__':
    bumped_version = bump_version(sys.argv[1])
    if bumped_version:
        print(bumped_version)
