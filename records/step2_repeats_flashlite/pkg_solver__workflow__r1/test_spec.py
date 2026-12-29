import pytest
from solution import resolve


def test_basic_resolution():
    registry = {
        "foo": {"1.0.0": {}, "2.0.0": {}},
        "bar": {"1.0.0": {"requires": {"foo": ">=1.0.0"}}},
    }
    requirements = {"bar": "==1.0.0"}
    res = resolve(registry, requirements)
    assert res == {"bar": "1.0.0", "foo": "2.0.0"}


def test_no_solution_raises_value_error():
    registry = {
        "foo": {"1.0.0": {}},
    }
    requirements = {"foo": "==2.0.0"}
    with pytest.raises(ValueError):
        resolve(registry, requirements)


@pytest.mark.parametrize(
    "constraint,ver,expected",
    [
        ("==1.2.3", "1.2.3", True),
        ("==1.2.3", "1.2.4", False),
        ("!=1.2.3", "1.2.4", True),
        ("!=1.2.3", "1.2.3", False),
        ("<1.2.3", "1.2.2", True),
        ("<1.2.3", "1.2.3", False),
        ("<=1.2.3", "1.2.3", True),
        ("<=1.2.3", "1.2.4", False),
        (">1.2.3", "1.2.4", True),
        (">1.2.3", "1.2.3", False),
        (">=1.2.3", "1.2.3", True),
        (">=1.2.3", "1.2.2", False),
        ("^1.2.3", "1.2.3", True),
        ("^1.2.3", "1.9.9", True),
        ("^1.2.3", "2.0.0", False),
        ("^0.1.2", "0.1.2", True),
        ("^0.1.2", "0.1.9", True),
        ("^0.1.2", "0.2.0", False),
        ("^0.0.5", "0.0.5", True),
        ("^0.0.5", "0.0.6", False),
        ("*", "9.9.9", True),
        (" >= 1.0.0 , < 2.0.0 ", "1.5.0", True),
    ],
)
def test_constraints_and_caret(constraint, ver, expected):
    registry = {"foo": {ver: {}}}
    requirements = {"foo": constraint}
    if expected:
        res = resolve(registry, requirements)
        assert res == {"foo": ver}
    else:
        with pytest.raises(ValueError):
            resolve(registry, requirements)


def test_virtual_provides():
    registry = {
        "p1": {"1.0.0": {"provides": {"wsgi": "1.0.0"}}},
        "p2": {"2.0.0": {"provides": {"wsgi": "2.0.0"}}},
    }
    requirements = {"wsgi": ">=1.0.0"}
    res = resolve(registry, requirements)
    # p2 has higher advertised version (2.0.0 > 1.0.0), tie-broken by version descending
    assert res == {"p2": "2.0.0"}


def test_conflicts():
    registry = {
        "foo": {"1.0.0": {"conflicts": {"bar": "==1.0.0"}}},
        "bar": {"1.0.0": {}},
    }
    requirements = {"foo": "==1.0.0", "bar": "==1.0.0"}
    with pytest.raises(ValueError):
        resolve(registry, requirements)


def test_inputs_unchanged():
    registry = {"foo": {"1.0.0": {}}}
    requirements = {"foo": "==1.0.0"}
    reg_copy = {k: dict(v) for k, v in registry.items()}
    req_copy = dict(requirements)
    resolve(registry, requirements)
    assert registry == reg_copy
    assert requirements == req_copy


def test_search_order_and_ties():
    # Test virtual name ordering: descending advertised version, ascending real name, descending real version
    registry = {
        "a": {"2.0.0": {"provides": {"virt": "1.0.0"}}, "1.0.0": {"provides": {"virt": "1.0.0"}}},
        "b": {"1.0.0": {"provides": {"virt": "1.0.0"}}},
    }
    requirements = {"virt": "==1.0.0"}
    res = resolve(registry, requirements)
    # Virtual "virt" 1.0.0 provided by a (2.0.0 and 1.0.0) and b (1.0.0).
    # Advertised versions same (1.0.0). Next: ascending real name ('a' before 'b').
    # For 'a', descending real version: 2.0.0 then 1.0.0.
    assert res == {"a": "2.0.0"}
