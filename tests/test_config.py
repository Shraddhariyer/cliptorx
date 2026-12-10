"""Tests for configuration loading, derived aspect ratios, and validation."""

import pytest

from cliptorx import config
from cliptorx.common import Problem


def test_defaults_and_aspect_dimensions(tmp_path):
    cfg = config.load(data_dir=tmp_path)
    assert cfg["width"] == 1080
    assert cfg["height"] == 1920
    assert cfg["cap_preset"] == "hormozi"

    sq = config.load({"aspect": "1:1"}, data_dir=tmp_path)
    assert (sq["width"], sq["height"]) == (1080, 1080)

    ig = config.load({"aspect": "4:5"}, data_dir=tmp_path)
    assert (ig["width"], ig["height"]) == (1080, 1350)


def test_hinglish_enables_romanize(tmp_path):
    cfg = config.load({"language": "hinglish"}, data_dir=tmp_path)
    assert cfg["romanize"] is True


def test_save_and_reload_settings(tmp_path):
    updated = config.save_user_settings({"cap_preset": "pill", "clips": 5}, data_dir=tmp_path)
    assert updated["cap_preset"] == "pill"
    assert updated["clips"] == 5

    reloaded = config.load(data_dir=tmp_path)
    assert reloaded["cap_preset"] == "pill"
    assert reloaded["clips"] == 5


def test_invalid_settings_raise_problem(tmp_path):
    with pytest.raises(Problem):
        config.load({"cap_preset": "invalid_preset"}, data_dir=tmp_path)

    with pytest.raises(Problem):
        config.load({"min_len": 40, "max_len": 20}, data_dir=tmp_path)

    with pytest.raises(Problem):
        config.save_user_settings({"not_a_real_key": 123}, data_dir=tmp_path)
