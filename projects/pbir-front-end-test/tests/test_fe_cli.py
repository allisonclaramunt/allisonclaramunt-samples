"""The command line: exit codes, the printed findings and the plan summary."""

from pathlib import Path

SAMPLE = Path(__file__).resolve().parents[1]
CLEAN = str(SAMPLE / "fabric" / "rep_plant_output.Report")
DEFECTS = str(SAMPLE / "tests" / "fixtures" / "rep_plant_output_defects.Report")
MODEL = str(SAMPLE / "fabric" / "sm_plant_output.SemanticModel")


def test_clean_report_exits_0(fe, capsys):
    assert fe.main([CLEAN]) == 0
    out = capsys.readouterr().out
    assert "Findings: 0" in out
    assert "  total           47" in out


def test_defects_report_exits_1_and_names_each_visual(fe, capsys):
    assert fe.main([DEFECTS]) == 1
    out = capsys.readouterr().out
    assert "Findings: 9" in out
    assert "BUTTON     home / btn_material_overview: opens page 'material_overview', which does not exist" in out
    assert "TAB        page_1: the tab 'Page 1' is an empty page" in out


def test_a_missing_model_exits_2(fe, tmp_path, capsys):
    assert fe.main([CLEAN, "--model", str(tmp_path)]) == 2
    assert "MODEL not found" in capsys.readouterr().out


def test_the_model_can_be_given_explicitly_and_the_plan_written(fe, tmp_path, capsys):
    plan = tmp_path / "plan.csv"
    assert fe.main([CLEAN, "--model", MODEL, "--plan", str(plan)]) == 0
    assert plan.read_text(encoding="utf-8").startswith("number,kind,page,item,action,result")


def test_findings_are_grouped_by_check(fe):
    lines = fe.format_findings([fe.finding("tab", "page_1", "", "b"), fe.finding("field", "home", "v", "a")])
    assert lines == ["FIELD      home / v: a", "TAB        page_1: b", "Findings: 2"]
