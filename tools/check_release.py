"""Fail closed on unexpected files in a release build. Does not connect to SAP."""

import sys
import tarfile
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "cli_anything/sap_gui/"
PAYLOAD = {PREFIX + name for name in (
    "__init__.py", "__main__.py", "README.md", "sap_gui_cli.py", "core/__init__.py",
    "core/export.py", "core/screen.py", "core/session.py", "core/table.py",
    "skills/SKILL.md", "utils/__init__.py", "utils/LICENSE-CLI-Anything.txt",
    "utils/repl_skin.py", "utils/sap_gui_backend.py",
)}
SOURCE = PAYLOAD | {
    "README.md", "LICENSE", "NOTICE", "CONTRIBUTING.md", "SECURITY.md", "CHANGELOG.md",
    "TEST.md", "SAP-GUI.md", "pyproject.toml", "setup.py", "setup.cfg", "MANIFEST.in",
    "tools/check_release.py", "poc/probe.py", "poc/test_probe.py", "poc/requirements.txt",
    "skills/cli-anything-sap-gui/SKILL.md", PREFIX + "tests/test_core.py",
    PREFIX + "tests/test_full_e2e.py", PREFIX + "tests/TEST.md", "PKG-INFO",
}


def require(condition, hint):
    if not condition:
        raise SystemExit(hint)


def verify(directory):
    wheels, sources = list(directory.glob("*.whl")), list(directory.glob("*.tar.gz"))
    require(len(wheels) == len(sources) == 1, "Use a clean build directory with one wheel and sdist.")
    canonical = (ROOT / "skills/cli-anything-sap-gui/SKILL.md").read_bytes()
    with ZipFile(wheels[0]) as wheel:
        metadata = wheels[0].name.split("-py3-")[0] + ".dist-info/"
        allowed = PAYLOAD | {metadata + item for item in (
            "WHEEL", "METADATA", "RECORD", "entry_points.txt", "top_level.txt",
            "licenses/LICENSE", "licenses/NOTICE",
        )}
        names = set(wheel.namelist())
        require(names == allowed and len(names) == len(wheel.namelist()),
                f"Review wheel contents: {names ^ allowed}")
        for name in PAYLOAD:
            require(wheel.read(name) == (ROOT / name).read_bytes(), f"Stale wheel file: {name}")
        require(wheel.read(PREFIX + "skills/SKILL.md") == canonical, "Skill copies differ.")
        require(b"License-Expression: Apache-2.0" in wheel.read(metadata + "METADATA").splitlines(),
                "Missing SPDX license.")
    with tarfile.open(sources[0]) as source:
        files = set()
        for member in source:
            if member.isdir():
                continue
            path = PurePosixPath(member.name)
            require(member.isfile() and path.parts[0] == sources[0].name.removesuffix(".tar.gz")
                    and ".." not in path.parts,
                    "Unexpected archive member.")
            name = "/".join(path.parts[1:])
            require(name not in files, f"Duplicate sdist file: {name}")
            files.add(name)
            if name in SOURCE - {"PKG-INFO", "setup.cfg"}:
                require(source.extractfile(member).read() == (ROOT / name).read_bytes(),
                        f"Stale sdist file: {name}")
        allowed = SOURCE | {"cli_anything_sap_gui.egg-info/" + item for item in (
            "PKG-INFO", "SOURCES.txt", "dependency_links.txt", "entry_points.txt",
            "requires.txt", "top_level.txt",
        )}
        require(SOURCE <= files <= allowed, f"Review sdist contents: {files - allowed}, {SOURCE - files}")
    print(f"Verified {len(PAYLOAD)} package files, matching skills, license and source manifest.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist")
