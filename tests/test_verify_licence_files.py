"""Tests for actions/_common/verify-licence-files.py."""
import contextlib
import importlib.util
import io
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / 'actions' / '_common' / 'verify-licence-files.py'
spec = importlib.util.spec_from_file_location('verify_licence_files', SCRIPT)
verify_licence_files = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify_licence_files)

NO_ROOT_LICENCE = ('pkg-1.0.0.tgz has no LICENCE or LICENSE file at its root. '
                   'Add the licence file to the repository root.')


def missing_message(missing, name='pkg-1.0.0.tgz'):
    return (f'{name} is missing {missing}, tracked at the repository root. '
            'Add each one to "files" in package.json.')


class VerifyLicenceFilesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.repo, check=True)
        (self.repo / 'artifacts' / 'npm').mkdir(parents=True)
        previous = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, previous)

    def repo_files(self, tracked=(), untracked=()):
        for name in [*tracked, *untracked]:
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('licence text', encoding='utf-8')
        if tracked:
            subprocess.run(['git', 'add', *tracked], cwd=self.repo, check=True)

    def package(self, members, name='pkg-1.0.0.tgz'):
        with tarfile.open(self.repo / 'artifacts' / 'npm' / name, 'w:gz') as tarball:
            for member in members:
                content = b'content'
                info = tarfile.TarInfo(f'package/{member}')
                info.size = len(content)
                tarball.addfile(info, io.BytesIO(content))

    def run_main(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = verify_licence_files.main()
        return code, stdout.getvalue().splitlines(), stderr.getvalue().splitlines()

    def test_passes_when_tarball_has_root_licence(self):
        self.repo_files(tracked=['LICENCE'])
        self.package(['package.json', 'LICENCE'])

        self.assertEqual(self.run_main(), (0, ['pkg-1.0.0.tgz contains LICENCE.'], []))

    def test_passes_for_license_spelling_with_extension(self):
        self.repo_files(tracked=['LICENSE.md'])
        self.package(['package.json', 'LICENSE.md'])

        self.assertEqual(self.run_main(), (0, ['pkg-1.0.0.tgz contains LICENSE.md.'], []))

    def test_passes_for_lower_case_licence_name(self):
        self.repo_files(tracked=['license.md'])
        self.package(['package.json', 'license.md'])

        self.assertEqual(self.run_main(), (0, ['pkg-1.0.0.tgz contains license.md.'], []))

    def test_fails_when_tracked_mixed_case_notice_is_not_packed(self):
        self.repo_files(tracked=['LICENCE', 'Notice.txt'])
        self.package(['package.json', 'LICENCE'])

        self.assertEqual(self.run_main(), (1, [], [missing_message('Notice.txt')]))

    def test_passes_when_tracked_third_party_licence_is_packed(self):
        self.repo_files(tracked=['LICENCE', 'LICENCE-moj-frontend.txt'])
        self.package(['package.json', 'LICENCE', 'LICENCE-moj-frontend.txt'])

        self.assertEqual(self.run_main(),
                         (0, ['pkg-1.0.0.tgz contains LICENCE, LICENCE-moj-frontend.txt.'], []))

    def test_fails_when_no_package_was_packed(self):
        self.assertEqual(self.run_main(), (1, [], ['No npm package found in artifacts/npm.']))

    def test_fails_when_tarball_has_no_root_licence(self):
        self.package(['package.json'])

        self.assertEqual(self.run_main(), (1, [], [NO_ROOT_LICENCE]))

    def test_fails_when_licence_is_only_in_a_subfolder(self):
        self.package(['package.json', 'src/LICENCE'])

        self.assertEqual(self.run_main(), (1, [], [NO_ROOT_LICENCE]))

    def test_third_party_licence_alone_does_not_count_as_the_root_licence(self):
        self.repo_files(tracked=['LICENCE-moj-frontend.txt'])
        self.package(['package.json', 'LICENCE-moj-frontend.txt'])

        self.assertEqual(self.run_main(), (1, [], [NO_ROOT_LICENCE]))

    def test_fails_when_tracked_third_party_licence_is_not_packed(self):
        self.repo_files(tracked=['LICENCE', 'LICENCE-moj-frontend.txt'])
        self.package(['package.json', 'LICENCE'])

        self.assertEqual(self.run_main(), (1, [], [missing_message('LICENCE-moj-frontend.txt')]))

    def test_fails_when_tracked_notice_and_copying_are_not_packed(self):
        self.repo_files(tracked=['LICENCE', 'NOTICE', 'COPYING.txt'])
        self.package(['package.json', 'LICENCE'])

        self.assertEqual(self.run_main(), (1, [], [missing_message('COPYING.txt, NOTICE')]))

    def test_ignores_untracked_root_files(self):
        self.repo_files(tracked=['LICENCE'], untracked=['NOTICE'])
        self.package(['package.json', 'LICENCE'])

        self.assertEqual(self.run_main(), (0, ['pkg-1.0.0.tgz contains LICENCE.'], []))

    def test_ignores_tracked_files_in_subfolders(self):
        self.repo_files(tracked=['LICENCE', 'docs/LICENCE-other.txt'])
        self.package(['package.json', 'LICENCE'])

        self.assertEqual(self.run_main(), (0, ['pkg-1.0.0.tgz contains LICENCE.'], []))

    def test_reports_both_failures_together(self):
        self.repo_files(tracked=['NOTICE'])
        self.package(['package.json'])

        self.assertEqual(self.run_main(), (1, [], [NO_ROOT_LICENCE, missing_message('NOTICE')]))

    def test_checks_every_package(self):
        self.repo_files(tracked=['LICENCE'])
        self.package(['package.json', 'LICENCE'], name='pkg-a-1.0.0.tgz')
        self.package(['package.json'], name='pkg-b-1.0.0.tgz')

        code, stdout, stderr = self.run_main()

        self.assertEqual(code, 1)
        self.assertEqual(stdout, [])
        self.assertEqual(stderr, [
            'pkg-b-1.0.0.tgz has no LICENCE or LICENSE file at its root. '
            'Add the licence file to the repository root.',
            missing_message('LICENCE', name='pkg-b-1.0.0.tgz'),
        ])


if __name__ == '__main__':
    unittest.main()
