"""Compare a newly built sdist to declared source files; no archive extraction."""
from pathlib import Path
import sys
import tarfile


def declared_paths():
    entries = set()
    for line in Path("MANIFEST.in").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        words = line.split()
        if len(words) != 2 or words[0] != "include":
            raise ValueError("expected literal MANIFEST.in include entries")
        path = words[1]
        if path in entries or not Path(path).is_file():
            raise ValueError("duplicate or missing declared source file")
        entries.add(path)
    return entries


def check(directory):
    declared = declared_paths()
    source_docs = {path.as_posix() for path in Path("docs").rglob("*") if path.is_file()}
    declared_docs = {path for path in declared if path.startswith("docs/")}
    if source_docs != declared_docs:
        raise ValueError("source documentation and manifest differ")
    archives = list(Path(directory).glob("*.tar.gz"))
    if len(archives) != 1:
        raise ValueError("expected one newly built source archive")
    name = archives[0].name.removesuffix(".tar.gz")
    source_tests = {p.as_posix() for p in Path("tests").glob("test_*.py")}
    if not source_tests:
        raise ValueError("missing first-party test modules")
    required = (declared | {p.as_posix() for p in Path("src/harness").glob("*.py")}
                | source_tests
                | {"README.md", "LICENSE", "MANIFEST.in", "pyproject.toml"})
    if not required or not all(Path(p).is_file() for p in required):
        raise ValueError("missing required local source files")
    with tarfile.open(archives[0], "r:gz") as archive:
        files = {}
        for item in archive.getmembers():
            if item.name == name and item.isdir():
                continue
            if not item.name.startswith(name + "/"):
                raise ValueError("unexpected source archive root")
            path = item.name[len(name) + 1:]
            if not path or path.startswith("/") or any(p in ("", ".", "..") for p in path.split("/")):
                raise ValueError("unsafe source archive path")
            if item.isdir():
                continue
            if not item.isfile() or path in files:
                raise ValueError("non-file or duplicate source archive member")
            files[path] = item
        if not required <= files.keys():
            raise ValueError(f"missing declared archive paths: {sorted(required - files.keys())}")
        for path in sorted(required):
            if archive.extractfile(files[path]).read() != Path(path).read_bytes():
                raise ValueError(f"source archive bytes differ from checkout: {path}")
        for prefix in ("docs/", "examples/", "bench/smoke/", "src/harness/", "tests/"):
            expected = {p for p in required if p.startswith(prefix)}
            included = {p for p in files if p.startswith(prefix)}
            if included != expected:
                raise ValueError(f"undeclared or missing archive entries under {prefix}")
    print(f"Source archive composition matches {len(required)} declared source files")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: check-sdist.py SOURCE_ARCHIVE_DIRECTORY")
    check(sys.argv[1])
