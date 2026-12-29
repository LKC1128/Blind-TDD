import pytest
from solution import resolve

def test_empty_registry_and_requirements():
    assert resolve({}, {}) == {}

def test_missing_package_raises_value_error():
    with pytest.raises(ValueError):
        resolve({}, {"foo": "*"})

def test_version_canonicalization_and_comparison():
    registry = {
        "foo": {
            "1.0.0": {},
            "1.9.0": {},
            "1.10.0": {},
            "2.0.0": {}
        }
    }
    assert resolve(registry, {"foo": ">1.9.0"}) == {"foo": "1.10.0"}

def test_caret_constraint():
    registry = {
        "foo": {
            "1.2.3": {},
            "1.5.0": {},
            "2.0.0": {}
        }
    }
    assert resolve(registry, {"foo": "^1.2.3"}) == {"foo": "1.5.0"}
    with pytest.raises(ValueError):
        resolve(registry, {"foo": "^1.5.0"})

def test_virtual_packages_and_providers():
    registry = {
        "provA": {
            "1.0.0": {
                "provides": {"virt": "1.0.0"}
            }
        },
        "provB": {
            "2.0.0": {
                "provides": {"virt": "2.0.0"}
            }
        }
    }
    assert resolve(registry, {"virt": "==1.0.0"}) == {"provA": "1.0.0"}
    assert resolve(registry, {"virt": "==2.0.0"}) == {"provB": "2.0.0"}

def test_conflicts():
    registry = {
        "a": {
            "1.0.0": {
                "conflicts": {"b": "==1.0.0"}
            }
        },
        "b": {
            "1.0.0": {}
        }
    }
    with pytest.raises(ValueError):
        resolve(registry, {"a": "==1.0.0", "b": "==1.0.0"})

def test_cycles():
    registry = {
        "a": {
            "1.0.0": {
                "requires": {"b": "==1.0.0"}
            }
        },
        "b": {
            "1.0.0": {
                "requires": {"a": "==1.0.0"}
            }
        }
    }
    assert resolve(registry, {"a": "==1.0.0"}) == {"a": "1.0.0", "b": "1.0.0"}
