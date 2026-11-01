from scripts import check_licenses


def entries(*pairs):
    return [{"Name": n, "Version": "1.0", "License": lic} for n, lic in pairs]


def test_permissive_licenses_pass():
    bad, warn = check_licenses.classify(
        entries(
            ("a", "MIT License"),
            ("b", "BSD-3-Clause"),
            ("c", "Apache Software License"),
            ("d", "Mozilla Public License 2.0 (MPL 2.0)"),
        )
    )
    assert bad == [] and warn == []


def test_gpl_and_agpl_fail():
    bad, _ = check_licenses.classify(
        entries(
            ("a", "GNU General Public License v3 (GPLv3)"),
            ("b", "GNU Affero General Public License v3"),
            ("c", "AGPL-3.0"),
            ("d", "GPL-2.0-only"),
        )
    )
    assert [e["Name"] for e in bad] == ["a", "b", "c", "d"]


def test_lgpl_is_a_warning_not_a_failure():
    bad, warn = check_licenses.classify(
        entries(("a", "GNU Lesser General Public License v3 (LGPLv3)"))
    )
    assert bad == [] and [e["Name"] for e in warn] == ["a"]


def test_unknown_license_is_a_warning():
    bad, warn = check_licenses.classify(entries(("a", "UNKNOWN")))
    assert bad == [] and len(warn) == 1


def test_compound_license_with_gpl_fails():
    bad, _ = check_licenses.classify(entries(("a", "MIT OR GPL-3.0-only")))
    assert len(bad) == 1


def test_main_uses_injected_lister():
    assert check_licenses.main([], lister=lambda: entries(("a", "MIT"))) == 0
    assert check_licenses.main([], lister=lambda: entries(("a", "AGPL-3.0"))) == 1
