"""Plain-text terminal reports for manual checks and installation diagnostics."""

import os
import sys

from .timezone import launch_timezone_label


def country_colors():
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.getenv("TERM", "dumb") == "dumb":
        return None
    if os.getenv("COLORTERM", "").lower() in {"truecolor", "24bit"}:
        # Midtones readable on both black and white (#ce4444 and #00875f).
        return "38;2;206;68;68", "38;2;0;135;95"
    try:
        import curses
    except ImportError:
        return None
    try:
        curses.setupterm(fd=sys.stdout.fileno())
        if curses.tigetnum("colors") >= 8:
            return "31", "32"
    except (curses.error, OSError):
        pass
    return None


def connection(verdict, *, colors=None, preferences=None):
    title = "Connection check passed" if verdict["allowed"] else "Connection check failed"
    lines = [title, f"  {verdict['reason']}"]
    if verdict["allowed_country"]:
        lines.append(f"  Allowed country: {verdict['allowed_country']}")
    if preferences is not None:
        lines.append(f"  Timezone for new launches: {launch_timezone_label(preferences)}")
    if verdict["allowed_ips"]:
        lines.append("  Allowed IPs: " + ", ".join(verdict["allowed_ips"]))

    rows = []
    for provider, observations in sorted(verdict["observations"].items()):
        for family, result in sorted(observations.items()):
            rows.append((provider, f"IPv{family}", result["country"], result["ip"]))
    if rows:
        rows.insert(0, ("Destination", "Route", "Country", "Public IP"))
        widths = [max(map(len, column)) for column in zip(*rows)]
        lines.append("")
        for index, row in enumerate(rows):
            line = "  ".join(v.ljust(w) for v, w in zip(row, widths)).rstrip()
            if index and colors and verdict["allowed_country"]:
                mismatch, match = colors
                color = match if row[2] == verdict["allowed_country"] else mismatch
                line = f"\033[{color}m{line}\033[0m"
            lines.append("  " + line)
    for family, error in sorted(verdict["errors"].items()):
        details = " · ".join(
            val for val in (verdict["countries"].get(family), verdict["ips"].get(family)) if val
        )
        lines.append(f"  IPv{family} error: {error}" + (f" ({details})" if details else ""))
    return "\n".join(lines)


def doctor(report):
    healthy = report["healthy_configuration"] and report["country_verification"]["allowed"]
    lines = ["Claude Geo Guard doctor — " + ("healthy" if healthy else "needs attention")]
    if report["issues"]:
        lines.extend(["", "Issues", *("  - " + issue for issue in report["issues"])])
    if report.get("notes"):
        lines.extend(["", "Notes", *("  - " + note for note in report["notes"])])
    settings = report.get("configuration", {})
    protection = "Unknown"
    if "enabled" in settings:
        protection = "Enabled" if settings["enabled"] else "Disabled"
    lines.extend(
        [
            "",
            connection(report["country_verification"], preferences=report.get("configuration")),
            "",
            "Installation",
            "  Installed: " + ("Yes" if report["installed"] else "No"),
            f"  Protection: {protection}",
            f"  Config: {report['config_file']}",
            "  CLI wrapper on PATH: " + ("Yes" if report["path_wrapper_effective"] else "No"),
            "  Hooks registered: " + ("Yes" if report.get("hooks_registered") else "No"),
            "  Desktop monitor: " + ("Active" if report["monitor_active"] else "Inactive"),
        ]
    )
    if probe := report.get("timezone_probe"):
        tz = "system default (TZ unset)" if probe["TZ"] is None else f"TZ={ascii(probe['TZ'])}"
        lines.append(f"  Timezone launch probe: {tz} · {probe['local_time']}")
    if report.get("original_cli"):
        lines.append(f"  Claude Code: {report['claude_code_version']} ({report['original_cli']})")
    if report.get("guarded_application"):
        lines.append(f"  Desktop launcher: {report['guarded_application']}")
    for launcher in report["desktop_launcher_guards"]:
        lines.append(f"  Desktop launcher: {launcher['id']} ({launcher['configuration']})")
    for update in report.get("accepted_updates", []):
        lines.append(f"  Accepted Claude update: {update}")
    return "\n".join(lines)
