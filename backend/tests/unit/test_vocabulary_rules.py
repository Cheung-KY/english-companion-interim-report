import pytest

from backend.app.vocabulary.store import VocabularyStore


@pytest.mark.parametrize(
    "grade_level, expected_ages",
    [
        ("P1", {"P1"}),
        ("P2", {"P2"}),
        ("P3", {"P3"}),
        ("P4", {"P4"}),
        ("P5", {"P5"}),
        ("P6", {"P6"}),
    ],
)
def test_grade_level_filter_matches_only_selected_grade(grade_level, expected_ages):
    store = VocabularyStore()

    results = store.query(grade_level=grade_level)

    assert results
    assert {item["grade_level"] for item in results} == expected_ages


@pytest.mark.parametrize(
    "grade_level, unexpected_grades",
    [
        ("P1", {"P2", "P3", "P4", "P5", "P6"}),
        ("P2", {"P1", "P3", "P4", "P5", "P6"}),
        ("P3", {"P1", "P2", "P4", "P5", "P6"}),
        ("P4", {"P1", "P2", "P3", "P5", "P6"}),
        ("P5", {"P1", "P2", "P3", "P4", "P6"}),
        ("P6", {"P1", "P2", "P3", "P4", "P5"}),
    ],
)
def test_grade_level_filter_does_not_include_other_primary_grades(
    grade_level, unexpected_grades
):
    store = VocabularyStore()

    results = store.query(grade_level=grade_level)

    assert all(item["grade_level"] not in unexpected_grades for item in results)


def test_empty_grade_level_is_unrestricted():
    store = VocabularyStore()

    results = store.query(grade_level="")

    assert results
    assert len(results) >= 1
