from src.guardrails import catalog_has_combo, check_recommendations, keep_catalog_only
from src.parser import ParsedRequest
from src.recommender import load_songs
from pathlib import Path

SONGS = load_songs(str(Path(__file__).resolve().parents[1] / "data" / "songs.csv"))


def test_unknown_titles_are_dropped():
    fake = {"title": "Made Up Hit", "artist": "Nobody", "genre": "pop", "mood": "happy"}
    real = next(song for song in SONGS if song["title"] == "Sunrise City")
    kept, dropped = keep_catalog_only([(fake, 9.0, "invented"), (real, 4.7, "genre match (+2.0)")], SONGS)
    assert dropped == ["Made Up Hit"]
    assert len(kept) == 1
    assert kept[0][0]["title"] == "Sunrise City"


def test_off_topic_request_is_refused():
    parsed = ParsedRequest(off_topic=True, warnings=["This does not look like a music or playlist request."])
    result = check_recommendations(parsed, [], SONGS)
    assert result.refused is True
    assert result.kept == []
    assert result.confidence == 0.0


def test_missing_sad_pop_combo_is_flagged():
    assert catalog_has_combo(SONGS, "pop", "sad") is False
    assert catalog_has_combo(SONGS, "lofi", "chill") is True
    parsed = ParsedRequest(genre="pop", mood="sad", energy=0.9, likes_acoustic=False)
    real = next(song for song in SONGS if song["title"] == "Gym Hero")
    result = check_recommendations(parsed, [(real, 4.0, "genre match (+2.0)")], SONGS)
    assert result.refused is False
    assert result.confidence < 0.7
    assert any("no song that is both pop and sad" in warning for warning in result.warnings)
