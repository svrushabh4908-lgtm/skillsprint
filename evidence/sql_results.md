# SQL analysis results

## q1_course_enrollments_join

```sql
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
LIMIT 10
```

| course_code   | title                                  | instructor    |   enrollments |   completed |   completion_pct |
|:--------------|:---------------------------------------|:--------------|--------------:|------------:|-----------------:|
| CRS-105       | Product Management - Advanced          | Ekta Bhalla   |           304 |         165 |             54.3 |
| CRS-094       | Figma Prototyping - Beginner           | Yash Gade     |           283 |         162 |             57.2 |
| CRS-079       | Natural Language Processing - Beginner | Arunima Setty |           276 |         159 |             57.6 |
| CRS-061       | Docker and Kubernetes - Beginner       | Farhan Memon  |           274 |         142 |             51.8 |
| CRS-033       | Excel for Business Analysis - Advanced | Arunima Ahuja |           272 |         165 |             60.7 |
| CRS-064       | Linux Administration - Beginner        | Janaki Handa  |           263 |         156 |             59.3 |
| CRS-093       | UI/UX Design - Advanced                | Ekbal Garg    |           262 |         127 |             48.5 |
| CRS-071       | CI/CD Pipelines - Intermediate         | Vedant Mann   |           262 |         161 |             61.5 |
| CRS-007       | C Programming - Beginner               | Udant Dewan   |           261 |         124 |             47.5 |
| CRS-111       | Financial Modelling - Advanced         | Diya Rattan   |           257 |         138 |             53.7 |

## q2_dropout_by_category

```sql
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
ORDER BY dropout_pct DESC
```

| category        |   enrollments |   dropped |   dropout_pct |
|:----------------|--------------:|----------:|--------------:|
| Web Development |          2003 |       443 |          22.1 |
| AI & ML         |          2762 |       561 |          20.3 |
| Cyber Security  |          1596 |       322 |          20.2 |
| Cloud & DevOps  |          2954 |       594 |          20.1 |
| Programming     |          2723 |       537 |          19.7 |
| Business        |          1987 |       391 |          19.7 |
| Design          |          1572 |       290 |          18.4 |
| Data Science    |          2745 |       503 |          18.3 |

## q3_learners_by_region

```sql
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
ORDER BY learners DESC
```

| region   |   learners |   avg_improvement |
|:---------|-----------:|------------------:|
| Asia     |       8183 |             18.66 |
| Europe   |        240 |             18.81 |
| Africa   |        239 |             19.39 |
| Americas |        160 |             19.02 |
| Oceania  |        153 |             18.06 |
| Unknown  |         25 |             17.91 |

## q4_cte_instructor_improvement

```sql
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
LIMIT 10
```

| instructor     |   learners |   avg_improvement |
|:---------------|-----------:|------------------:|
| Ekbal Garg     |        209 |             30.55 |
| Ekaraj Bath    |        315 |             25.03 |
| Veer Balay     |        325 |             24.87 |
| Nachiket Kale  |        180 |             24.31 |
| Caleb Sharaf   |        235 |             23.96 |
| Arunima Ahuja  |        414 |             23.94 |
| Harsh Chahal   |        405 |             23.88 |
| Nathaniel Sami |        465 |             22.74 |
| Udant Dewan    |        350 |             22.08 |
| Simon Tata     |        363 |             21.97 |

## q5_window_rank_within_category

```sql
-- Window function: RANK instructors inside their own category
SELECT expertise,
       instructor_name,
       avg_improvement,
       RANK() OVER (PARTITION BY expertise
                    ORDER BY avg_improvement DESC) AS rank_in_category
FROM v_instructor_improvement
ORDER BY expertise, rank_in_category
```

| expertise       | instructor_name    |   avg_improvement |   rank_in_category |
|:----------------|:-------------------|------------------:|-------------------:|
| AI & ML         | Arunima Setty      |             21.19 |                  1 |
| AI & ML         | Shaurya Loke       |             20.59 |                  2 |
| AI & ML         | Kamala Pant        |             19.94 |                  3 |
| AI & ML         | Janya Gaba         |             19.61 |                  4 |
| AI & ML         | Fariq Kaul         |             15.87 |                  5 |
| AI & ML         | Harrison Rai       |             15.86 |                  6 |
| Business        | Veer Balay         |             24.87 |                  1 |
| Business        | Ekta Bhalla        |             21.43 |                  2 |
| Business        | Diya Rattan        |             17.45 |                  3 |
| Business        | Anamika Kanda      |             13.64 |                  4 |
| Cloud & DevOps  | Ekaraj Bath        |             25.03 |                  1 |
| Cloud & DevOps  | Jeet Radhakrishnan |             18.13 |                  2 |
| Cloud & DevOps  | Vedant Mann        |             17.41 |                  3 |
| Cloud & DevOps  | Farhan Memon       |             16.52 |                  4 |
| Cloud & DevOps  | Janaki Handa       |             13.67 |                  5 |
| Cyber Security  | Simon Tata         |             21.97 |                  1 |
| Cyber Security  | Amrita Bhatti      |             13.88 |                  2 |
| Cyber Security  | Siddharth Murty    |             13.19 |                  3 |
| Data Science    | Arunima Ahuja      |             23.94 |                  1 |
| Data Science    | Nathaniel Sami     |             22.74 |                  2 |
| Data Science    | Harini Mall        |             18.54 |                  3 |
| Data Science    | Rushil Saini       |             17.97 |                  4 |
| Data Science    | Tejas Kaul         |             17.84 |                  5 |
| Data Science    | Yashasvi Bala      |             15.28 |                  6 |
| Data Science    | Thomas Sen         |             13    |                  7 |
| Design          | Ekbal Garg         |             30.55 |                  1 |
| Design          | Yash Gade          |             16.26 |                  2 |
| Design          | Turvi Raghavan     |             14.77 |                  3 |
| Programming     | Harsh Chahal       |             23.88 |                  1 |
| Programming     | Udant Dewan        |             22.08 |                  2 |
| Programming     | Isaac Bakshi       |             19.67 |                  3 |
| Programming     | Anvi Konda         |             12.07 |                  4 |
| Programming     | Ayushman Chander   |             10.3  |                  5 |
| Programming     | Pahal Balay        |              8.33 |                  6 |
| Web Development | Nachiket Kale      |             24.31 |                  1 |
| Web Development | Caleb Sharaf       |             23.96 |                  2 |
| Web Development | Gayathri Chaudry   |             20.56 |                  3 |
| Web Development | Gunbir Parmer      |             20.07 |                  4 |
| Web Development | George Rai         |             13.56 |                  5 |
| Web Development | Hemangini Lalla    |             11.73 |                  6 |

## q6_window_running_total

```sql
-- Window function: monthly enrollments with a running total
SELECT strftime('%Y-%m', enrolled_on)                          AS month,
       COUNT(*)                                                AS enrollments,
       SUM(COUNT(*)) OVER (ORDER BY strftime('%Y-%m', enrolled_on))
                                                               AS running_total
FROM enrollment
GROUP BY month
ORDER BY month
```

| month   |   enrollments |   running_total |
|:--------|--------------:|----------------:|
| 2025-12 |           682 |            6446 |
| 2026-01 |           669 |            7115 |
| 2026-02 |           702 |            7817 |
| 2026-03 |           771 |            8588 |
| 2026-04 |           945 |            9533 |
| 2026-05 |           955 |           10488 |
| 2026-06 |          1065 |           11553 |
| 2026-07 |          1165 |           12718 |
| 2026-08 |          1413 |           14131 |
| 2026-09 |          1605 |           15736 |
| 2026-10 |          1719 |           17455 |
| 2026-11 |           887 |           18342 |

## q7_business_question_view

```sql
-- Business question: Which instructors achieve the best average improvement?
-- (view defined in schema.sql; at least 20 assessed learners for fairness)
SELECT improvement_rank, instructor_name, expertise, learners_assessed,
       avg_pre_score, avg_post_score, avg_improvement
FROM v_instructor_improvement
WHERE learners_assessed >= 20
ORDER BY improvement_rank
LIMIT 10
```

|   improvement_rank | instructor_name   | expertise       |   learners_assessed |   avg_pre_score |   avg_post_score |   avg_improvement |
|-------------------:|:------------------|:----------------|--------------------:|----------------:|-----------------:|------------------:|
|                  1 | Ekbal Garg        | Design          |                 209 |           46.53 |            77.08 |             30.55 |
|                  2 | Ekaraj Bath       | Cloud & DevOps  |                 315 |           46.48 |            71.52 |             25.03 |
|                  3 | Veer Balay        | Business        |                 325 |           45.25 |            70.12 |             24.87 |
|                  4 | Nachiket Kale     | Web Development |                 180 |           45.4  |            69.71 |             24.31 |
|                  5 | Caleb Sharaf      | Web Development |                 235 |           44.32 |            68.29 |             23.96 |
|                  6 | Arunima Ahuja     | Data Science    |                 414 |           45.58 |            69.52 |             23.94 |
|                  7 | Harsh Chahal      | Programming     |                 405 |           46.34 |            70.23 |             23.88 |
|                  8 | Nathaniel Sami    | Data Science    |                 465 |           45.08 |            67.83 |             22.74 |
|                  9 | Udant Dewan       | Programming     |                 350 |           45.11 |            67.19 |             22.08 |
|                 10 | Simon Tata        | Cyber Security  |                 363 |           44.92 |            66.89 |             21.97 |
