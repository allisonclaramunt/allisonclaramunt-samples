"""One check at a time, on small hand-made exports: what each rule flags and what it lets through."""

import pytest

LOAD_HEADER = "load_id,source_system,source_table,load_mode,row_filter,owner_pipeline,is_active\n"
GOLD_HEADER = "table_name,subject_area,is_active\n"
DQ_HEADER = "check_id,target_table,check_type,check_rule,is_active\n"


def triples(findings):
    """Findings as (rule ID, file, line). Example: [("LAY-01", "config/load_table.csv", 2)]."""
    return [(f.rule_id, f.file, f.line) for f in findings]


# ---------------------------------------------------------------------------
# NAM-01
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "name, item_type",
    [
        ("nb_load_sales", "Notebook"),
        ("nb_build_dim_customer", "Notebook"),
        ("pl_load_sales_intraday", "DataPipeline"),
        ("sm_sales", "SemanticModel"),
        ("lh_gold", "Lakehouse"),
    ],
)
def test_good_names_pass(linter, name, item_type):
    assert linter.name_problems(name, item_type) == []


@pytest.mark.parametrize(
    "name, item_type, expected",
    [
        ("nb_LoadSales", "Notebook", "lowercase snake case"),
        ("pl_sales", "DataPipeline", "pl_<verb>_<thing>"),
        ("load_sales", "Notebook", "must start with 'nb_'"),
        ("pl_load_sales", "Notebook", "must start with 'nb_'"),
        ("nb_load__sales", "Notebook", "lowercase snake case"),
        ("env_shared", "Environment", "without a naming rule"),
    ],
)
def test_bad_names_are_explained(linter, name, item_type, expected):
    problems = linter.name_problems(name, item_type)

    assert len(problems) >= 1
    assert any(expected in problem for problem in problems)


def test_display_name_must_equal_folder_name(linter, make_workspace, platform):
    root = make_workspace({
        "fabric/pl_load_sales.DataPipeline/.platform": platform(
            "DataPipeline", "pl_load_sales_copy", "00000000-0000-0000-0000-000000011901"),
    })

    findings = linter.check_item_names(root)

    assert triples(findings) == [("NAM-01", "fabric/pl_load_sales.DataPipeline/.platform", 3)]
    assert "pl_load_sales_copy" in findings[0].message


# ---------------------------------------------------------------------------
# LAY-04
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "line, expected",
    [
        ("\tcolumn margin = [net_amount] - [cost_amount]", "margin"),
        ("\tcolumn 'Customer Label' = [customer_code] & \" \" & [customer_name]", "'Customer Label'"),
        ("\tcolumn 'Net = Gross' = [gross_amount]", "'Net = Gross'"),
        ("\tcolumn net_amount", None),
        ("\tcolumn 'Net = Gross'", None),
        ("\tmeasure 'Net Amount' = SUM(fact_sales_order[net_amount])", None),
        ("\t\tsourceColumn: net_amount", None),
    ],
)
def test_calculated_column_lines(linter, line, expected):
    assert linter.calculated_column_name(line) == expected


def test_only_semantic_model_files_are_read(linter, make_workspace, platform):
    # A .tmdl-looking file inside a notebook folder is not a model file
    root = make_workspace({
        "fabric/nb_load_sales.Notebook/.platform": platform("Notebook", "nb_load_sales", "00000000-0000-0000-0000-000000011901"),
        "fabric/nb_load_sales.Notebook/notes.tmdl": "column x = 1\n",
        "fabric/sm_sales.SemanticModel/.platform": platform("SemanticModel", "sm_sales", "00000000-0000-0000-0000-000000011902"),
        "fabric/sm_sales.SemanticModel/definition/tables/t.tmdl": "table t\n\n\tcolumn y = 2\n",
    })

    findings = linter.check_calculated_columns(root)

    assert triples(findings) == [("LAY-04", "fabric/sm_sales.SemanticModel/definition/tables/t.tmdl", 3)]


# ---------------------------------------------------------------------------
# LAY-01
# ---------------------------------------------------------------------------

def test_blank_or_spaces_only_filter_passes_and_inactive_filter_is_flagged(linter, make_workspace):
    root = make_workspace({
        "config/load_table.csv": LOAD_HEADER
        + "1,SYS_A,KNA1,FULL,,pl_load_sales,1\n"
        + "2,SYS_B,KNA1,FULL,   ,pl_load_sales,1\n"
        + "3,SYS_A,MARA,FULL,MTART = 'FERT',pl_load_material,0\n",
    })

    findings = linter.check_bronze_row_filters(root)

    # An inactive row still counts: it can be switched on without anybody reading it again
    assert triples(findings) == [("LAY-01", "config/load_table.csv", 4)]


def test_csv_lines_follow_quoted_multi_line_fields(linter, make_workspace):
    root = make_workspace({
        "config/load_table.csv": LOAD_HEADER
        + '1,SYS_A,KNA1,FULL,"LAND1 = \'DE\'\nAND KTOKD = \'0001\'",pl_load_sales,1\n'
        + "2,SYS_A,VBAK,DELTA,ERDAT >= '20240101',pl_load_sales,1\n",
    })

    lines = [finding.line for finding in linter.check_bronze_row_filters(root)]

    # The first row spans lines 2 and 3 and is reported where it starts
    assert lines == [2, 4]


# ---------------------------------------------------------------------------
# DQ-01
# ---------------------------------------------------------------------------

def test_dq_coverage_ignores_case_inactive_tables_and_counts_only_active_checks(linter, make_workspace):
    root = make_workspace({
        "config/gold_table.csv": GOLD_HEADER
        + "dim_customer,sales,1\n"
        + "fact_sales_order,sales,1\n"
        + "dim_material,logistics,1\n"
        + "dim_old_channel,sales,0\n",
        "config/dq_check.csv": DQ_HEADER
        + "1,DIM_CUSTOMER,unique_key,customer_code,1\n"
        + "2,fact_sales_order,unique_key,order item,0\n"
        + "3,fact_sales_order,known_key,sk_customer,1\n"
        + "4,dim_material,unique_key,material_code,0\n",
    })

    findings = linter.check_gold_dq_coverage(root)

    assert triples(findings) == [("DQ-01", "config/gold_table.csv", 4)]
    assert "dim_material" in findings[0].message


def test_no_dq_register_at_all_flags_every_active_gold_table(linter, make_workspace):
    root = make_workspace({"config/gold_table.csv": GOLD_HEADER + "dim_customer,sales,1\nfact_sales_order,sales,1\n"})

    assert [f.line for f in linter.check_gold_dq_coverage(root)] == [2, 3]


# ---------------------------------------------------------------------------
# CFG-02
# ---------------------------------------------------------------------------

def test_same_owner_on_several_rows_is_one_owner(linter, make_workspace):
    # Each system's table is its own source table; repeating the same owner is fine
    root = make_workspace({
        "config/load_table.csv": LOAD_HEADER
        + "1,SYS_A,KNA1,FULL,,pl_load_sales,1\n"
        + "2,SYS_B,KNA1,FULL,,pl_load_customers,1\n"
        + "3,sys_a,kna1,FULL,,pl_load_sales,1\n",
    })

    assert linter.check_source_owners(root) == []


def test_two_owners_and_no_owner_are_flagged_inactive_rows_ignored(linter, make_workspace):
    root = make_workspace({
        "config/load_table.csv": LOAD_HEADER
        + "1,SYS_A,VBAP,DELTA,,pl_load_sales,1\n"
        + "2,SYS_A,LIKP,DELTA,,,1\n"
        + "3,SYS_A,VBAP,INTRADAY,,pl_load_sales_intraday,1\n"
        + "4,SYS_A,EKKO,DELTA,,pl_load_purchasing,1\n"
        + "5,SYS_A,EKKO,DELTA,,pl_load_purchasing_old,0\n",
    })

    findings = linter.check_source_owners(root)

    assert triples(findings) == [
        ("CFG-02", "config/load_table.csv", 2),
        ("CFG-02", "config/load_table.csv", 3),
    ]
    assert "2 owner pipelines" in findings[0].message
    assert "no owner pipeline" in findings[1].message


def test_empty_export_has_no_findings(linter, make_workspace):
    assert linter.lint_workspace(make_workspace({})) == []
