import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_desktop_notifications(monkeypatch):
    """Tests never show real desktop notifications."""
    from wouldpay import notify

    monkeypatch.setattr(notify, "send", lambda title, body: False)
