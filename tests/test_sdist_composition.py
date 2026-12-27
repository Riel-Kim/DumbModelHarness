"""Check ordinary first-party test membership and bytes in an sdist."""
from contextlib import chdir, redirect_stdout
import importlib.util
import io
from pathlib import Path
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class SdistCompositionTests(unittest.TestCase):
    def test_first_party_test_roster_and_bytes(self):
        spec = importlib.util.spec_from_file_location(
            "sdist_composition_checker", ROOT / ".github" / "check-sdist.py")
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        checker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(checker)

        common = {
            "README.md": b"Ordinary source fixture\n",
            "LICENSE": b"Self-authored fixture only\n",
            "MANIFEST.in": b"include docs/readme.md\n",
            "pyproject.toml": b'[project]\nname = "demo"\nversion = "0.1.0"\n',
            "docs/readme.md": b"Benign fixture documentation\n",
            "src/harness/example.py": b"# Inert fixture module\n",
        }
        tests = {
            "tests/test_alpha.py": b"# Inert alpha test\n",
            "tests/test_beta.py": b"# Inert beta test\n",
        }
        cases = (
            ("complete", None),
            ("omitted", "missing declared archive paths: ['tests/test_beta.py']"),
            ("altered", "source archive bytes differ from checkout: tests/test_beta.py"),
            ("stale", "undeclared or missing archive entries under tests/"),
            ("empty_local_roster", "missing first-party test modules"),
        )
        for case, error in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                checkout = root / "checkout"
                output = root / "dist"
                output.mkdir()
                local = dict(common)
                if case != "empty_local_roster":
                    local.update(tests)
                archive = dict(local)
                if case == "omitted":
                    del archive["tests/test_beta.py"]
                elif case == "altered":
                    archive["tests/test_beta.py"] = b"# Harmless alternate comment\n"
                elif case == "stale":
                    archive["tests/test_old.py"] = b"# Ordinary stale module\n"
                for path, data in local.items():
                    target = checkout / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)
                with tarfile.open(output / "demo-0.1.0.tar.gz", "w:gz") as tar:
                    for path, data in sorted(archive.items()):
                        member = tarfile.TarInfo("demo-0.1.0/" + path)
                        member.size = len(data)
                        tar.addfile(member, io.BytesIO(data))
                captured = io.StringIO()
                with chdir(checkout), redirect_stdout(captured):
                    if error is None:
                        checker.check(output)
                        self.assertEqual(
                            captured.getvalue(),
                            "Source archive composition matches 8 declared source files\n")
                    else:
                        with self.assertRaises(ValueError) as exc:
                            checker.check(output)
                        self.assertEqual(str(exc.exception), error)
                        self.assertEqual(captured.getvalue(), "")
                self.assertEqual(
                    {path: (checkout / path).read_bytes() for path in local}, local)
