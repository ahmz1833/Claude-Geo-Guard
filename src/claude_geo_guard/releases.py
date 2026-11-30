"""Release lookup and installation for the installed guard command."""

import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = "mhbahmani/Claude-Geo-Guard"
CURL = [
    "curl",
    "-q",
    "--fail",
    "--silent",
    "--show-error",
    "--location",
    "--proto",
    "=https",
    "--proto-redir",
    "=https",
    "--connect-timeout",
    "10",
]
MAX_SOURCE = 16 * 1024 * 1024


def latest():
    raw = subprocess.check_output(
        [
            *CURL,
            "--max-time",
            "15",
            "--max-filesize",
            "1048576",
            f"https://api.github.com/repos/{REPO}/releases/latest",
        ]
    )
    release = json.loads(raw)
    tag = release.get("tag_name") if isinstance(release, dict) else None
    if not isinstance(tag, str) or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("invalid release tag from GitHub")
    return tag


def unpack(archive, work):
    total = 0
    with tarfile.open(archive, "r|gz") as source:
        for member in source:
            parts = member.name.split("/")[1:]
            if not (parts == ["run.py"] or parts[:2] == ["src", "claude_geo_guard"]):
                continue
            if not member.name.endswith(".py"):
                continue
            total += member.size
            if not member.isreg() or any(p in ("", ".", "..") for p in parts) or total > MAX_SOURCE:
                raise ValueError("invalid release archive")
            target = work.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(source.extractfile(member).read())
    for required in ("run.py", "src/claude_geo_guard/__init__.py", "src/claude_geo_guard/cli.py"):
        if not (work / required).is_file():
            raise ValueError("incomplete release archive")


def install(paths, tag, argv):
    with tempfile.TemporaryDirectory(prefix="claude-geo-guard-") as directory:
        work = Path(directory)
        archive = work / "source.tar.gz"
        print(f"Downloading Claude Geo Guard {tag}…", file=sys.stderr, flush=True)
        subprocess.run(
            [
                *CURL,
                "--max-time",
                "90",
                "--max-filesize",
                str(MAX_SOURCE),
                "--output",
                str(archive),
                f"https://codeload.github.com/{REPO}/tar.gz/refs/tags/{tag}",
            ],
            check=True,
        )
        try:
            unpack(archive, work)
        except (tarfile.TarError, EOFError) as error:
            raise ValueError("invalid release archive") from error
        env = dict(
            os.environ,
            HOME=str(paths.home),
            XDG_DATA_HOME=str(paths.data),
            XDG_CONFIG_HOME=str(paths.config),
            XDG_STATE_HOME=str(paths.state),
            XDG_RUNTIME_DIR=str(paths.runtime or ""),
        )
        return subprocess.call([sys.executable, "-IB", str(work / "run.py"), *argv], env=env)
