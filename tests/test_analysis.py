import analysis


def test_view_answers_business_question(conn, seeded):
    df = analysis.sql_instructor_improvement(conn)
    top = df.iloc[0]
    assert top["instructor_id"] == seeded["instructor_a"]
    assert top["avg_improvement"] == 25.0
    assert df.iloc[1]["avg_improvement"] == 10.0


def test_sql_and_pandas_agree(conn, seeded):
    check = analysis.cross_check(analysis.sql_instructor_improvement(conn),
                                 analysis.pandas_instructor_improvement(conn))
    assert len(check) == 2
    assert check["match"].all()


def test_index_changes_query_plan(conn, seeded):
    report = analysis.index_demo(conn)
    before, after = report.split("AFTER index:")
    assert "SCAN enrollment" in before
    assert "USING COVERING INDEX" in after


def test_all_named_queries_run(conn, seeded):
    queries = analysis.load_named_queries()
    assert len(queries) == 7
    for sql in queries.values():
        conn.execute(sql).fetchall()
