"""SQL + Pandas analysis, cross-check and index (EXPLAIN QUERY PLAN) demo.

Run:  python analysis.py      (after python seed.py)
Writes results into the evidence/ folder.
"""
from __future__ import annotations

import logging
import sqlite3
import time

import matplotlib
import pandas as pd

import config
from db import get_connection

matplotlib.use("Agg")  # draw charts without opening a window
import matplotlib.pyplot as plt  # noqa: E402

logger = logging.getLogger("analysis")

INDEX_NAME = "idx_enrollment_course_status"
INDEX_SQL = (f"CREATE INDEX IF NOT EXISTS {INDEX_NAME} "
             "ON enrollment (course_id, status)")
PLAN_QUERY = ("SELECT status, COUNT(*) FROM enrollment "
              "WHERE course_id = ? GROUP BY status")


def load_named_queries(path=None) -> dict[str, str]:
    """Split analysis.sql on '-- name:' markers."""
    text = (path or config.ANALYSIS_SQL_PATH).read_text()
    queries = {}
    for block in text.split("-- name:")[1:]:
        name, _, body = block.partition("\n")
        queries[name.strip()] = body.strip().rstrip(";")
    return queries


# --- business question: SQL view vs Pandas ---------------------------------
def sql_instructor_improvement(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql(
        "SELECT instructor_id, instructor_name, learners_assessed, "
        "avg_improvement, improvement_rank FROM v_instructor_improvement "
        "ORDER BY improvement_rank", conn)


def pandas_instructor_improvement(conn: sqlite3.Connection) -> pd.DataFrame:
    """Same answer as the view, computed only with Pandas."""
    asm = pd.read_sql("SELECT enrollment_id, assessment_type, score "
                      "FROM assessment", conn)
    enr = pd.read_sql("SELECT enrollment_id, course_id FROM enrollment", conn)
    crs = pd.read_sql("SELECT course_id, instructor_id FROM course", conn)
    ppl = pd.read_sql("SELECT person_id AS instructor_id, "
                      "first_name || ' ' || last_name AS instructor_name "
                      "FROM person", conn)

    wide = asm.pivot_table(index="enrollment_id", columns="assessment_type",
                           values="score").dropna(subset=["pre", "post"])
    wide["improvement"] = wide["post"] - wide["pre"]
    merged = (wide.reset_index()
              .merge(enr, on="enrollment_id")
              .merge(crs, on="course_id")
              .merge(ppl, on="instructor_id"))
    result = (merged.groupby(["instructor_id", "instructor_name"])
              .agg(learners_assessed=("improvement", "size"),
                   avg_improvement=("improvement", "mean"))
              .reset_index())
    result["avg_improvement"] = result["avg_improvement"].round(2)
    result["improvement_rank"] = (result["avg_improvement"]
                                  .rank(method="min", ascending=False)
                                  .astype(int))
    return result.sort_values("improvement_rank").reset_index(drop=True)


def cross_check(sql_df: pd.DataFrame, pd_df: pd.DataFrame) -> pd.DataFrame:
    both = sql_df.merge(pd_df, on="instructor_id", suffixes=("_sql", "_pd"))
    both["match"] = (
        ((both["avg_improvement_sql"] - both["avg_improvement_pd"]).abs()
         < 0.011)
        & (both["learners_assessed_sql"] == both["learners_assessed_pd"]))
    return both


# --- extra Pandas analysis (groupby, merge, dates) -------------------------
def monthly_enrollments(conn: sqlite3.Connection) -> pd.DataFrame:
    enr = pd.read_sql("SELECT enrolled_on, status FROM enrollment", conn,
                      parse_dates=["enrolled_on"])
    enr["month"] = enr["enrolled_on"].dt.to_period("M")
    out = enr.groupby("month").agg(
        enrollments=("status", "size"),
        dropped=("status", lambda s: (s == "dropped").sum()))
    out["running_total"] = out["enrollments"].cumsum()
    return out.reset_index()


def learners_by_country(conn: sqlite3.Connection) -> pd.DataFrame:
    people = pd.read_sql("SELECT p.person_id, p.country_code FROM student s "
                         "JOIN person p ON p.person_id = s.person_id", conn)
    countries = pd.read_sql("SELECT * FROM country", conn)
    merged = people.merge(countries, on="country_code", how="left")
    merged["region"] = merged["region"].fillna("Unknown")
    return (merged.groupby(["region", "country_name"], dropna=False)
            .size().rename("learners").reset_index()
            .sort_values("learners", ascending=False))


# --- index demo --------------------------------------------------------------
def explain(conn: sqlite3.Connection, sql: str, params=()) -> str:
    rows = conn.execute("EXPLAIN QUERY PLAN " + sql, params).fetchall()
    return "\n".join(f"  {r[3]}" for r in rows)


def time_query(conn: sqlite3.Connection, repeats: int = 5) -> float:
    ids = [r[0] for r in conn.execute("SELECT course_id FROM course")]
    start = time.perf_counter()
    for _ in range(repeats):
        for cid in ids:
            conn.execute(PLAN_QUERY, (cid,)).fetchall()
    return (time.perf_counter() - start) * 1000


def index_demo(conn: sqlite3.Connection) -> str:
    conn.execute(f"DROP INDEX IF EXISTS {INDEX_NAME}")
    before_plan = explain(conn, PLAN_QUERY, (1,))
    before_ms = time_query(conn)
    conn.execute(INDEX_SQL)
    conn.commit()
    after_plan = explain(conn, PLAN_QUERY, (1,))
    after_ms = time_query(conn)
    return (f"Query: {PLAN_QUERY}\n\n"
            f"BEFORE index:\n{before_plan}\n"
            f"  time for 600 lookups: {before_ms:.1f} ms\n\n"
            f"{INDEX_SQL};\n\n"
            f"AFTER index:\n{after_plan}\n"
            f"  time for 600 lookups: {after_ms:.1f} ms\n")


def save_chart(df: pd.DataFrame, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    top = df[df["learners_assessed"] >= 20].head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.barh(top["instructor_name"], top["avg_improvement"], color="#2a6fb0")
    ax.set_xlabel("Average improvement (post - pre score, points)")
    ax.set_title("Top 10 instructors by average score improvement")
    for y, v in enumerate(top["avg_improvement"]):
        ax.text(v + 0.2, y, f"{v:.1f}", va="center", fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main() -> None:
    config.setup_logging("analysis")
    out = config.EVIDENCE_DIR
    out.mkdir(exist_ok=True)
    conn = get_connection()
    md = ["# SQL analysis results\n"]
    for name, sql in load_named_queries().items():
        df = pd.read_sql(sql, conn)
        logger.info("Ran %s (%d rows)", name, len(df))
        shown = df.tail(12) if name == "q6_window_running_total" else df
        md.append(f"## {name}\n\n```sql\n{sql}\n```\n\n"
                  f"{shown.to_markdown(index=False)}\n")
    (out / "sql_results.md").write_text("\n".join(md))

    sql_df = sql_instructor_improvement(conn)
    pd_df = pandas_instructor_improvement(conn)
    check = cross_check(sql_df, pd_df)
    check.to_csv(out / "business_question_crosscheck.csv", index=False)
    print("\nBusiness question - top 10 instructors (SQL view):")
    print(sql_df.head(10).to_string(index=False))
    print(f"\nCross-check SQL view vs Pandas: "
          f"{int(check['match'].sum())}/{len(check)} instructors match")

    learners_by_country(conn).to_csv(out / "learners_by_country.csv",
                                     index=False)
    monthly_enrollments(conn).to_csv(out / "monthly_enrollments.csv",
                                     index=False)
    save_chart(sql_df, config.BASE_DIR / "docs" / "top_instructors.png")

    plan = index_demo(conn)
    (out / "explain_query_plan.txt").write_text(plan)
    print("\n" + plan)
    conn.close()


if __name__ == "__main__":
    main()
