from bench.answer import matches


def test_strings_and_integers_must_be_equal() -> None:
    shape = {"name": {"type": "string"}, "count": {"type": "integer"}}

    assert matches(shape, {"name": "a", "count": 3}, {"name": "a", "count": 3})
    assert not matches(shape, {"name": "a", "count": 3}, {"name": "b", "count": 3})
    assert not matches(shape, {"name": "a", "count": 3}, {"name": "a", "count": 4})


def test_a_whole_number_float_counts_as_an_integer_but_a_boolean_does_not() -> None:
    shape = {"count": {"type": "integer"}}

    assert matches(shape, {"count": 3}, {"count": 3.0})
    assert not matches(shape, {"count": 1}, {"count": True})
    assert not matches(shape, {"count": 3}, {"count": 3.5})


def test_numbers_are_compared_after_rounding_to_the_declared_decimals() -> None:
    shape = {"cost": {"type": "number", "decimals": 2}}

    assert matches(shape, {"cost": 1.23}, {"cost": 1.2349})
    assert not matches(shape, {"cost": 1.23}, {"cost": 1.24})
    assert not matches(shape, {"cost": 1.23}, {"cost": "1.23"})


def test_sets_ignore_order_and_lists_do_not() -> None:
    shape = {"ids": {"type": "set"}, "path": {"type": "list"}}

    assert matches(
        shape, {"ids": ["a", "b"], "path": ["x", "y"]}, {"ids": ["b", "a"], "path": ["x", "y"]}
    )
    assert not matches(
        shape, {"ids": ["a", "b"], "path": ["x", "y"]}, {"ids": ["a", "b"], "path": ["y", "x"]}
    )
    assert not matches(shape, {"ids": ["a", "b"], "path": []}, {"ids": ["a"], "path": []})


def test_missing_or_extra_keys_never_match() -> None:
    shape = {"name": {"type": "string"}}

    assert not matches(shape, {"name": "a"}, {})
    assert not matches(shape, {"name": "a"}, {"name": "a", "other": 1})
