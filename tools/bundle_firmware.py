"""펌웨어를 빌드해 앱에 넣는다 (app/firmware/). 앱의 [펌웨어 업데이트]가 이 파일을 보드로 보낸다.

    python tools/bundle_firmware.py            # ESP32 + RP2040 모두
    python tools/bundle_firmware.py rp2040     # 하나만

버전은 각 펌웨어의 include/config.h FW_VERSION에서 읽는다. 빌드가 실패한 보드는 건너뛴다.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "firmware"
PIO = Path(os.environ.get("USERPROFILE", "")) / ".platformio" / "penv" / "Scripts" / "pio.exe"

TARGETS = {
    "esp32": {"dir": ROOT / "firmware", "env": "esp32dev", "uf2": False},
    "rp2040": {"dir": ROOT / "firmware_rp2040", "env": "rp2040", "uf2": True},
}


def fw_version(project: Path) -> str:
    m = re.search(r'#define FW_VERSION "([^"]+)"', (project / "include" / "config.h").read_text(encoding="utf-8"))
    if not m:
        raise SystemExit(f"FW_VERSION 없음: {project}")
    return m.group(1)


def main() -> None:
    names = sys.argv[1:] or list(TARGETS)
    OUT.mkdir(exist_ok=True)
    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    for name in names:
        t = TARGETS[name]
        print(f"[{name}] 빌드 중...")
        r = subprocess.run([str(PIO), "run", "-e", t["env"]], cwd=t["dir"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print(f"[{name}] 빌드 실패 -> 건너뜀\n" + "\n".join(r.stdout.splitlines()[-15:]))
            continue
        build = t["dir"] / ".pio" / "build" / t["env"]
        ver = fw_version(t["dir"])
        entry = {"version": ver, "file": f"{name}.bin"}
        shutil.copy2(build / "firmware.bin", OUT / entry["file"])
        if t["uf2"] and (build / "firmware.uf2").exists():  # BOOTSEL 복구용
            entry["uf2"] = f"{name}.uf2"
            shutil.copy2(build / "firmware.uf2", OUT / entry["uf2"])
        manifest[name] = entry
        print(f"[{name}] {ver} -> app/firmware/{entry['file']}")
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("manifest:", manifest)


if __name__ == "__main__":
    main()
