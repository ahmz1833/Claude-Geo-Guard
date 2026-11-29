import json
from unittest.mock import Mock

import pytest

from claude_geo_guard import cli, installer


def test_no_command_prints_guide_without_probing(monkeypatch, capsys):
    probe = Mock(side_effect=AssertionError("help must not probe the system"))
    monkeypatch.setattr(cli, "backend", probe)
    assert cli.main([]) == 0
    output = capsys.readouterr()
    assert "claude-geo-guard logs -f" in output.out
    assert "bootstrap.py" not in output.out
    assert not output.err


def test_logs_filters_and_exit_status(monkeypatch):
    monkeypatch.setattr(cli.sys, "platform", "linux")
    run = Mock(return_value=Mock(returncode=7))
    monkeypatch.setattr(cli.subprocess, "run", run)
    assert cli.main(["logs", "-f", "-n", "0", "--since", "10 minutes ago", "--json"]) == 7
    assert run.call_args.args[0] == [
        "journalctl",
        "--user",
        "--unit=claude-geo-guard.service",
        "--lines=0",
        "--output=json",
        "--follow",
        "--since",
        "10 minutes ago",
        "--no-pager",
    ]


def test_logs_interrupt_is_success(monkeypatch):
    monkeypatch.setattr(cli.sys, "platform", "linux")
    monkeypatch.setattr(cli.subprocess, "run", Mock(side_effect=KeyboardInterrupt))
    assert cli.main(["logs", "-f"]) == 0


@pytest.mark.parametrize("value", ["-1", "oops"])
def test_invalid_log_count_is_rejected(value, capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["logs", "-n", value])
    assert error.value.code == 2
    assert "claude-geo-guard logs" in capsys.readouterr().err


def test_logs_missing_journalctl_is_readable(monkeypatch, capsys):
    monkeypatch.setattr(cli.sys, "platform", "linux")
    monkeypatch.setattr(cli.subprocess, "run", Mock(side_effect=FileNotFoundError("journalctl")))
    assert cli.main(["logs"]) == 2
    assert "journalctl" in capsys.readouterr().err


@pytest.mark.parametrize(
    "distro_id,version,missing,issue,note",
    [
        (
            "fedora",
            "44",
            "desktop-file-validate",
            None,
            "Optional tool desktop-file-validate is missing. "
            "Install desktop-file-utils to validate desktop entries.",
        ),
        (
            "fedora",
            "44",
            "systemctl",
            None,
            "Optional tool systemctl is missing. Install systemd to enable Desktop monitoring.",
        ),
        ("fedora", "44", "ip", "Missing ip. Install iproute.", None),
        ("debian", "12", "ip", "Missing ip. Install iproute2.", None),
    ],
)
def test_doctor_cli_only_package_advice(
    environment, monkeypatch, capsys, distro_id, version, missing, issue, note
):
    paths = environment["paths"]
    tools = environment["bins"]
    monkeypatch.setattr(
        "platform.freedesktop_os_release", lambda: {"ID": distro_id, "VERSION_ID": version}
    )
    environment["entry"].unlink()
    installer.install(paths, installer.preflight(paths, skip_desktop=True))
    monkeypatch.setenv("PATH", f"{paths.bin}:{tools}")
    if missing != "desktop-file-validate":
        (tools / "desktop-file-validate").symlink_to("/bin/true")
        (tools / missing).unlink()

    assert cli.main(["doctor", "--json"]) == (2 if issue else 0)
    result = json.loads(capsys.readouterr().out)
    assert result["healthy_configuration"] is (issue is None)
    assert result["issues"] == ([issue] if issue else [])
    assert result["notes"] == ([note] if note else [])
