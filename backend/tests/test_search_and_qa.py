from __future__ import annotations

from app.agent.qa_agent import answer_question, extract_valid_citations
from app.db import Database


def test_search_filters_and_all_three_modes(seeded_db: Database):
    kw = [r.frame.frame_id for r in seeded_db.search_frames("demo-24h", query="truck", mode="keyword")]
    vec = [r.frame.frame_id for r in seeded_db.search_frames("demo-24h", query="pickup truck", mode="vector")]
    hyb = [r.frame.frame_id for r in seeded_db.search_frames("demo-24h", query="pickup truck", mode="hybrid")]
    assert "F07" in kw
    assert vec[0] in ("F07", "F16", "F17", "F08")
    assert hyb[0] in ("F07", "F16", "F17", "F08")

    # Zone + time range filter excludes midnight frames
    morning = [
        r.frame.frame_id
        for r in seeded_db.search_frames(
            "demo-24h",
            zone="main_gate",
            start_time="2026-12-26T08:55:00",
            end_time="2026-12-26T12:05:00",
        )
    ]
    assert "F07" in morning and "F25" not in morning


def test_fts5_punctuation_safety(seeded_db: Database):
    hits = seeded_db.search_frames("demo-24h", query="what's near the gate?! (urgent)", mode="hybrid")
    assert len(hits) > 0


def test_qa_golden_questions_and_hallucination_refusal(seeded_db: Database):
    q_truck = answer_question(seeded_db, "demo-24h", "How many times did the blue Ford F150 enter today?", mode_override="fallback")
    assert "2 distinct visits" in q_truck.answer
    assert "F07" in q_truck.cited_frame_ids and "F16" in q_truck.cited_frame_ids

    q_mid = answer_question(seeded_db, "demo-24h", "Was anyone near the gate at midnight?", mode_override="fallback")
    assert "CRITICAL" in q_mid.answer and "F25" in q_mid.cited_frame_ids

    q_bat = answer_question(seeded_db, "demo-24h", "Were there any battery or telemetry issues?", mode_override="fallback")
    assert "F29" in q_bat.cited_frame_ids and "F30" in q_bat.cited_frame_ids

    q_objs = answer_question(seeded_db, "demo-24h", "What objects were in the video?", mode_override="fallback")
    assert "truck" in q_objs.answer and "F01" not in q_objs.cited_frame_ids

    q_absent = answer_question(seeded_db, "demo-24h", "Was a red helicopter seen?", mode_override="fallback")
    assert "No recorded evidence" in q_absent.answer
    assert q_absent.cited_frame_ids == []


def test_citation_validator_strips_fabricated_ids():
    cited = extract_valid_citations("Seen at [Frame F07] and fake [Frame F999] plus [Frame F16].", {"F07", "F16"})
    assert cited == ["F07", "F16"]


def test_qa_word_boundaries_and_subject_filters(seeded_db: Database):
    from app.agent.qa_agent import extract_query_filters

    q_cat = answer_question(
        seeded_db,
        "demo-24h",
        "Was there any indication or notification at the gate?",
        mode_override="fallback",
    )
    assert "shows a cat" not in q_cat.answer.lower()

    q_gun = answer_question(
        seeded_db,
        "demo-24h",
        "Was a begun patrol completed?",
        mode_override="fallback",
    )
    assert "shows a gun" not in q_gun.answer.lower()

    q_person = answer_question(
        seeded_db,
        "demo-24h",
        "How many times did a person enter the warehouse?",
        mode_override="fallback",
    )
    assert "Blue Ford F150" not in q_person.answer

    assert extract_query_filters("Was a suitcase left at the garage?", seeded_db, "demo-24h")["object_type"] == "suitcase"
    assert extract_query_filters("Any unattended bag near the garage?", seeded_db, "demo-24h")["object_type"] is None


def test_keyword_search_prefers_and_over_or(seeded_db: Database):
    hits = [r.frame.frame_id for r in seeded_db.search_frames("demo-24h", query="black backpack", mode="keyword")]
    assert hits == ["F14", "F15"]
