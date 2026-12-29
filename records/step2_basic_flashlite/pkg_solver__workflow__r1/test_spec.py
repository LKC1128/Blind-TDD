import pytest
from solution import resolve


def test_basic_resolution():
    registry = {
        "foo": {
            "1.0.0": {},
            "1.1.0": {},
        }
    }
    requirements = {"foo": ">=1.0.0"}
    res = resolve(registry, requirements)
    assert res == {"foo": "1.1.0"}


def test_no_solution_raises_value_error():
    registry = {
        "foo": {
            "1.0.0": {},
        }
    }
    requirements = {"foo": ">=2.0.0"}
    with pytest.raises(ValueError):
        resolve(registry, requirements)


@pytest.mark.parametrize(
    "registry,requirements,expected",
    [
        # Operator test: == != < <= > >= *
        (
            {"pkg": {"1.0.0": {}, "1.1.0": {}, "2.0.0": {}}},
            {"pkg": "==1.1.0"},
            {"pkg": "1.1.0"},
        ),
        (
            {"pkg": {"1.0.0": {}, "1.1.0": {}}},
            {"pkg": "!=1.1.0"},
            {"pkg": "1.0.0"},
        ),
        (
            {"pkg": {"1.0.0": {}, "1.1.0": {}, "2.0.0": {}}},
            {"pkg": "<2.0.0,>1.0.0"},
            {"pkg": "1.1.0"},
        ),
        (
            {"pkg": {"1.0.0": {}, "1.1.0": {}}},
            {"pkg": "<=1.0.0"},
            {"pkg": "1.0.0"},
        ),
        (
            {"pkg": {"1.0.0": {}, "1.1.0": {}}},
            {"pkg": ">=1.1.0"},
            {"pkg": "1.1.0"},
        ),
        (
            {"pkg": {"1.0.0": {}, "1.1.0": {}}},
            {"pkg": "*"},
            {"pkg": "1.1.0"},
        ),
    ],
)
def test_constraints_and_operators(registry, requirements, expected):
    assert resolve(registry, requirements) == expected


@pytest.mark.parametrize(
    "version,constraint,matches",
    [
        ("1.2.3", "^1.2.0", True),
        ("1.5.0", "^1.2.0", True),
        ("2.0.0", "^1.2.0", False),
        ("1.1.9", "^1.2.0", False),
        ("0.2.3", "^0.2.0", True),
        ("0.3.0", "^0.3.0", False),
        ("0.0.1", "^0.0.0", True),
        ("0.1.0", "^0.0.0", False),
    ],
)
def test_caret_operator(version, constraint, matches):
    registry = {"pkg": {version: {}}}
    if matches:
        assert resolve(registry, {"pkg": constraint}) == {"pkg": version}
    else:
        with pytest.raises(ValueError):
            resolve(registry, {"pkg": constraint})


def test_virtual_packages_and_provides():
    registry = {
        "realA": {
            "1.0.0": {"provides": {"virt": "1.0.0"}},
        },
        "realB": {
            "2.0.0": {"provides": {"virt": "2.0.0"}},
        },
    }
    # Search semantics: virtual names order by descending advertised version, then ascending real name
    res = resolve(registry, {"virt": ">=1.0.0"})
    assert res == {"realB": "2.0.0"}


def test_transitive_requirements_and_conflicts():
    registry = {
        "a": {
            "1.0.0": {"requires": {"b": ">=1.0.0"}},
        },
        "b": {
            "1.0.0": {"conflicts": {"c": "*"}},
            "2.0.0": {},
        },
        "c": {
            "1.0.0": {},
        },
    }
    # If b==1.0.0, conflicts with c. If root requires a, b>=1.0.0, c==1.0.0
    # b can be 2.0.0 avoiding conflict with c.
    requirements = {"a": "1.0.0", "c": "1.0.0"}
    res = resolve(registry, requirements)
    assert res == {"a": "1.0.0", "b": "2.0.0", "c": "1.0.0"}


def test_inputs_unmodified():
    registry = {"foo": {"1.0.0": {"requires": {"bar": "1.0.0"}}}, "bar": {"1.0.0": {}}}
    requirements = {"foo": ">=1.0.0"}
    reg_copy = {k: dict(v) for k, v in registry.items()}
    req_copy = dict(requirements)

    resolve(registry, requirements)
    assert registry == reg_copy
    assert requirements == req_copy


def test_cycles_allowed():
    registry = {
        "a": {"1.0.0": {"requires": {"b": "1.0.0"}}},
        "b": {"1.0.0": {"requires": {"a": "1.0.0"}}},
    }
    res = resolve(registry, {"a": "1.0.0"})
    assert res == {"a": "1.0.0", "b": "1.0.0"}


def test_search_order_and_ties():
    # Test descending version search order and ascending obligation queue order
    registry = {
        "apple": {"1.0.0": {}, "2.0.0": {}},
        "banana": {"1.0.0": {}, "2.0.0": {}},
    }
    # Root obligations in ascending name order -> apple then banana
    res = resolve(registry, {"banana": "*", "apple": "*"})
    assert res == {"apple": "2.0.0", "banana": "2.0.0"}
