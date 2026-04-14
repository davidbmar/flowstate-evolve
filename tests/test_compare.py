from flowstate_evolve.compare import compare_passes, metric_rows


def test_metric_rows_marks_improvements_by_direction():
    old = {
        "avg_score": 3,
        "pass_rate": 0,
        "total_turns": 10,
        "dimension_avgs": {"address_confirmation": 4},
        "layer_failures": {"fsm": 5},
    }
    new = {
        "avg_score": 4,
        "pass_rate": 1,
        "total_turns": 9,
        "dimension_avgs": {"address_confirmation": 5},
        "layer_failures": {"fsm": 3},
    }

    rows = metric_rows(old, new)

    verdicts = {r["metric"]: r["verdict"] for r in rows}
    assert verdicts["avg_score"] == "better"
    assert verdicts["total_turns"] == "better"
    assert verdicts["dimension.address_confirmation"] == "better"
    assert verdicts["failures.fsm"] == "better"


def test_compare_passes_loads_files(tmp_path):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    old.write_text('{"pass_number": 1, "avg_score": 1, "pass_rate": 0}')
    new.write_text('{"pass_number": 2, "avg_score": 2, "pass_rate": 0}')

    result = compare_passes(old, new)

    assert result["old_pass_number"] == 1
    assert result["new_pass_number"] == 2
    assert result["summary"]["avg_score_delta"] == 1
