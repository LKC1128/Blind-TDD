import unittest
from solution import resolve


class TestPackageResolution(unittest.TestCase):
    def test_basic_resolution(self):
        registry = {
            "foo": {
                "1.0.0": {"requires": {"bar": ">=1.0.0"}},
                "2.0.0": {"requires": {"bar": ">=2.0.0"}},
            },
            "bar": {
                "1.0.0": {},
                "2.0.0": {},
            },
        }
        requirements = {"foo": ">=1.0.0"}
        result = resolve(registry, requirements)
        self.assertEqual(result, {"foo": "2.0.0", "bar": "2.0.0"})

    def test_virtual_packages(self):
        registry = {
            "providerA": {
                "1.0.0": {"provides": {"python": "3.8.0"}},
            },
            "providerB": {
                "2.0.0": {"provides": {"python": "3.9.0"}},
            },
        }
        requirements = {"python": ">=3.8.0"}
        result = resolve(registry, requirements)
        self.assertEqual(result, {"providerB": "2.0.0"})

    def test_constraints_and_operators(self):
        registry = {
            "pkg": {
                "1.2.2": {},
                "1.2.3": {},
                "1.3.0": {},
                "2.0.0": {},
            }
        }
        requirements = {"pkg": "^1.2.3"}
        result = resolve(registry, requirements)
        self.assertEqual(result, {"pkg": "1.3.0"})

    def test_conflicts(self):
        registry = {
            "a": {
                "1.0.0": {"conflicts": {"b": "==1.0.0"}},
            },
            "b": {
                "1.0.0": {},
            },
        }
        requirements = {"a": "1.0.0", "b": "1.0.0"}
        with self.assertRaises(ValueError):
            resolve(registry, requirements)

    def test_missing_package(self):
        with self.assertRaises(ValueError):
            resolve({}, {"missing": "1.0.0"})

    def test_version_comparison_and_operators(self):
        registry = {
            "lib": {
                "0.0.0": {},
                "0.0.3": {},
                "0.3.0": {},
                "1.0.0": {},
                "1.2.3": {},
                "2.0.0": {},
            }
        }
        self.assertEqual(resolve(registry, {"lib": "*"}), {"lib": "2.0.0"})
        self.assertEqual(resolve(registry, {"lib": "==1.2.3"}), {"lib": "1.2.3"})
        registry_few = {"lib": {"1.0.0": {}, "2.0.0": {}}}
        self.assertEqual(resolve(registry_few, {"lib": "!=1.0.0"}), {"lib": "2.0.0"})
        self.assertEqual(resolve(registry, {"lib": "<1.0.0"}), {"lib": "0.3.0"})
        self.assertEqual(resolve(registry, {"lib": "<=1.0.0"}), {"lib": "1.0.0"})
        self.assertEqual(resolve(registry, {"lib": ">1.2.3"}), {"lib": "2.0.0"})
        self.assertEqual(resolve(registry, {"lib": ">=1.2.3"}), {"lib": "2.0.0"})
        self.assertEqual(resolve(registry, {"lib": "^1.2.3"}), {"lib": "1.2.3"})
        reg_zero = {"lib": {"0.2.3": {}, "0.2.5": {}, "0.3.0": {}}}
        self.assertEqual(resolve(reg_zero, {"lib": "^0.2.3"}), {"lib": "0.2.5"})
        reg_triple_zero = {"lib": {"0.0.3": {}, "0.0.4": {}}}
        self.assertEqual(resolve(reg_triple_zero, {"lib": "^0.0.3"}), {"lib": "0.0.3"})

    def test_conjunctions_and_spaces(self):
        registry = {
            "lib": {
                "1.0.0": {},
                "1.5.0": {},
                "2.0.0": {},
            }
        }
        requirements = {"lib": " >= 1.0.0 , < 2.0.0 "}
        self.assertEqual(resolve(registry, requirements), {"lib": "1.5.0"})

    def test_case_sensitive_and_disjoint_namespaces(self):
        registry = {
            "Pkg": {
                "1.0.0": {"provides": {"pkg": "1.0.0"}},
            }
        }
        res = resolve(registry, {"pkg": "==1.0.0"})
        self.assertEqual(res, {"Pkg": "1.0.0"})

    def test_virtual_sorting_order(self):
        registry = {
            "beta": {
                "2.0.0": {"provides": {"virt": "1.0.0"}},
                "1.0.0": {"provides": {"virt": "1.0.0"}},
            },
            "alpha": {
                "1.0.0": {"provides": {"virt": "1.0.0"}},
            },
            "gamma": {
                "3.0.0": {"provides": {"virt": "2.0.0"}},
            },
        }
        res = resolve(registry, {"virt": "==1.0.0"})
        self.assertEqual(res, {"alpha": "1.0.0"})

    def test_conflicts_with_advertised_versions(self):
        registry = {
            "provider": {
                "1.0.0": {
                    "provides": {"virt": "1.0.0"},
                    "conflicts": {"other": "==1.0.0"},
                },
            },
            "other": {
                "1.0.0": {},
            },
        }
        with self.assertRaises(ValueError):
            resolve(registry, {"virt": "1.0.0", "other": "1.0.0"})

    def test_cycles_allowed(self):
        registry = {
            "a": {
                "1.0.0": {"requires": {"b": "1.0.0"}},
            },
            "b": {
                "1.0.0": {"requires": {"a": "1.0.0"}},
            },
        }
        res = resolve(registry, {"a": "1.0.0"})
        self.assertEqual(res, {"a": "1.0.0", "b": "1.0.0"})

    def test_unsuccessful_branch_backtracking(self):
        registry = {
            "foo": {
                "2.0.0": {"requires": {"bar": "==2.0.0"}},
                "1.0.0": {"requires": {"bar": "==1.0.0"}},
            },
            "bar": {
                "1.0.0": {},
            },
        }
        res = resolve(registry, {"foo": ">=1.0.0"})
        self.assertEqual(res, {"foo": "1.0.0", "bar": "1.0.0"})

    def test_metadata_optional(self):
        registry = {
            "pkg": {
                "1.0.0": {},
            }
        }
        res = resolve(registry, {"pkg": "1.0.0"})
        self.assertEqual(res, {"pkg": "1.0.0"})


if __name__ == "__main__":
    unittest.main()
