# SkillSprint (Hyderabad): Learner Management and Analytics System

A Python + SQLite backend for SkillSprint, an online learning platform in Hyderabad.
It stores learners, instructors, courses, enrollments and assessments in a 3NF database.
It also cleans and loads the daily data with a re-runnable ETL pipeline and answers this business question:

> **Which instructors achieve the best average improvement in assessment scores?**
> Improvement = post-test score − pre-test score, averaged over each instructor's enrollments that have both tests.

**Case parameters (Variant B):** Hyderabad · 120 courses · 9,000 learners · Student, Course,
Enrollment, Instructor, Assessment · REST Countries API · Student and Instructor inherit from `Person`.

All data is **synthetic**: Faker generates it with a fixed seed.

---

## 1. Run it on macOS (Terminal / zsh)

```zsh
# 1. go to the project folder
cd ~/Desktop/skillsprint            # wherever you unzipped it

# 2. create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 3. install the libraries
pip install --upgrade pip
pip install -r requirements.txt

# 4. create your settings file (never commit .env)
cp .env.example .env

# 5. build the database and load 9,000 learners (+ ~57,000 other rows)
python seed.py --reset

# 6. start the menu application
python app.py

# 7. run the SQL + Pandas analysis and the index demo
python analysis.py

# 8. run the ETL again: no duplicates are created
python etl.py

# 9. tests and lint
pytest
flake8 .
```

To leave the virtual environment: `deactivate`. To open the project in VS Code: `code .`
(then pick the `.venv` interpreter with *Python: Select Interpreter*).

To look inside the database:
`sqlite3 skillsprint.db` → `.tables` → `SELECT * FROM v_instructor_improvement LIMIT 5;` → `.quit`

---

## 2. Project structure

| File | Purpose |
|---|---|
| `schema.sql` | 8 tables + the business-question view (PK, FK, UNIQUE, CHECK) |
| `config.py` | Reads settings from `.env`, uses `pathlib`, sets up logging |
| `db.py` | Connection (`PRAGMA foreign_keys = ON`), schema setup, `transaction()` commit/rollback |
| `exceptions.py` | Custom errors: `ValidationError`, `DuplicateError`, `NotFoundError` |
| `models.py` | OOP classes: abstract `Person` → `Student`, `Instructor` (inheritance), `Course` |
| `repository.py` | CRUD classes with parameterised queries; `StudentRepository` and `InstructorRepository` inherit from `PersonRepository` |
| `app.py` | Menu-driven command-line application |
| `generate_data.py` | Creates messy synthetic raw CSVs (the "separate sheets") |
| `etl.py` | Extract (CSV + REST Countries API) → Transform (Pandas) → Load (UPSERT) |
| `seed.py` | Builds the DB from `schema.sql`, generates data, runs the ETL |
| `analysis.py` + `sql/analysis.sql` | Joins, CTE, window functions, the view, the Pandas cross-check, EXPLAIN QUERY PLAN |
| `tests/` | pytest tests using fixtures with an in-memory SQLite database |
| `docs/` | ER diagram, chart, PDF report |
| `evidence/` | Saved outputs: pytest results, flake8 report, ETL re-run proof, query plans, SQL results |

---

## 3. Database design (3NF)

![ER diagram](docs/er_diagram.png)

| Table | Why it exists |
|---|---|
| `person` | Name, email, phone, city and country are shared by students and instructors. Storing them once avoids repeating them. `email` is UNIQUE. |
| `student` | Holds only the student-only facts (sign-up date, education level). PK = FK to `person` (class-table inheritance, the same idea as the Python classes). |
| `instructor` | Holds only the instructor-only facts (expertise, hire date, rating 0–5). |
| `country` | Filled from the REST Countries API. Region and subregion depend on the country, not on the person, so keeping them in `person` would be a transitive dependency (a 3NF break). |
| `category` | Category names were typed inconsistently. A separate table gives one spelling and avoids update anomalies. |
| `course` | A course has one category and one instructor (FKs). `course_code` is UNIQUE. |
| `enrollment` | Resolves the many-to-many link between student and course. UNIQUE(student_id, course_id) stops double enrollment. |
| `assessment` | One pre and one post score per enrollment. UNIQUE(enrollment_id, assessment_type); CHECK score 0–100. |

**Normalisation:**
- **1NF:** every column holds one value and every table has a primary key.
- **2NF:** the only composite keys are the UNIQUE pairs, and every non-key column depends on the whole key.
- **3NF:** no non-key column depends on another non-key column. For that reason region lives in `country` and the category name lives in `category`.

Derived values (full name, improvement, enroll month) are **not stored**. They are calculated in queries and in Pandas.

---

## 4. Data cleaning decisions (ETL)

The generator plants these problems on purpose. `etl.py` fixes them, and `CLEANING_RULES` in the code lists the same rules.

| Rule | Problem | Decision |
|---|---|---|
| S1 | Emails with capitals/spaces | Trim and lower-case before comparing |
| S2 | 30 emails without `@` | Drop the row (cannot contact or de-duplicate them) |
| S3 | 120 duplicate students | Keep the earliest sign-up and re-point their enrollments to the kept student |
| S4 | Lower-case or unknown country codes (`XX`) | Upper-case them; codes not in REST Countries → NULL (keep the learner) |
| S5 | `undergraduate` vs `Undergraduate` | Map to the 4 allowed values |
| C1 | `PYTHON PROGRAMMING`, `  python  programming ` | Trim, collapse spaces, smart title case (keeps SQL, AWS, AI upper-case) |
| C2 | 5 duplicate course rows | Keep the first row per `course_code` |
| D1 | Mixed `2025-03-04` and `04/03/2025` dates | Parse ISO first, then DD/MM/YYYY (explicit formats, no guessing) |
| E1 | ` Completed `, 150 duplicate enrollments | Trim/lower-case the status; drop duplicates; clip progress to 0–100 |
| A2 | 80 scores > 100, 20 negative, 40 missing | **Drop, not cap.** A capped 100 is an invented number and would push the improvement up |
| A3 | 60 re-taken tests | Keep the latest attempt |

Engineered columns: `full_name`, `email_domain`, `signup_month`, `years_teaching`, `price_band`,
`enroll_month`, `enroll_weekday`, `score_band` (saved in `data/clean/*.csv`), plus `improvement` in the analysis.

**Re-runnable load:** the pipeline uses `INSERT ... ON CONFLICT DO UPDATE` (UPSERT) for each table and
`INSERT OR IGNORE` for categories, all inside one transaction. The proof is in `evidence/etl_rerun_check.txt`:
the row counts are identical after the second run.

**REST Countries:** `etl.py` calls the API with `requests`. If the call fails (no internet), it logs a
warning and uses `data/countries_fallback.json`, which has the same JSON shape, so the pipeline always runs.

---

## 5. Answer to the business question

Run `python analysis.py`. The top 10 is also in `evidence/sql_results.md` (query `q7`), and the chart is `docs/top_instructors.png`.
The SQL view and the separate Pandas calculation are compared instructor by instructor in
`evidence/business_question_crosscheck.csv`, and all 40 match.

## 6. Index and EXPLAIN QUERY PLAN

```
SELECT status, COUNT(*) FROM enrollment WHERE course_id = ? GROUP BY status
BEFORE:  SCAN enrollment  + USE TEMP B-TREE FOR GROUP BY
CREATE INDEX idx_enrollment_course_status ON enrollment (course_id, status);
AFTER:   SEARCH enrollment USING COVERING INDEX idx_enrollment_course_status (course_id=?)
```
The full output and timings are in `evidence/explain_query_plan.txt`.

## 7. Menu application

```
=== SkillSprint Learner Management (Hyderabad) ===
 1. Students         -> add / view / search / list / update / delete
 2. Instructors      -> add / list / update / delete
 3. Courses          -> list / add / change price or instructor / delete
 4. Enrollments      -> enroll / update progress / record pre-post score
 5. Reports          -> top instructors / learners by region / dropout by category
```
Every write runs inside `db.transaction()`: it commits on success and rolls back on any error.
Adding a student writes to `person` **and** `student` in one transaction, so a failure leaves no half-saved person.

## 8. Code quality

- `pytest`: 28 tests (models, CRUD, rollback, FK/CHECK constraints, ETL cleaning, re-run, view vs Pandas, index). Results: `evidence/pytest_results.txt`
- `flake8 .`: clean. The first run found 2 long lines, which were fixed (`evidence/flake8_report.txt`)
- Logging: every run writes `logs/<script>_<timestamp>.log`
- Secrets: `.env` is in `.gitignore`; only `.env.example` is committed

## 9. AI disclosure

An AI assistant (Claude, by Anthropic) was used to help write the code and documents for this project.
The author has reviewed and run all of the code and can explain and modify it.
