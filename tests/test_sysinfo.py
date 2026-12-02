from wouldpay import sysinfo


def test_memory_from_proc_files(tmp_path):
    status = tmp_path / "status"
    status.write_text("Name:\tpython\nVmHWM:\t  204800 kB\nVmRSS:\t  102400 kB\n")
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal:  4000000 kB\nMemFree:  100000 kB\nMemAvailable:  409600 kB\n")
    m = sysinfo.memory(str(status), str(meminfo))
    assert (m.app_mb, m.peak_mb, m.free_mb) == (100, 200, 400)
    assert m.level == "low"  # under 500 MB free
    assert sysinfo.Memory(1, 1, 200).level == "very low" and sysinfo.Memory(1, 1, 900).level == "ok"


def test_memory_without_proc(tmp_path):
    assert sysinfo.memory(str(tmp_path / "nope"), str(tmp_path / "nope2")) is None


def test_size_text():
    assert sysinfo.size_text(3.4 * 1024 * 1024) == "3.4 MB"
    assert sysinfo.mb_text(1536) == "1.5 GB"
    assert sysinfo.size_text(2048) == "2 KB"
