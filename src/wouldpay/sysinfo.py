"""Memory numbers for the web app's header, read from /proc (Linux). No extra library.

Every function returns None where /proc is not available (other systems), and the header then hides the bar.
"""

from __future__ import annotations

from dataclasses import dataclass

LOW_MB = 500  # amber below this much free memory on the PC
VERY_LOW_MB = 250  # red below this


@dataclass
class Memory:
    app_mb: float  # memory this app uses now (resident)
    peak_mb: float  # the most it has used since it started
    free_mb: float  # memory the PC can still give out (MemAvailable)

    @property
    def level(self) -> str:
        """"ok", "low" (amber) or "very low" (red)."""
        if self.free_mb < VERY_LOW_MB:
            return "very low"
        if self.free_mb < LOW_MB:
            return "low"
        return "ok"


def _kb_fields(path: str, names: tuple[str, ...]) -> dict[str, float]:
    """Read "Name:   1234 kB" lines from a /proc file. Returns MB per name found."""
    out: dict[str, float] = {}
    try:
        with open(path, encoding="ascii", errors="replace") as fh:
            for line in fh:
                name, _, rest = line.partition(":")
                if name in names:
                    out[name] = int(rest.split()[0]) / 1024
    except (OSError, ValueError, IndexError):
        pass
    return out


def memory(status: str = "/proc/self/status", meminfo: str = "/proc/meminfo") -> Memory | None:
    """This app's memory and the PC's free memory, or None if /proc can't be read."""
    me = _kb_fields(status, ("VmRSS", "VmHWM"))
    pc = _kb_fields(meminfo, ("MemAvailable", "MemFree"))
    if "VmRSS" not in me or not pc:
        return None
    return Memory(app_mb=me["VmRSS"], peak_mb=me.get("VmHWM", me["VmRSS"]),
                  free_mb=pc.get("MemAvailable", pc.get("MemFree", 0.0)))


def size_text(n_bytes: float) -> str:
    """1.2 GB, 85 MB, 640 KB."""
    mb = n_bytes / 1024 / 1024
    if mb >= 1024:
        return f"{mb / 1024:.1f} GB"
    if mb >= 10:
        return f"{mb:.0f} MB"
    if mb >= 1:
        return f"{mb:.1f} MB"
    return f"{max(n_bytes, 0) / 1024:.0f} KB"


def mb_text(mb: float) -> str:
    return size_text(mb * 1024 * 1024)
