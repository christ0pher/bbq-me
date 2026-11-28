import pytest
from hypothesis import given
from hypothesis import strategies as st

from bbq_me.platform.db.queries import build, parse, to_postgres


def test_placeholders_become_numbered_and_reuse_numbers():
    sql, params = to_postgres("SELECT * FROM t WHERE a = :a AND (CAST(:b AS TEXT) IS NULL OR b = :b) LIMIT :a")
    assert sql == "SELECT * FROM t WHERE a = $1 AND (CAST($2 AS TEXT) IS NULL OR b = $2) LIMIT $1"
    assert params == ("a", "b")


def test_casts_strings_and_comments_are_left_alone():
    sql, params = to_postgres("SELECT ':nope', \"col:x\", x::text -- :comment\nFROM t WHERE y = :y")
    assert sql == "SELECT ':nope', \"col:x\", x::text -- :comment\nFROM t WHERE y = $1"
    assert params == ("y",)


def test_parse_named_blocks():
    queries = parse("-- leading comment\n-- name: one\nSELECT 1;\n\n-- name: two\nSELECT :x\n")
    assert queries == {"one": "SELECT 1", "two": "SELECT :x"}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("SELECT 1;\n-- name: x\nSELECT 2", "before the first"),
        ("-- name: x\nSELECT 1;\n-- name: x\nSELECT 2", "defined twice"),
        ("-- name: x\n;", "empty"),
    ],
)
def test_parse_rejects_malformed_files(text: str, message: str):
    with pytest.raises(ValueError, match=message):
        parse(text)


def test_postgres_override_must_name_an_existing_query():
    with pytest.raises(ValueError, match="unknown"):
        build({"a": "SELECT 1"}, {"b": "SELECT 2"})


def test_override_replaces_only_postgres_sql():
    queries = build({"a": "SELECT :x"}, {"a": "SELECT :x::int"})
    assert queries.a.sqlite == "SELECT :x"
    assert queries.a.postgres == "SELECT $1::int"


@given(st.lists(st.from_regex(r"[a-z][a-z0-9_]{0,8}", fullmatch=True), min_size=1, max_size=6))
def test_every_parameter_gets_exactly_one_number(names: list[str]):
    sql = " AND ".join(f"c = :{name}" for name in names)
    rewritten, params = to_postgres(sql)
    assert list(params) == list(dict.fromkeys(names))
    assert ":" not in rewritten
