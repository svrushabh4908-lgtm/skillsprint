-- SkillSprint SQL analysis. Each query starts with a "name" marker so
-- analysis.py can run them one by one. You can also paste any query
-- into the sqlite3 shell:  sqlite3 skillsprint.db

-- name: q1_course_enrollments_join
-- JOIN + aggregate: top 10 courses by enrollments, with instructor
SELECT c.course_code,
       c.title,
       p.first_name || ' ' || p.last_name           AS instructor,
       COUNT(e.enrollment_id)                       AS enrollments,
       SUM(e.status = 'completed')                  AS completed,
       ROUND(100.0 * SUM(e.status = 'completed') / COUNT(*), 1)
                                                    AS completion_pct
FROM course c
JOIN enrollment e      ON e.course_id = c.course_id
LEFT JOIN person p     ON p.person_id = c.instructor_id
GROUP BY c.course_id
ORDER BY enrollments DESC
LIMIT 10;

-- name: q2_dropout_by_category
-- Aggregate with HAVING: dropout rate per category (early warning)
SELECT cat.name                                       AS category,
       COUNT(*)                                       AS enrollments,
       SUM(e.status = 'dropped')                      AS dropped,
       ROUND(100.0 * SUM(e.status = 'dropped') / COUNT(*), 1) AS dropout_pct
FROM enrollment e
JOIN course c     ON c.course_id = e.course_id
JOIN category cat ON cat.category_id = c.category_id
GROUP BY cat.name
HAVING COUNT(*) > 100
ORDER BY dropout_pct DESC;

-- name: q3_learners_by_region
-- External data (REST Countries): learners and average improvement by region
WITH improvement AS (
    SELECT e.student_id,
           MAX(CASE WHEN a.assessment_type = 'post' THEN a.score END)
         - MAX(CASE WHEN a.assessment_type = 'pre'  THEN a.score END) AS gain
    FROM enrollment e
    JOIN assessment a ON a.enrollment_id = e.enrollment_id
    GROUP BY e.enrollment_id
)
SELECT COALESCE(co.region, 'Unknown')            AS region,
       COUNT(DISTINCT s.person_id)               AS learners,
       ROUND(AVG(i.gain), 2)                     AS avg_improvement
FROM student s
JOIN person p          ON p.person_id = s.person_id
LEFT JOIN country co   ON co.country_code = p.country_code
LEFT JOIN improvement i ON i.student_id = s.person_id
GROUP BY COALESCE(co.region, 'Unknown')
ORDER BY learners DESC;

-- name: q4_cte_instructor_improvement
-- CTE: average improvement per instructor (only enrollments with both tests)
WITH scores AS (
    SELECT e.enrollment_id,
           c.instructor_id,
           MAX(CASE WHEN a.assessment_type = 'pre'  THEN a.score END) AS pre,
           MAX(CASE WHEN a.assessment_type = 'post' THEN a.score END) AS post
    FROM enrollment e
    JOIN course c     ON c.course_id = e.course_id
    JOIN assessment a ON a.enrollment_id = e.enrollment_id
    GROUP BY e.enrollment_id, c.instructor_id
),
per_instructor AS (
    SELECT instructor_id,
           COUNT(*)                  AS learners,
           ROUND(AVG(post - pre), 2) AS avg_improvement
    FROM scores
    WHERE pre IS NOT NULL AND post IS NOT NULL
    GROUP BY instructor_id
)
SELECT p.first_name || ' ' || p.last_name AS instructor,
       pi.learners,
       pi.avg_improvement
FROM per_instructor pi
JOIN person p ON p.person_id = pi.instructor_id
ORDER BY pi.avg_improvement DESC
LIMIT 10;

-- name: q5_window_rank_within_category
-- Window function: RANK instructors inside their own category
SELECT expertise,
       instructor_name,
       avg_improvement,
       RANK() OVER (PARTITION BY expertise
                    ORDER BY avg_improvement DESC) AS rank_in_category
FROM v_instructor_improvement
ORDER BY expertise, rank_in_category;

-- name: q6_window_running_total
-- Window function: monthly enrollments with a running total
SELECT strftime('%Y-%m', enrolled_on)                          AS month,
       COUNT(*)                                                AS enrollments,
       SUM(COUNT(*)) OVER (ORDER BY strftime('%Y-%m', enrolled_on))
                                                               AS running_total
FROM enrollment
GROUP BY month
ORDER BY month;

-- name: q7_business_question_view
-- Business question: Which instructors achieve the best average improvement?
-- (view defined in schema.sql; at least 20 assessed learners for fairness)
SELECT improvement_rank, instructor_name, expertise, learners_assessed,
       avg_pre_score, avg_post_score, avg_improvement
FROM v_instructor_improvement
WHERE learners_assessed >= 20
ORDER BY improvement_rank
LIMIT 10;
