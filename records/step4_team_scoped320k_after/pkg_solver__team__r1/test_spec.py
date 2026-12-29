import unittest
from solution import resolve


class TestSpecComprehensive(unittest.TestCase):
    def test_version_comparison_and_operators(self):
        # Test ==, !=, <, <=, >, >=, *, and multi-clause conjunctions like ">=1.0.0, <2.0.0, !=1.5.0"
        registry = {
            "foo": {
                "1.0.0": {},
                "1.5.0": {},
                "1.9.9": {},
                "2.0.0": {},
            }
        }
        # ==
        self.assertEqual(resolve(registry, {"foo": "==1.5.0"}), {"foo": "1.5.0"})
        # !=
        self.assertEqual(resolve(registry, {"foo": "!=2.0.0, >=1.9.9"}), {"foo": "1.9.9"})
        # <, <=
        self.assertEqual(resolve(registry, {"foo": "<=1.0.0"}), {"foo": "1.0.0"})
        # >, >=
        self.assertEqual(resolve(registry, {"foo": ">1.9.9"}), {"foo": "2.0.0"})
        # Wildcard *
        self.assertEqual(resolve(registry, {"foo": "*"}), {"foo": "2.0.0"})
        # Multiple spaces and comma-separated
        self.assertEqual(resolve(registry, {"foo": " >= 1.0.0 , < 2.0.0 "}), {"foo": "1.9.9"})

    def test_caret_semantics_detailed(self):
        # ^1.2.3 -> >=1.2.3, <2.0.0
        # ^0.2.3 -> >=0.2.3, <0.3.0
        # ^0.0.3 -> >=0.0.3, <0.0.4
        # ^0.0.0 -> >=0.0.0, <0.0.1 (or similar first nonzero / last component rule: "incrementing the first nonzero component (last component for all zeros) and resetting following components to zero")
        registry = {
            "foo": {
                "1.2.3": {},
                "1.9.9": {},
                "2.0.0": {},
            },
            "bar": {
                "0.2.3": {},
                "0.2.9": {},
                "0.3.0": {},
            },
            "baz": {
                "0.0.3": {},
                "0.0.4": {},
            },
            "qux": {
                "0.0.0": {},
                "0.0.1": {},
            }
        }
        self.assertEqual(resolve(registry, {"foo": "^1.2.3"}), {"foo": "1.9.9"})
        self.assertEqual(resolve(registry, {"bar": "^0.2.3"}), {"bar": "0.2.9"})
        self.assertEqual(resolve(registry, {"baz": "^0.0.3"}), {"baz": "0.0.3"})
        self.assertEqual(resolve(registry, {"qux": "^0.0.0"}), {"qux": "0.0.0"})

    def test_numeric_version_comparison_edge_cases(self):
        # Numerical comparison: 1.10.0 > 1.9.0 (not lexicographical)
        registry = {
            "foo": {
                "1.9.0": {},
                "1.10.0": {},
            }
        }
        self.assertEqual(resolve(registry, {"foo": ">1.9.0"}), {"foo": "1.10.0"})

    def test_missing_names_and_empty_registry(self):
        registry = {}
        with self.assertRaises(ValueError):
            resolve(registry, {"foo": "1.0.0"})

        registry2 = {"foo": {"1.0.0": {}}}
        with self.assertRaises(ValueError):
            resolve(registry2, {"bar": "1.0.0"})

    def test_dependencies_and_obligations_order(self):
        # "For each compatible addition append its requirements in ascending name order to the end of the pending queue."
        # Root obligations in ascending name order.
        registry = {
            "b-pkg": {
                "1.0.0": {"requires": {"dep2": ">=1.0.0"}}
            },
            "a-pkg": {
                "1.0.0": {"requires": {"dep1": ">=1.0.0"}}
            },
            "dep1": {"1.0.0": {}},
            "dep2": {"1.0.0": {}},
        }
        # Root requirements: {"b-pkg": "1.0.0", "a-pkg": "1.0.0"}
        # Ascending root obligations order: a-pkg then b-pkg.
        result = resolve(registry, {"b-pkg": "==1.0.0", "a-pkg": "==1.0.0"})
        self.assertIn("a-pkg", result)
        self.assertIn("b-pkg", result)
        self.assertIn("dep1", result)
        self.assertIn("dep2", result)

    def test_virtual_packages_tie_breaking(self):
        # "For virtual names order by descending advertised version, then ascending real name, then descending real version."
        registry = {
            "beta-provider": {
                "2.0.0": {"provides": {"virt": "2.0.0"}},
                "1.0.0": {"provides": {"virt": "2.0.0"}},
            },
            "alpha-provider": {
                "2.0.0": {"provides": {"virt": "2.0.0"}},
            },
            "top-provider": {
                "3.0.0": {"provides": {"virt": "3.0.0"}},
            }
        }
        # Advertised versions: 3.0.0 (top-provider) vs 2.0.0 (alpha-provider, beta-provider).
        # 3.0.0 comes first because descending advertised version.
        result = resolve(registry, {"virt": "==2.0.0"})
        # For 2.0.0: alpha-provider (real name 'alpha-provider' < 'beta-provider') should win over beta-provider 2.0.0 due to ascending real name tie breaker.
        self.assertEqual(result, {"alpha-provider": "2.0.0"})

    def test_conflicts_between_packages(self):
        # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
        registry = {
            "foo": {
                "1.0.0": {
                    "conflicts": {"bar": "==1.0.0"}
                }
            },
            "bar": {
                "1.0.0": {}
            },
            "baz": {
                "1.0.0": {}
            }
        }
        # foo conflicts with bar 1.0.0. If we require foo and bar, resolution fails.
        with self.assertRaises(ValueError):
            resolve(registry, {"foo": "==1.0.0", "bar": "==1.0.0"})

        # But if bar is not required or can be avoided, or if we require baz instead, it works.
        self.assertEqual(resolve(registry, {"foo": "==1.0.0", "baz": "==1.0.0"}), {"foo": "1.0.0", "baz": "==1.0.0".replace("==", "")}) # wait, requirement value format: "==1.0.0" or "1.0.0"? Spec says: "requires and conflicts map names to constraints, as does the root requirements dictionary." Wait, constraint parser should handle "1.0.0" or "==1.0.0". Let's test with valid constraint strings.
        self.assertEqual(resolve(registry, {"foo": "==1.0.0", "baz": "*"}), {"foo": "1.0.0", "baz": "1.0.0"})

    def test_cycles_allowed(self):
        # "Cycles are allowed if all obligations hold."
        registry = {
            "a": {
                "1.0.0": {"requires": {"b": "==1.0.0"}}
            },
            "b": {
                "1.0.0": {"requires": {"a": "==1.0.0"}}
            }
        }
        result = resolve(registry, {"a": "==1.0.0"})
        self.assertEqual(result, {"a": "1.0.0", "b": "1.0.0"})

    def test_immutability_of_inputs(self):
        registry = {
            "foo": {
                "1.0.0": {"requires": {"bar": ">=1.0.0"}, "conflicts": {"baz": "1.0.0"}, "provides": {"v": "1.0.0"}}
            },
            "bar": {"1.0.0": {}}
        }
        requirements = {"foo": ">=1.0.0"}

        import copy
        reg_copy = copy.deepcopy(registry)
        req_copy = copy.deepcopy(requirements)

        try:
            resolve(registry, requirements)
        except Exception:
            pass

        self.assertEqual(registry, reg_copy)
        self.assertEqual(requirements, req_copy)


if __name__ == "__main__":
    unittest.main()
