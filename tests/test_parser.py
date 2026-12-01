from src.parser import is_off_topic, parse_with_rules
from src.retriever import Passage


def test_study_request_sets_a_low_energy_lofi_profile():
    parsed = parse_with_rules("chill lofi for late night studying")
    assert parsed.off_topic is False
    assert parsed.genre == "lofi"
    assert parsed.mood == "chill"
    assert parsed.energy <= 0.45
    assert parsed.likes_acoustic is True


def test_gym_request_sets_high_energy_pop():
    parsed = parse_with_rules("high energy pop for the gym")
    assert parsed.genre == "pop"
    assert parsed.energy >= 0.8
    assert parsed.likes_acoustic is False


def test_retrieved_notes_can_fill_a_missing_genre():
    notes = [
        Passage(
            "listening_contexts.md",
            "Late-night studying and homework",
            "Late-night studying usually needs low energy and lofi or soft acoustic music. Library Rain is a close fit.",
        )
    ]
    parsed = parse_with_rules("music for late night studying", notes)
    assert parsed.off_topic is False
    assert parsed.genre == "lofi"
    assert parsed.energy <= 0.45
    assert any("genre=lofi" in note for note in parsed.notes)


def test_off_topic_and_empty_requests_are_rejected():
    assert is_off_topic("What is the capital of France?")
    assert parse_with_rules("What is the capital of France?").off_topic is True
    assert parse_with_rules("").off_topic is True


def test_alias_maps_lofi_and_rnb():
    assert parse_with_rules("some lo-fi music please").genre == "lofi"
    assert parse_with_rules("romantic rnb for date night").genre == "r&b"
    assert parse_with_rules("romantic rnb for date night").mood == "romantic"


def test_gym_request_does_not_inherit_sad_from_lower_notes():
    from src.retriever import load_documents, retrieve

    passages = retrieve("high energy pop for the gym", load_documents(), k=5)
    parsed = parse_with_rules("high energy pop for the gym", passages)
    assert parsed.genre == "pop"
    assert parsed.mood != "sad"
    assert parsed.energy >= 0.8


def test_night_drive_stays_moody_and_does_not_become_electronic():
    from src.retriever import load_documents, retrieve

    passages = retrieve("moody music for a night drive", load_documents(), k=5)
    parsed = parse_with_rules("moody music for a night drive", passages)
    assert parsed.off_topic is False
    assert parsed.mood == "moody"
    assert parsed.genre != "electronic"
