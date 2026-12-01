from src.explainer import style_metrics, template_note
from src.harness import build_cases, evaluate_retrieval_improvement, main as harness_main
from src.pipeline import run_request


def test_study_request_recommends_library_rain_without_a_language_model(tmp_path):
    result = run_request(
        "chill lofi for late night studying",
        use_llm=False,
        save_trace=False,
    )
    assert result.check.refused is False
    titles = [song["title"] for song, _score, _reasons in result.check.kept]
    assert "Library Rain" in titles[:3]
    assert result.check.kept[0][0]["title"] == "Library Rain"
    assert result.notes
    assert "Library Rain" in result.notes[0]
    assert result.passages


def test_off_topic_request_is_refused_by_the_pipeline():
    result = run_request("What is the capital of France?", use_llm=False, save_trace=False)
    assert result.check.refused is True
    assert result.check.kept == []
    assert result.notes == []


def test_trace_can_be_saved_to_a_file(tmp_path):
    path = tmp_path / "trace.md"
    result = run_request(
        "intense rock for a hard run",
        use_llm=False,
        save_trace=True,
        trace_path=path,
    )
    text = path.read_text(encoding="utf-8")
    assert "Storm Runner" in text
    assert "intense rock for a hard run" in text
    assert "### 5. Check" in result.trace
    assert result.check.kept[0][0]["title"] == "Storm Runner"


def test_template_note_passes_the_style_checks():
    song = {
        "title": "Library Rain",
        "artist": "Paper Lanterns",
        "genre": "lofi",
        "mood": "chill",
        "energy": 0.35,
        "acousticness": 0.86,
    }
    reasons = "genre match (+2.0); mood match (+1.0); energy closeness (+1.5)"
    note = template_note(song, 4.9, reasons, [])
    metrics = style_metrics(note, song, reasons, 4.9)
    assert metrics["passed"] == metrics["total"]
    fluff = "This masterpiece by Paper Lanterns is a Grammy sure thing and you will fall in love."
    fluff_metrics = style_metrics(fluff, song, reasons, 4.9)
    assert fluff_metrics["passed"] < metrics["passed"]
    assert fluff_metrics["checks"]["avoids_fluff"] is False
    assert fluff_metrics["checks"]["cites_score_or_reason"] is False


def test_harness_passes_on_the_rule_based_path():
    assert harness_main(use_llm=False, save_trace=False) == 0
    report = evaluate_retrieval_improvement()
    assert "late night studying" in report
    assert "Improved notes" in report
    assert build_cases()
