"""Build KissKaSakenDOl.exe.

A Mac cannot make a Windows .exe. Copy this folder to a Windows PC, then:

    py -3 -m pip install pyinstaller
    py -3 build_exe.py

dist\\KissKaSakenDOl.exe is the app. dist\\data\\config.json is the saved
Connections, copied next to the exe so the keys travel with it. Send both.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def copy_initial_data() -> None:
    source = ROOT / "data" / "config.json"
    target = ROOT / "dist" / "data"
    target.mkdir(parents=True, exist_ok=True)
    if source.is_file():
        shutil.copy2(source, target / "config.json")
        return
    (target / "config.json").write_text(
        json.dumps(
            {
                "linken_port": 40080,
                "kiss_login_key": "",
                "kiss_base": "https://21snaps.laravel.cloud",
                "va_name": "",
            },
            indent=2,
        )
        + "\n"
    )


def stdlib_data() -> list[str]:
    """Copy Python's own http and urllib into the exe. A project file named http.py made PyInstaller drop them."""
    stdlib = Path(sysconfig.get_path("stdlib"))
    args = []
    for name in ("http", "urllib"):
        source = stdlib / name
        if not source.is_dir():
            raise SystemExit(f"Python is missing its {name} library at {source}")
        args.extend(["--add-data", f"{source};py-stdlib/{name}"])
    return args


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit(
            "This computer cannot build a Windows .exe.\n"
            "Copy the project to a Windows PC and run: py -3 build_exe.py"
        )
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"],
        cwd=ROOT,
    )
    subprocess.check_call(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--name",
            "KissKaSakenDOl",
            "--add-data",
            "web;web",
            *stdlib_data(),
            "--collect-all",
            "segno",
            "--hidden-import",
            "segno",
            "--hidden-import",
            "desk.accounts",
            "--hidden-import",
            "desk.anymessage",
            "--hidden-import",
            "desk.anyip",
            "--hidden-import",
            "desk.config",
            "--hidden-import",
            "desk.db",
            "--hidden-import",
            "desk.diddy",
            "--hidden-import",
            "desk.linken",
            "--hidden-import",
            "desk.net",
            "--hidden-import",
            "desk.profiles",
            "--hidden-import",
            "desk.remote",
            "app.py",
        ],
        cwd=ROOT,
    )
    copy_initial_data()
    print(ROOT / "dist" / "KissKaSakenDOl.exe")
    print(ROOT / "dist" / "data" / "config.json")


if __name__ == "__main__":
    main()
