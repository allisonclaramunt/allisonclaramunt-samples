"""The rules file and the linter agree: every rule marked "automated" has a check, and every check has a rule."""

import re

import pytest

RULE_ROW = re.compile(r"^\| ([A-Z]{2,3}-\d{2}) \|(.*)\|$")


def parse_rule_rows(text):
    """Rule rows of the catalogue as dicts {"id", "rule", "why", "check"}.

    Example: parse_rule_rows("| LAY-01 | Bronze ... | A filter ... | automated |") -> [{"id": "LAY-01", ...}]
    """
    rules = []
    for line in text.splitlines():
        match = RULE_ROW.match(line.strip())
        if match is None:
            continue
        cells = [cell.strip() for cell in match.group(2).split(" | ")]
        rules.append({"id": match.group(1), "rule": cells[0], "why": cells[1], "check": cells[2]})
    return rules


def parse_area_counts(text):
    """Rule count per prefix from the areas table. Example: {"LAY": 5, "NAM": 3, ...}."""
    counts = {}
    for match in re.finditer(r"^\| \[[^\]]+\]\(#[^)]+\) \| ([A-Z]+) \| (\d+) \|$", text, re.MULTILINE):
        counts[match.group(1)] = int(match.group(2))
    return counts


@pytest.fixture(scope="module")
def catalogue_text(sample_dir):
    return (sample_dir / "standards" / "architecture_rules.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def rules(catalogue_text):
    return parse_rule_rows(catalogue_text)


def test_rule_ids_are_unique(rules):
    ids = [rule["id"] for rule in rules]

    assert len(ids) == len(set(ids))


def test_catalogue_size(rules, catalogue_text):
    areas = parse_area_counts(catalogue_text)

    assert len(areas) == 8
    assert 20 <= len(rules) <= 32


def test_area_table_matches_the_rules(rules, catalogue_text):
    counted = {}
    for rule in rules:
        prefix = rule["id"].split("-")[0]
        counted[prefix] = counted.get(prefix, 0) + 1

    assert counted == parse_area_counts(catalogue_text)


def test_every_rule_has_a_reason_and_a_known_check(rules):
    for rule in rules:
        assert rule["rule"] != "" and rule["why"] != "", rule["id"]
        assert rule["check"] in ("automated", "review"), rule["id"]


def test_automated_rules_are_exactly_the_linter_checks(rules, linter):
    automated = set(rule["id"] for rule in rules if rule["check"] == "automated")

    assert automated == set(linter.AUTOMATED_RULES)


def test_every_check_has_a_registered_function(linter):
    # One function per automated rule, all run by lint_workspace
    assert len(linter.CHECKS) == len(linter.AUTOMATED_RULES)
