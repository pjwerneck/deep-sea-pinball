import pytest

from pinball.highscores import add_score, load_scores


def test_there_are_no_scores_before_the_first_game(tmp_path):
    assert load_scores(tmp_path / "scores.json") == []


def test_only_the_best_five_scores_are_kept(tmp_path):
    path = tmp_path / "scores.json"
    for score in (300, 100, 500, 200, 400, 50, 600):
        add_score(path, score)
    assert load_scores(path) == [600, 500, 400, 300, 200]


def test_a_broken_score_file_is_an_error(tmp_path):
    path = tmp_path / "scores.json"
    path.write_text('{"best": 100}')
    with pytest.raises(ValueError, match="must hold a list of whole numbers"):
        load_scores(path)
