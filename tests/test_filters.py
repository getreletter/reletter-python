"""Filter encoding tests."""

import pytest

from reletter.filters import encode_filters


def test_none_returns_none():
    assert encode_filters(None) is None


def test_empty_string_returns_none():
    assert encode_filters("") is None


def test_string_passthrough():
    assert (
        encode_filters("subscribers:gte:5000,active:is:true")
        == "subscribers:gte:5000,active:is:true"
    )


def test_dict_simple():
    assert encode_filters({"active": True}) == "active:is:true"


def test_dict_gte_lte():
    assert encode_filters({"subscribers": {"gte": 5000}}) == "subscribers:gte:5000"
    assert encode_filters({"subscribers": {"lte": 100}}) == "subscribers:lte:100"


def test_dict_multiple_clauses():
    enc = encode_filters({"subscribers": {"gte": 5000}, "active": True})
    assert enc == "subscribers:gte:5000,active:is:true"


def test_dict_any_operator():
    enc = encode_filters({"language": {"any": ["en", "fr"]}})
    assert enc == "language:any:en-fr"


def test_dict_in_operator():
    enc = encode_filters({"category": {"in": ["finance", "tech"]}})
    assert enc == "category:in:finance-tech"


def test_dict_any_escapes_reserved_chars():
    enc = encode_filters({"category": {"any": ["a-b", "c,d"]}})
    # hyphen and comma must be escaped in the value
    assert "a\\-b" in enc
    assert "c\\,d" in enc


def test_dict_any_empty_list_raises():
    with pytest.raises(ValueError, match="non-empty"):
        encode_filters({"x": {"any": []}})


def test_dict_unknown_op_raises():
    with pytest.raises(ValueError, match="unknown operator"):
        encode_filters({"x": {"weird": 1}})


def test_dict_is_requires_bool():
    with pytest.raises(TypeError, match="bool"):
        encode_filters({"x": {"is": "yes"}})


def test_list_form():
    assert encode_filters(["a:is:true", "b:gte:5"]) == "a:is:true,b:gte:5"


def test_list_form_empty_returns_none():
    assert encode_filters([]) is None


def test_unsupported_type_raises():
    with pytest.raises(TypeError):
        encode_filters(42)  # type: ignore[arg-type]
