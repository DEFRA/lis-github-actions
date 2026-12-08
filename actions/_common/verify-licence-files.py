"""Checks every npm package in artifacts/npm has a LICENCE or LICENSE file at its root, and holds every tracked
repository-root file whose name starts LICENCE, LICENSE, NOTICE or COPYING.

Run from the repository checkout the package was packed from.
"""
import re
import subprocess
import sys
import tarfile
from pathlib import Path

PACKAGES = 'artifacts/npm'
ROOT_LICENCE = re.compile(r'^licen[cs]e(\.[^/]+)?$', re.IGNORECASE)
LICENCE_FILE = re.compile(r'^(licen[cs]e|notice|copying)', re.IGNORECASE)


def packed_root_files(package: Path) -> set[str]:
    with tarfile.open(package) as tarball:
        return {
            member.name.removeprefix('package/')
            for member in tarball.getmembers()
            if member.isfile() and member.name.startswith('package/') and member.name.count('/') == 1
        }


def tracked_licence_files() -> list[str]:
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], text=True).split('\0')
    return sorted(name for name in tracked if name and '/' not in name and LICENCE_FILE.match(name))


def main() -> int:
    packages = sorted(Path(PACKAGES).glob('*.tgz'))
    if not packages:
        print(f'No npm package found in {PACKAGES}.', file=sys.stderr)
        return 1

    tracked = tracked_licence_files()
    errors = []
    found_by_package = {}
    for package in packages:
        name = package.name
        packed = packed_root_files(package)
        if not any(ROOT_LICENCE.match(file) for file in packed):
            errors.append(f'{name} has no LICENCE or LICENSE file at its root. '
                          'Add the licence file to the repository root.')
        missing = [file for file in tracked if file not in packed]
        if missing:
            errors.append(f'{name} is missing {", ".join(missing)}, tracked at the repository root. '
                          'Add each one to "files" in package.json.')
        found_by_package[name] = sorted(file for file in packed if LICENCE_FILE.match(file))

    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1

    for name, found in found_by_package.items():
        print(f'{name} contains {", ".join(found)}.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
