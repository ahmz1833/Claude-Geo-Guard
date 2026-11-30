"""Optional TZ environment override for newly launched Claude processes."""

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def normalize_timezone(value):
    if value is None or value == "inherit":
        return None
    if not isinstance(value, str):
        raise ValueError("timezone must be an IANA name, e.g. Europe/London, or inherit")
    value = value.strip()
    if (
        not value.isascii()
        or not value.isprintable()
        or value in {"localtime", "posixrules"}
        or value.startswith(("posix/", "right/"))
    ):
        raise ValueError("timezone must be an IANA name, e.g. Europe/London, or inherit")
    try:
        ZoneInfo.no_cache(value)
        # Claude's native runtime also needs the OS database, not just Python's fallback data.
        if not (Path("/usr/share/zoneinfo") / value).is_file():
            raise ZoneInfoNotFoundError(value)
    except (ValueError, OSError, ZoneInfoNotFoundError) as error:
        raise ValueError(
            "unknown or unavailable timezone; use an IANA name and install tzdata"
        ) from error
    return value


def load_timezone(paths):
    from .config import load

    return load(paths)["timezone"]


def country_timezone(country):
    try:
        table = Path("/usr/share/zoneinfo/zone.tab").read_text(encoding="utf-8")
    except OSError as error:
        raise ValueError(
            "Country timezone table unavailable; install tzdata or set an explicit timezone"
        ) from error
    for line in table.splitlines():
        fields = line.split("\t")
        if len(fields) >= 3 and fields[0] == country:
            zone = normalize_timezone(fields[2])
            if zone is not None:
                return zone
            break
    raise ValueError(f"No timezone listed for {country}; use set-timezone with an IANA zone")


def effective_timezone(preferences):
    if not preferences["enabled"]:
        return None
    return preferences["timezone"] or country_timezone(preferences["allowed_country"])


def launch_environment(paths, *, preferences=None):
    if preferences is None:
        from .config import load

        preferences = load(paths)
    environment = os.environ.copy()
    timezone = effective_timezone(preferences)
    if timezone is not None:
        environment["TZ"] = timezone
        # Do not let an inherited alternate database reinterpret the selected name.
        environment.pop("TZDIR", None)
    return environment


def launch_timezone_label(preferences):
    if not preferences["enabled"]:
        return "Override inactive (guard disabled)"
    try:
        zone = effective_timezone(preferences)
    except ValueError as error:
        return str(error)
    local = datetime.now(ZoneInfo(zone))
    offset = local.strftime("%z")
    label = f"{zone} (UTC{offset[:3]}:{offset[3:]})"
    return label + " (inherited from allowed country)" if preferences["timezone"] is None else label


def probe_timezone(paths, preferences):
    """Observe the native local clock in the environment prepared for a new launch."""
    env = launch_environment(paths, preferences=preferences)
    output = subprocess.check_output(
        [
            sys.executable,
            "-IB",
            "-c",
            "import json, os\n"
            "from datetime import datetime\n"
            "local = datetime.now().astimezone().isoformat(timespec='seconds')\n"
            "print(json.dumps([os.getenv('TZ'), local]))",
        ],
        env=env,
        text=True,
        timeout=5,
    )
    tz, local_time = json.loads(output)
    observed = datetime.fromisoformat(local_time)
    override = env.get("TZ") if preferences["enabled"] else None
    if tz != (override or os.environ.get("TZ")):
        raise ValueError("child received an unexpected TZ")
    if override:
        expected = observed.astimezone(ZoneInfo(override))
        if observed.utcoffset() != expected.utcoffset():
            raise ValueError(f"child clock offset differs from {override}")
    return {"TZ": tz, "local_time": local_time}
