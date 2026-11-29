import os
import platform
import shutil


def command_packages(distro_id):
    return {
        "curl": "curl",
        "ip": "iproute" if distro_id == "fedora" else "iproute2",
        "systemctl": "systemd",
        "desktop-file-validate": "desktop-file-utils",
    }


def preflight(*, skip_desktop, desktop_app):
    if desktop_app:
        raise ValueError("--desktop-app requires macOS Desktop support")
    distro = platform.freedesktop_os_release()
    distro_id = distro.get("ID")
    major = distro.get("VERSION_ID", "").split(".")[0]
    minimum = {"ubuntu": 22, "debian": 12, "fedora": 44}
    if distro_id not in minimum or not major.isdecimal() or int(major) < minimum[distro_id]:
        raise ValueError("supported distributions: Ubuntu 22.04+, Debian 12+, and Fedora 44+")
    if not hasattr(os, "pidfd_open"):
        raise ValueError("Python pidfd support is required")
    packages = command_packages(distro_id)
    for name in ("curl", "ip"):
        if not shutil.which(name):
            raise ValueError(f"missing {name}. Install {packages[name]}.")
