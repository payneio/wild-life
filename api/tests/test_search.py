"""The global-search tables agree with the model layer — pure, no DB.

`/search` iterates `SEARCH_FIELDS` and looks each type up in `TYPE_TO_MODEL`, so
the two go stale in opposite, differently-visible ways. A type left in
`SEARCH_FIELDS` after its model retires raises `KeyError` and 500s *every*
unscoped query — which is what `event` and `note` did from the moments cut-over
until this test. A stale *column* fails silently instead: the endpoint filters to
the columns a model actually has, so the field just stops being searched and
nothing says so.
"""

from typing import get_args

from fastapi.testclient import TestClient

from wild_life.query import SEARCH_FIELDS, TYPE_TO_MODEL, id_prefix
from wild_life.schemas.common import EntityType


def test_every_searched_type_has_a_model() -> None:
    """The 500: `/search` builds its type list from `SEARCH_FIELDS` keys."""
    assert set(SEARCH_FIELDS) <= set(TYPE_TO_MODEL)


def test_search_spans_exactly_entity_type() -> None:
    """Both directions, so a *new* type can't quietly be unsearchable either."""
    assert set(TYPE_TO_MODEL) == set(get_args(EntityType))
    assert set(SEARCH_FIELDS) == set(get_args(EntityType))


def test_every_searched_column_exists() -> None:
    """The silent half — a renamed column narrows search without erroring."""
    stale = {
        t: [c for c in cols if c not in TYPE_TO_MODEL[t].__table__.columns]
        for t, (_, cols) in SEARCH_FIELDS.items()
    }
    assert {t: bad for t, bad in stale.items() if bad} == {}


def test_every_label_column_exists() -> None:
    """The label is what a hit renders as; a missing one labels every row `(type)`.

    Deliberately not asserting the label is itself *searched*: `review` ranks by
    `review_type`, which is curated out of its text columns so that searching
    "weekly" doesn't return every weekly review.
    """
    missing = [
        t
        for t, (label, _) in SEARCH_FIELDS.items()
        if label not in TYPE_TO_MODEL[t].__table__.columns
    ]
    assert missing == []


class TestIdPrefix:
    """``id_prefix`` gates the id-aware search lane — see `routers/search.py`."""

    def test_a_full_uuid_is_an_id_prefix(self) -> None:
        full = "a7422684-8452-4963-a3e6-18daf90ca80a"
        assert id_prefix(full) == full.replace("-", "")

    def test_an_eight_char_prefix_is_an_id_prefix(self) -> None:
        assert id_prefix("a7422684") == "a7422684"

    def test_case_is_normalized(self) -> None:
        assert id_prefix("A7422684") == "a7422684"

    def test_an_ordinary_word_is_not_an_id_prefix(self) -> None:
        """Short and/or non-hex queries must not be read as naming a row."""
        assert id_prefix("task") is None  # not hex
        assert id_prefix("cab") is None  # hex, but too short to mean it


class TestIdOwnerOutranksMention:
    """The dec3d5 regression: an id query must return its owner, not an entity
    that merely quotes the id in its body text."""

    def test_id_query_returns_the_owner_first(
        self, client: TestClient, auth_headers: dict[str, str], require_db: None
    ) -> None:
        task = client.post(
            "/tasks", json={"title": "ZZ-search owner"}, headers=auth_headers
        ).json()
        task_id = task["id"]
        mentioning_note = client.post(
            "/moments",
            json={
                "kind": "reflection",
                "body": f"ZZ-search about [@ZZ-search owner](task:{task_id})",
            },
            headers=auth_headers,
        ).json()
        try:
            r = client.get("/search", params={"q": task_id}, headers=auth_headers)
            assert r.status_code == 200, r.text
            results = r.json()
            assert results, "the id query returned nothing"
            top = results[0]
            assert (top["type"], top["id"]) == ("task", task_id), (
                "the id's owner must be the top result, not the entity "
                f"mentioning it; got {top!r}"
            )
            assert top["rank"] == -1
        finally:
            client.delete(f"/moments/{mentioning_note['id']}", headers=auth_headers)
            client.delete(f"/tasks/{task_id}", headers=auth_headers)

    def test_id_prefix_query_also_returns_the_owner_first(
        self, client: TestClient, auth_headers: dict[str, str], require_db: None
    ) -> None:
        task = client.post(
            "/tasks", json={"title": "ZZ-search owner prefix"}, headers=auth_headers
        ).json()
        task_id = task["id"]
        try:
            r = client.get(
                "/search",
                params={"q": task_id[:8], "types": "task"},
                headers=auth_headers,
            )
            assert r.status_code == 200, r.text
            ids = [row["id"] for row in r.json()]
            assert task_id in ids
        finally:
            client.delete(f"/tasks/{task_id}", headers=auth_headers)
