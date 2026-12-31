from octryx_code_intelligence.historical_insights import historical_insights
from octryx_code_intelligence.revision_evidence import CommitIndex


def test_archived_lineage_gives_one_history_row_per_reference():
    location = ("app", "a"*40, "db.sql")
    references = ["#7", "APP-12", "owner/repo#7", "APP-12"]
    records = {location: [
        dict(commit=location[1], basis="first_parent", references=references),
        dict(commit=location[1], basis="file_history", references=["APP-12"]),
    ]}
    rows = historical_insights(records)
    assert [(x["kind"], x["ticket"]) for x in rows] == [
        ("history", "APP-12"), ("history", "owner/repo#7"), ("history", "#7")
    ]
    records[location] = [dict(commit=location[1], basis="file_history")]
    (row,) = historical_insights(records)
    assert "ticket" not in row


def test_exact_history_includes_check_and_only_unambiguous_pins():
    source, target = ("app", "f"*40, "v.yml"), ("lib", "a"*40, "db.sql")
    records = {
        source: [dict(commit=source[1], basis="first_parent", pins=["aaaaaaa"])],
        target: [dict(commit=target[1], basis="first_parent", checks=["sql_index"], references=["APP-12"])],
    }
    rows = historical_insights(records)
    assert [x["related_path"] for x in rows if x["kind"] == "revision_link"] == ["db.sql"]
    assert {x["code"] for x in rows if x["kind"] == "check"} == {"sql_index", "deployment_pin"}
    assert any(x.get("ticket") == "APP-12" for x in rows)
    assert not historical_insights({("other", "b"*40, "db.sql"): records[target]})
    universe = CommitIndex(["aaaaaaa"])
    universe.add("lib", target[1])
    universe.add("unreviewed", target[1])
    assert not any(x["kind"] == "revision_link" for x in historical_insights(records, universe))
    records["fork", target[1], "other.sql"] = records[target]
    assert not any(x["kind"] == "revision_link" for x in historical_insights(records))
