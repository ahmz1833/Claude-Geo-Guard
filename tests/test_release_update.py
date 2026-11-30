import os
import subprocess
import sys
import tarfile
from dataclasses import replace
from pathlib import Path

import pytest

from claude_geo_guard import __version__, cli, install_prompts, releases
from conftest import script


@pytest.mark.parametrize("answer,updated", [("", True), ("no", False)])
def test_update_is_first_question(environment, monkeypatch, answer, updated, capsys):
    paths = replace(environment["paths"], installed=True)
    monkeypatch.setattr(cli.Paths, "current", lambda: paths)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(releases, "latest", lambda: "v99.0.0")
    prompts = []

    def respond(prompt):
        prompts.append(prompt)
        return answer

    monkeypatch.setattr("builtins.input", respond)
    monkeypatch.setattr(releases, "install", lambda paths, tag, args: 0)

    def preferences(*args):
        raise ValueError("reached local setup")

    monkeypatch.setattr(install_prompts, "preferences", preferences)
    assert cli.main(["install"]) == (0 if updated else 2)
    assert prompts == ["Update Claude Geo Guard to v99.0.0? [yes]: "]
    output = capsys.readouterr().err
    assert f"installed v{__version__}, install version v99.0.0" in output
    assert ("reached local setup" in output) == (not updated)


@pytest.mark.parametrize("mode", ["--dry-run", "--yes"])
def test_installed_command_uses_selected_archive(environment, tmp_path, mode):
    paths = environment["paths"]
    assert cli.main(["install", "--yes", "--skip-desktop"]) == 0
    root = Path(__file__).resolve().parents[1]
    archive = tmp_path / "release.tgz"
    source = tmp_path / "__init__.py"
    source.write_text('__version__ = "99.0.0"\n')
    with tarfile.open(archive, "w:gz") as package:
        package.add(root / "run.py", "release/run.py")
        for file in (root / "src").rglob("*.py"):
            package.add(
                source if file == root / "src/claude_geo_guard/__init__.py" else file,
                "release/" + str(file.relative_to(root)),
            )
    script(
        environment["bins"] / "curl",
        f"""
import shutil, sys
if sys.argv[-1].endswith("/releases/latest"):
    print('{{"tag_name":"v99.0.0"}}')
else:
    assert sys.argv[-1].endswith("/refs/tags/v99.0.0")
    shutil.copyfile({str(archive)!r}, sys.argv[sys.argv.index("--output") + 1])
""",
    )
    guard = paths.bin / "claude-geo-guard"
    result = subprocess.run(
        [guard, "install", mode, "--skip-desktop", "--country", "FR"],
        env=dict(os.environ, XDG_DATA_HOME=str(tmp_path / "elsewhere")),
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    version = subprocess.check_output([guard, "version"], text=True).strip()
    assert version == (__version__ if mode == "--dry-run" else "99.0.0")
    assert not (tmp_path / "elsewhere").exists()
