"""The linter on the two stored exports: every planted violation is found, the clean copy has none."""

# Every planted violation of fixtures/workspace_bad: (rule ID, file, line)
EXPECTED_BAD = [
    ("DQ-01", "config/gold_table.csv", 4),     # fact_delivery: no check at all
    ("DQ-01", "config/gold_table.csv", 5),     # dim_material: only an inactive check
    ("LAY-01", "config/load_table.csv", 2),    # KNA1 filtered on LAND1
    ("LAY-01", "config/load_table.csv", 4),    # VBAK filtered on ERDAT
    ("CFG-02", "config/load_table.csv", 5),    # VBAP: a batch owner and an intraday owner
    ("CFG-02", "config/load_table.csv", 8),    # LIKP: no owner
    ("NAM-01", "fabric/nb_BuildCustomer.Notebook/.platform", 3),
    ("NAM-01", "fabric/pl_deliveries.DataPipeline/.platform", 3),
    ("DEP-01", "fabric/pl_load_sales.DataPipeline/pipeline-content.json", 53),
    ("LAY-04", "fabric/sm_sales.SemanticModel/definition/tables/dim_customer.tmdl", 16),
    ("LAY-04", "fabric/sm_sales.SemanticModel/definition/tables/fact_sales_order.tmdl", 22),
]


def as_triples(findings):
    """Findings as sorted (rule ID, file, line) triples, for exact comparison."""
    triples = []
    for finding in findings:
        triples.append((finding.rule_id, finding.file, finding.line))
    return sorted(triples)


def test_clean_copy_has_no_findings(linter, clean_workspace):
    assert linter.lint_workspace(clean_workspace) == []


def test_bad_copy_gives_exactly_the_planted_violations(linter, bad_workspace):
    findings = linter.lint_workspace(bad_workspace)

    assert as_triples(findings) == sorted(EXPECTED_BAD)


def test_every_automated_rule_is_planted_at_least_once(linter, bad_workspace):
    found_rules = set()
    for finding in linter.lint_workspace(bad_workspace):
        found_rules.add(finding.rule_id)

    assert found_rules == set(linter.AUTOMATED_RULES)


def test_findings_name_the_offending_value(linter, bad_workspace, planted_id):
    messages = [finding.message for finding in linter.lint_workspace(bad_workspace)]

    assert any(planted_id in message for message in messages)
    assert any("LAND1 = 'DE'" in message for message in messages)
    assert any("pl_load_sales, pl_load_sales_intraday" in message for message in messages)
    assert any("'Customer Label'" in message for message in messages)


def test_stored_bad_copy_holds_no_real_guid(linter, sample_dir):
    # The repository copy carries a marker, not a GUID, so it passes the push scan itself.
    stored = sample_dir / "fixtures" / "workspace_bad"
    rules = [finding.rule_id for finding in linter.lint_workspace(stored)]

    assert "DEP-01" not in rules
    assert len(rules) == len(EXPECTED_BAD) - 1


def test_main_prints_one_line_per_finding_and_fails(linter, bad_workspace, capsys):
    exit_code = linter.main([str(bad_workspace)])
    lines = capsys.readouterr().out.splitlines()

    assert exit_code == 1
    assert lines[-1] == "Findings: %d" % len(EXPECTED_BAD)
    assert "LAY-01 config/load_table.csv:2 KNA1 (SYS_A) has a row filter: LAND1 = 'DE'" in lines


def test_main_passes_on_the_clean_copy(linter, clean_workspace, capsys):
    exit_code = linter.main([str(clean_workspace)])

    assert exit_code == 0
    assert capsys.readouterr().out.strip() == "Findings: 0"
