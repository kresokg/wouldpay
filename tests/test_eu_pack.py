"""The EU pack (English) and settings files that still name removed packs."""

from wouldpay import branches
from wouldpay.config import BRANCH_PACKS, Settings, load


def test_eu_pack_is_valid_off_by_default_and_cheap():
    pack = branches.validate_pack(BRANCH_PACKS["eu"])
    assert len(branches.web_queries(pack)) == 4 and "eu" not in Settings().branches
    assert branches.brave_estimate(Settings(branches=["software-ai", "eu"]))["packs"]["eu"] == 17


def test_removed_language_packs_are_ignored_quietly(tmp_path):
    assert "croatia" not in BRANCH_PACKS and "germany" not in BRANCH_PACKS
    path = tmp_path / "config.toml"
    path.write_text('branches = ["software-ai", "croatia", "germany", "eu"]\nbranches_version = 2\n')
    s = load(path)
    assert list(s.active_packs) == ["software-ai", "eu"]
    assert set(branches.brave_estimate(s)["packs"]) == {"software-ai", "eu"}
