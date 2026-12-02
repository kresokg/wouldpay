import os

from wouldpay.cli import _changed_files, _watch_snapshot


def test_watch_sees_new_changed_and_deleted_files(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "a.cpython-313.pyc").write_bytes(b"")
    (tmp_path / ".a.py.swp").write_text("")
    before = _watch_snapshot(tmp_path)
    assert list(before) == [str(tmp_path / "a.py")]

    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "new.py").write_text("y = 2\n")
    assert _changed_files(before, _watch_snapshot(tmp_path), tmp_path) == [os.path.join("sub", "new.py")]

    mid = _watch_snapshot(tmp_path)
    os.utime(tmp_path / "a.py", ns=(1, 1))
    (tmp_path / "sub" / "new.py").unlink()
    assert _changed_files(mid, _watch_snapshot(tmp_path), tmp_path) == ["a.py", os.path.join("sub", "new.py")]
