from __future__ import annotations

from app.case_schemas import Case, CaseDocument
from app.case_store import CaseStore


def _case(case_id: str = "abc123") -> Case:
    return Case(id=case_id, documents=[CaseDocument(id="d1", filename="a.txt", text="hello", word_count=1, est_tokens=1)])


def test_round_trip(tmp_path):
    store = CaseStore(tmp_path)
    store.save(_case())
    loaded = store.load("abc123")
    assert loaded is not None
    assert loaded.documents[0].text == "hello"


def test_list_and_delete(tmp_path):
    store = CaseStore(tmp_path)
    store.save(_case("aaa111"))
    store.save(_case("bbb222"))
    assert {item.id for item in store.list()} == {"aaa111", "bbb222"}
    assert store.delete("aaa111")
    assert not store.delete("aaa111")
    assert [item.id for item in store.list()] == ["bbb222"]


def test_invalid_ids_are_rejected(tmp_path):
    store = CaseStore(tmp_path)
    assert store.load("../etc/passwd") is None
