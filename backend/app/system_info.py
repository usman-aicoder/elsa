"""Pi health readings for /api/status. Works (with None values) on a laptop too."""

import time
from pathlib import Path

import psutil

THERMAL_ZONE = Path("/sys/class/thermal/thermal_zone0/temp")


def cpu_temp_c(path: Path = THERMAL_ZONE) -> float | None:
    try:
        return round(int(path.read_text().strip()) / 1000, 1)
    except (OSError, ValueError):
        return None


def ram_mb() -> dict[str, int]:
    vm = psutil.virtual_memory()
    return {"total": vm.total // 2**20, "available": vm.available // 2**20}


def system_uptime_s() -> int:
    return int(time.time() - psutil.boot_time())
