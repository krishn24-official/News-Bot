import asyncio

import pytest

from app.services import ai_service


def groq_answers(monkeypatch, answer):
    async def fake(*args, **kwargs):
        return answer
    monkeypatch.setattr(ai_service, "_groq_chat", fake)


def classify():
    return asyncio.run(ai_service.classify_and_extract("A title", "A description"))


def test_classify_reads_category_and_entities(monkeypatch):
    groq_answers(monkeypatch, '```json\n{"category": "Anime", "entities": ["One Piece", "one piece"]}\n```')
    result = classify()
    assert result["category"] == "Anime"
    assert result["entities"] == [{"key": "one piece", "display": "One Piece"}]
    assert result["failed"] is False


def test_no_answer_from_groq_is_a_failure_not_other(monkeypatch):
    groq_answers(monkeypatch, "")
    assert classify()["failed"] is True


@pytest.mark.parametrize("answer", ['{"category": null, "entities": []}', '{"category": ["Anime"]}', '["Anime"]', "null"])
def test_classify_survives_json_of_the_wrong_shape(monkeypatch, answer):
    groq_answers(monkeypatch, answer)
    assert classify() == {"category": "Other", "entities": [], "failed": False}


def test_strip_bait_keeps_decimal_numbers():
    text = "It made Rs 2.5 crore on day one. Comment below."
    assert ai_service.strip_bait(text) == "It made Rs 2.5 crore on day one."


def test_trim_does_not_cut_inside_a_decimal():
    text = "The film opened to a strong Rs 12.5 crore across the country on its first day"
    assert ai_service._trim_to_sentence(text, 45) == "The film opened to a strong Rs 12.5 crore"


def test_trim_still_ends_on_a_sentence():
    assert ai_service._trim_to_sentence("First sentence here. Second one runs on", 30) == "First sentence here."
