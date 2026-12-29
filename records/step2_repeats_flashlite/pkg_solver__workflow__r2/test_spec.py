import pytest
from solution import resolve


def test_basic_resolution():
    registry = {
        "foo": {"1.0.0": {}, "1.1.0": {}},
        "bar": {"2.0.0": {}},
    }
    requirements = {"foo": ">=1.0.0", "bar": "==2.0.0"}
    res = resolve(registry, requirements)
    assert res == {"foo": "1.1.0", "bar": "2.0.0"}


def test_immutability_and_fresh_mapping():
    registry = {"foo": {"1.0.0": {}}}
    reqs = {"foo": "==1.0.0"}
    reg_copy = {k: dict(v) for k, v in registry.items()}
    reqs_copy = dict(reqs)
    res = resolve(registry, reqs)
    assert registry == reg_copy
    assert reqs == reqs_copy
    assert res is not registry
    assert isinstance(res, dict)


def test_no_solution_raises_value_error():
    registry = {"foo": {"1.0.0": {}}}
    requirements = {"foo": "==2.0.0"}
    with pytest.raises(ValueError):
        resolve(registry, requirements)


@pytest.mark.parametrize(
    "v1,v2,op,expected",
    [
        ("1.2.3", "1.2.3", "==", True),
        ("1.2.3", "1.2.4", "==", False),
        ("1.2.3", "1.2.4", "!=", True),
        ("1.2.3", "1.2.3", "!=", False),
        ("1.2.3", "1.2.4", "<", True),
        ("1.2.4", "1.2.3", "<", False),
        ("1.2.3", "1.2.3", "<=", True),
        ("1.2.3", "1.2.4", "<=", True),
        ("1.2.4", "1.2.3", ">", True),
        ("1.2.3", "1.2.4", ">", False),
        ("1.2.3", "1.2.3", ">=", True),
        ("1.2.4", "1.2.3", ">=", True),
        ("1.2.3", "1.2.3", "^", True),
        ("1.3.0", "1.2.3", "^", True),
        ("2.0.0", "1.2.3", "^", False),
        ("0.1.2", "0.1.2", "^", True),
        ("0.1.3", "0.1.2", "^", False),
        ("0.0.0", "0.0.0", "^", True),
        ("0.0.1", "0.0.0", "^", True),
        ("0.1.0", "0.0.0", "^", False),
    ],
)
def test_version_constraints(v1, v2, op, expected):
    op_str = f"{op}{v1}" if op != "^" else f"^{v1}"
    registry = {"pkg": {v2: {}}}
    if expected:
        res = resolve(registry, {"pkg": op_str})
        assert res == {"pkg": v2}
    else:
        with pytest.raises(ValueError):
            resolve(registry, {"pkg": op_str})


def test_caret_operator_edge_cases():
    registry = {"foo": {"0.1.2": {}, "0.1.9": {}, "0.2.0": {}, "0.0.3": {}, "0.0.4": {}}}
    assert resolve(registry, {"foo": "^0.1.2"}) == {"foo": "0.1.9"}
    with pytest.raises(ValueError):
        resolve(registry, {"foo": "^0.2.0"})


def test_virtual_packages_and_providers():
    registry = {
        "providerA": {"1.0.0": {"provides": {"virt": "1.0.0"}}},
        "providerB": {"2.0.0": {"provides": {"virt": "1.5.0"}}},
    }
    res = resolve(registry, {"virt": ">=1.0.0"})
    assert res == {"providerB": "2.0.0"}


def test_conflicts_real_and_advertised():
    registry = {
        "a": {"1.0.0": {"conflicts": {"b": "==1.0.0"}}},
        "b": {"1.0.0": {}},
    }
    with pytest.raises(ValueError):
        resolve(registry, {"a": "==1.0.0", "b": "==1.0.0"})


def test_cycles_allowed():
    registry = {
        "a": {"1.0.0": {"requires": {"b": ">=1.0.0"}}},
        "b": {"1.0.0": {"requires": {"a": ">=1.0.0"}}},
    }
    res = resolve(registry, {"a": ">=1.0.0"})
    assert res == {"a": "1.0.0", "b": "1.0.0"}


def test_search_semantics_tie_breaking():
    registry = {
        "alpha": {"1.0.0": {"provides": {"v": "1.0.0"}}, "2.0.0": {"provides": {"v": "1.0.0"}}},
        "beta": {"1.0.0": {"provides": {"v": "1.0.0"}}},
    }
    res = resolve(registry, {"v": "==1.0.0"})
    assert res == {"alpha": "2.0.0"}
