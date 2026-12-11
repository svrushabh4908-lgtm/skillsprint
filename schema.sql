-- SkillSprint (Hyderabad) - Learner Management schema (3NF)
-- Run through db.init_schema(); foreign keys are switched on per connection.
PRAGMA foreign_keys = ON;

-- Look-up table filled by the ETL from the REST Countries API.
CREATE TABLE IF NOT EXISTS country (
    country_code TEXT PRIMARY KEY CHECK (length(country_code) = 2),
    country_name TEXT NOT NULL,
    region       TEXT NOT NULL,
    subregion    TEXT
);

-- Super-type table: data shared by every person (students and instructors).
CREATE TABLE IF NOT EXISTS person (
    person_id    INTEGER PRIMARY KEY,
    first_name   TEXT NOT NULL CHECK (length(trim(first_name)) > 0),
    last_name    TEXT NOT NULL,
    email        TEXT NOT NULL UNIQUE CHECK (email LIKE '%_@_%._%'),
    phone        TEXT,
    city         TEXT,
    country_code TEXT REFERENCES country (country_code)
                 ON UPDATE CASCADE ON DELETE SET NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Sub-type tables (class-table inheritance, mirrors the Python classes).
CREATE TABLE IF NOT EXISTS student (
    person_id       INTEGER PRIMARY KEY
                    REFERENCES person (person_id) ON DELETE CASCADE,
    signup_date     TEXT NOT NULL,
    education_level TEXT NOT NULL CHECK (education_level IN (
        'High School', 'Undergraduate', 'Postgraduate', 'Working Professional'))
);

CREATE TABLE IF NOT EXISTS instructor (
    person_id INTEGER PRIMARY KEY
              REFERENCES person (person_id) ON DELETE CASCADE,
    expertise TEXT NOT NULL,
    hire_date TEXT NOT NULL,
    rating    REAL CHECK (rating BETWEEN 0 AND 5)
);

-- Supporting table: removes the repeated category text from course.
CREATE TABLE IF NOT EXISTS category (
    category_id INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS course (
    course_id      INTEGER PRIMARY KEY,
    course_code    TEXT NOT NULL UNIQUE,
    title          TEXT NOT NULL,
    category_id    INTEGER NOT NULL REFERENCES category (category_id),
    instructor_id  INTEGER REFERENCES instructor (person_id) ON DELETE SET NULL,
    level          TEXT NOT NULL CHECK (level IN (
        'Beginner', 'Intermediate', 'Advanced')),
    price_inr      REAL NOT NULL CHECK (price_inr >= 0),
    duration_weeks INTEGER NOT NULL CHECK (duration_weeks BETWEEN 1 AND 52)
);

-- Associative entity between student and course.
CREATE TABLE IF NOT EXISTS enrollment (
    enrollment_id INTEGER PRIMARY KEY,
    student_id    INTEGER NOT NULL
                  REFERENCES student (person_id) ON DELETE CASCADE,
    course_id     INTEGER NOT NULL
                  REFERENCES course (course_id) ON DELETE CASCADE,
    enrolled_on   TEXT NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('active', 'completed', 'dropped')),
    progress_pct  INTEGER NOT NULL DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
    UNIQUE (student_id, course_id)
);

-- One pre-test and one post-test per enrollment.
CREATE TABLE IF NOT EXISTS assessment (
    assessment_id   INTEGER PRIMARY KEY,
    enrollment_id   INTEGER NOT NULL
                    REFERENCES enrollment (enrollment_id) ON DELETE CASCADE,
    assessment_type TEXT NOT NULL CHECK (assessment_type IN ('pre', 'post')),
    score           REAL NOT NULL CHECK (score BETWEEN 0 AND 100),
    taken_on        TEXT NOT NULL,
    UNIQUE (enrollment_id, assessment_type)
);

-- Business question view:
-- "Which instructors achieve the best average improvement in assessment scores?"
-- improvement = post score - pre score, per enrollment that has both tests.
CREATE VIEW IF NOT EXISTS v_instructor_improvement AS
WITH enrollment_scores AS (
    SELECT e.enrollment_id,
           c.instructor_id,
           MAX(CASE WHEN a.assessment_type = 'pre'  THEN a.score END) AS pre_score,
           MAX(CASE WHEN a.assessment_type = 'post' THEN a.score END) AS post_score
    FROM enrollment e
    JOIN course c     ON c.course_id = e.course_id
    JOIN assessment a ON a.enrollment_id = e.enrollment_id
    GROUP BY e.enrollment_id, c.instructor_id
)
SELECT i.person_id                                AS instructor_id,
       p.first_name || ' ' || p.last_name        AS instructor_name,
       i.expertise                                AS expertise,
       COUNT(*)                                   AS learners_assessed,
       ROUND(AVG(s.pre_score), 2)                 AS avg_pre_score,
       ROUND(AVG(s.post_score), 2)                AS avg_post_score,
       ROUND(AVG(s.post_score - s.pre_score), 2)  AS avg_improvement,
       RANK() OVER (ORDER BY AVG(s.post_score - s.pre_score) DESC)
                                                  AS improvement_rank
FROM enrollment_scores s
JOIN instructor i ON i.person_id = s.instructor_id
JOIN person p     ON p.person_id = i.person_id
WHERE s.pre_score IS NOT NULL
  AND s.post_score IS NOT NULL
GROUP BY i.person_id, p.first_name, p.last_name, i.expertise;
