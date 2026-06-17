import os
from pathlib import Path


def system_snapshot() -> str:
    cpu = _cpu_load_percent()
    ram = _memory_summary()
    disk = _disk_summary("/")
    return f"CPU {cpu}\nRAM {ram}\nDisk {disk}"


def _cpu_load_percent() -> str:
    try:
        load1, _, _ = os.getloadavg()
        cores = os.cpu_count() or 1
        return f"{min(load1 / cores * 100, 999):.0f}% load"
    except OSError:
        return "unknown"


def _memory_summary() -> str:
    meminfo = _read_meminfo()
    total = meminfo.get("MemTotal", 0)
    available = meminfo.get("MemAvailable", 0)
    if total <= 0:
        return "unknown"
    used = total - available
    return f"{_kb_to_gb(used):.1f}/{_kb_to_gb(total):.1f} GB ({used / total * 100:.0f}%)"


def _disk_summary(path: str) -> str:
    usage = os.statvfs(path)
    total = usage.f_blocks * usage.f_frsize
    available = usage.f_bavail * usage.f_frsize
    used = total - available
    if total <= 0:
        return "unknown"
    return f"{_bytes_to_gb(used):.1f}/{_bytes_to_gb(total):.1f} GB ({used / total * 100:.0f}%)"


def _read_meminfo() -> dict[str, int]:
    values: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        key, raw = line.split(":", 1)
        values[key] = int(raw.strip().split()[0])
    return values


def _kb_to_gb(value: int) -> float:
    return value / 1024 / 1024


def _bytes_to_gb(value: int) -> float:
    return value / 1024 / 1024 / 1024
