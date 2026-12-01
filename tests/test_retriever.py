from src.retriever import load_documents, load_draft_documents, retrieve, split_markdown, tokenize


def test_tokenize_drops_stopwords():
    tokens = tokenize("The song is a chill lofi track for the library")
    assert "the" not in tokens
    assert "a" not in tokens
    assert "chill" in tokens
    assert "lofi" in tokens
    assert "library" in tokens


def test_split_markdown_keeps_headings():
    text = "# Intro\n\nSome useful listening text about rain.\n\n## Details\n\nMore useful text about studying.\n"
    passages = split_markdown(text, "demo.md")
    assert [item.title for item in passages] == ["Intro", "Details"]
    assert passages[0].source == "demo.md"
    assert "rain" in passages[0].text.lower()


def test_retrieve_ranks_the_more_relevant_passage_first():
    from src.retriever import Passage

    weak = Passage("a.md", "Other", "This jazz note mentions a late coffee shop morning.")
    strong = Passage("b.md", "Study", "Late-night studying and homework with lofi and Library Rain.")
    hits = retrieve("late night studying lofi", [weak, strong], k=2)
    assert hits
    assert hits[0].title == "Study"
    assert hits[0].score > hits[1].score


def test_improved_notes_find_studying_and_the_draft_does_not():
    query = "late night studying"
    draft_hits = retrieve(query, load_draft_documents(), k=5)
    live_hits = retrieve(query, load_documents(), k=5)
    draft_text = " ".join(item.text.lower() for item in draft_hits)
    live_text = " ".join(item.text.lower() for item in live_hits)
    assert "studying" not in draft_text
    assert "studying" in live_text
    assert "library rain" in live_text
