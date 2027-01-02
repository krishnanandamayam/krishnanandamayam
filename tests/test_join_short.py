"""Very short lines are shown together (display only; the HK text keeps one line per danda)."""

from tools import build

HK = "dInadayALA.\nzrIkRSNadevA.\ndehi me takSaNa te divyapada sAyujyam zAzvatam .."


def test_two_short_single_danda_lines_share_a_line():
    assert build.join_short(HK, ["A।", "B।", "C॥"]) == ["A। B।", "C॥"]


def test_a_long_line_is_left_alone():
    hk = "x" * 30 + " .\n" + "y" * 30 + " .."
    assert build.join_short(hk, ["A।", "B॥"]) == ["A।", "B॥"]


def test_a_double_danda_ends_the_group():
    assert build.join_short("a ..\nb .", ["A॥", "B।"]) == ["A॥", "B।"]


def test_a_line_that_is_not_one_per_display_line_is_not_touched():
    assert build.join_short(HK, ["only one"]) == ["only one"]


def test_a_run_of_very_short_lines_fills_up_to_the_limit():
    hk = "a .\nb .\nc .\nd .."
    assert build.join_short(hk, ["A", "B", "C", "D"], limit=8) == ["A B", "C D"]
