-- CS 5200 Phase 4 / Group 2 / Study Room Reservation System
-- Run after dbDDL.sql and dbDML.sql in the study_room database.
-- Expected outputs correspond to the supplied sample data.

USE study_room;

-- Fixed inputs matching the final sample-data scenarios.
SET @room_id = 'RM01';
SET @student_id = 'S01';
SET @reservation_id = '123'; -- Original Phase 1 / Phase 3 Q3 example.
SET @as_of = CAST('2026-12-15 09:45:00' AS DATETIME);
SET @window_start = CAST('2026-12-15 09:30:00' AS DATETIME);
SET @window_end = CAST('2026-12-15 10:00:00' AS DATETIME);
SET @booking_threshold = 1;
-- Use one campus time zone for all DATETIME values.
-- Intervals are half-open: [start_time, end_time).
-- Availability uses booked and checked_in; reporting includes all statuses
-- unless a query explicitly filters status. Permission checks belong to
-- the application; these are administrative/reporting queries.

-- Q1. Find rooms available within the requested time window.
-- Expected output: room_id, one row for each room having neither a booked/
-- checked_in reservation nor a closure overlapping [@window_start,@window_end).
-- A booking ending at @window_start does not block the room.
-- No rows if no room is available. A valid start < end is required.
-- Expected result rows (5 rows):
-- room_id
-- RM03
-- RM04
-- RM05
-- RM06
-- RM07
SELECT rm.room_id
FROM ROOM AS rm
JOIN BUILDING AS b ON b.building_id = rm.building_id
WHERE @window_start < @window_end
  AND NOT EXISTS (
      SELECT 1 FROM RESERVATION AS v
      WHERE v.room_id = rm.room_id
        AND v.status IN ('booked', 'checked_in')
        AND v.start_time < @window_end AND v.end_time > @window_start
  )
  AND NOT EXISTS (
      SELECT 1 FROM ROOM_CLOSURE AS c
      WHERE c.room_id = rm.room_id
        AND c.start_time < @window_end AND c.end_time > @window_start
  )
ORDER BY rm.room_id;

-- Q2. List the selected student's upcoming booked reservations.
-- Expected output: reservation details and location for @student_id, with
-- status booked and start_time >= @as_of; earliest start first.
-- Expected result rows (4 rows):
-- reservation_id | student_id | room_id | building_code | room_number | number_of_people | start_time | end_time | status | created_at
-- R012 | S01 | RM04 | SCI | 104 | 2 | 2026-12-15 10:10:00 | 2026-12-15 10:40:00 | booked | 2026-12-13 09:40:00
-- R013 | S01 | RM05 | COM | 105 | 2 | 2026-12-15 10:15:00 | 2026-12-15 10:45:00 | booked | 2026-12-13 09:55:00
-- R008 | S01 | RM01 | LIB | 101 | 4 | 2026-12-15 13:00:00 | 2026-12-15 14:00:00 | booked | 2026-12-13 13:00:00
-- R009 | S01 | RM03 | ART | 103 | 6 | 2026-12-16 10:00:00 | 2026-12-16 11:00:00 | booked | 2026-12-14 10:00:00
SELECT v.reservation_id, v.student_id, v.room_id, b.building_code,
       rm.room_number, v.number_of_people, v.start_time, v.end_time,
       v.status, v.created_at
FROM RESERVATION AS v
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
WHERE v.student_id = @student_id AND v.status = 'booked'
  AND v.start_time >= @as_of
ORDER BY v.start_time, v.reservation_id;

-- Q3. Find the reservation with ID '123'.
-- Expected output: zero or one reservation, with its owner's name and room.
-- An empty result is correct if the sample data has no reservation '123'.
-- Expected result rows (1 row):
-- reservation_id | student_id | room_id | number_of_people | start_time | end_time | status | created_at | first_name | last_name | room_number
-- 123 | S07 | RM01 | 3 | 2026-12-15 09:00:00 | 2026-12-15 10:00:00 | checked_in | 2026-12-13 09:00:00 | Lina | Kim | 101
SELECT v.*, u.first_name, u.last_name, rm.room_number
FROM RESERVATION AS v
JOIN STUDENT AS s ON s.user_id = v.student_id
JOIN `USER` AS u ON u.user_id = s.user_id
JOIN ROOM AS rm ON rm.room_id = v.room_id
WHERE v.reservation_id = @reservation_id;

-- Q4. Find rooms with capacity of at least three.
-- Expected output: all room attributes plus building_code for rooms whose
-- capacity >= 3. Each qualifying room appears once.
-- Expected result rows (6 rows):
-- room_id | building_id | room_number | capacity | building_code
-- RM01 | B01 | 101 | 6 | LIB
-- RM02 | B02 | 102 | 4 | ENG
-- RM03 | B03 | 103 | 8 | ART
-- RM04 | B04 | 104 | 3 | SCI
-- RM05 | B05 | 105 | 4 | COM
-- RM07 | B07 | 107 | 10 | GRA
SELECT rm.*, b.building_code
FROM ROOM AS rm
JOIN BUILDING AS b ON b.building_id = rm.building_id
WHERE rm.capacity >= 3
ORDER BY rm.room_id;

-- Q5. Find administrator accounts.
-- Expected output: user_id, email, names, created_at and employee_number for
-- each ADMINISTRATOR account. No USER.role column is assumed.
-- Expected result rows (7 rows):
-- user_id | email | first_name | last_name | created_at | employee_number
-- A01 | sam.reed@example.edu | Sam | Reed | 2026-10-23 09:00:00 | A202401
-- A02 | nora.lane@example.edu | Nora | Lane | 2026-10-23 09:00:00 | A202402
-- A03 | ian.west@example.edu | Ian | West | 2026-10-23 09:00:00 | A202403
-- A04 | jade.lin@example.edu | Jade | Lin | 2026-10-23 09:00:00 | A202404
-- A05 | alex.tran@example.edu | Alex | Tran | 2026-10-23 09:00:00 | A202405
-- A06 | eva.dunn@example.edu | Eva | Dunn | 2026-10-23 09:00:00 | A202406
-- A07 | ben.ross@example.edu | Ben | Ross | 2026-10-23 09:00:00 | A202407
SELECT u.user_id, u.email, u.first_name, u.last_name, u.created_at,
       a.employee_number
FROM `USER` AS u
JOIN ADMINISTRATOR AS a ON a.user_id = u.user_id
ORDER BY u.user_id;

-- Q6. Find all reservations for the selected room.
-- Expected output: every reservation for @room_id, including booked,
-- checked_in, completed, cancelled and no_show, with its building/room labels.
-- Expected result rows (3 rows):
-- reservation_id | student_id | room_id | number_of_people | start_time | end_time | status | created_at | building_code | room_number
-- R001 | S01 | RM01 | 2 | 2026-12-09 09:00:00 | 2026-12-09 10:00:00 | completed | 2026-12-07 09:00:00 | LIB | 101
-- 123 | S07 | RM01 | 3 | 2026-12-15 09:00:00 | 2026-12-15 10:00:00 | checked_in | 2026-12-13 09:00:00 | LIB | 101
-- R008 | S01 | RM01 | 4 | 2026-12-15 13:00:00 | 2026-12-15 14:00:00 | booked | 2026-12-13 13:00:00 | LIB | 101
SELECT v.*, b.building_code, rm.room_number
FROM RESERVATION AS v
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
WHERE v.room_id = @room_id
ORDER BY v.start_time, v.reservation_id;

-- Q7. Find all reservations for a specific room starting on December 15, 2026.
-- Expected output: reservations for @room_id whose start_time is on that day,
-- regardless of status. Midnight December 16 is excluded. A reservation starting
-- December 14 and continuing into December 15 is also excluded (start-date query).
-- Expected result rows (2 rows):
-- reservation_id | student_id | room_id | number_of_people | start_time | end_time | status | created_at | building_code | room_number
-- 123 | S07 | RM01 | 3 | 2026-12-15 09:00:00 | 2026-12-15 10:00:00 | checked_in | 2026-12-13 09:00:00 | LIB | 101
-- R008 | S01 | RM01 | 4 | 2026-12-15 13:00:00 | 2026-12-15 14:00:00 | booked | 2026-12-13 13:00:00 | LIB | 101
SELECT v.*, b.building_code, rm.room_number
FROM RESERVATION AS v
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
WHERE v.room_id = @room_id
  AND v.start_time >= '2026-12-15 00:00:00'
  AND v.start_time < '2026-12-16 00:00:00'
ORDER BY v.start_time, v.reservation_id;

-- Q8. Find all active reservations at the fixed reference timestamp.
-- Expected output: booked/checked_in reservations across all rooms satisfying
-- start_time <= @as_of < end_time. This reports stored status, not physical
-- occupancy. @as_of replaces NOW() to keep sample results reproducible.
-- Expected result rows (1 row):
-- reservation_id | student_id | room_id | number_of_people | start_time | end_time | status | created_at | building_code | room_number
-- 123 | S07 | RM01 | 3 | 2026-12-15 09:00:00 | 2026-12-15 10:00:00 | checked_in | 2026-12-13 09:00:00 | LIB | 101
SELECT v.*, b.building_code, rm.room_number
FROM RESERVATION AS v
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
WHERE v.status IN ('booked', 'checked_in')
  AND v.start_time <= @as_of AND v.end_time > @as_of
ORDER BY v.room_id, v.start_time, v.reservation_id;

-- Q9. Count how many times each room has been reserved.
-- Expected output: room_id, building_code, room_number, booking_count;
-- one row per room with reservations, all statuses counted, largest count first.
-- HAVING COUNT(...) > 0 preserves Phase 3's result: zero-booking rooms are
-- absent. The joins are many-to-one and do not multiply reservation rows.
-- Expected result rows (6 rows):
-- room_id | building_code | room_number | booking_count
-- RM01 | LIB | 101 | 3
-- RM04 | SCI | 104 | 3
-- RM02 | ENG | 102 | 2
-- RM03 | ART | 103 | 2
-- RM05 | COM | 105 | 2
-- RM06 | DES | 106 | 1
SELECT rm.room_id, b.building_code, rm.room_number,
       COUNT(v.reservation_id) AS booking_count
FROM RESERVATION AS v
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
GROUP BY rm.room_id, b.building_code, rm.room_number
HAVING COUNT(v.reservation_id) > 0
ORDER BY booking_count DESC, rm.room_id;

-- Q10. Find active reservations conflicting with a requested room/time window.
-- Expected output: booked/checked_in reservations for @room_id that overlap
-- the window. Adjacent intervals are excluded. Closures are checked in Q1.
-- For an edit workflow, also exclude the reservation being edited by ID.
-- Expected result rows (1 row):
-- reservation_id | student_id | room_id | number_of_people | start_time | end_time | status | created_at | building_code | room_number
-- 123 | S07 | RM01 | 3 | 2026-12-15 09:00:00 | 2026-12-15 10:00:00 | checked_in | 2026-12-13 09:00:00 | LIB | 101
SELECT v.*, b.building_code, rm.room_number
FROM RESERVATION AS v
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
WHERE @window_start < @window_end AND v.room_id = @room_id
  AND v.status IN ('booked', 'checked_in')
  AND v.start_time < @window_end AND v.end_time > @window_start
ORDER BY v.start_time, v.reservation_id;

-- Q11. Count reservations made by each student.
-- Expected output: student_id, student_number, first_name, last_name,
-- booking_count; all statuses counted, repeat bookings counted separately.
-- Students with no reservations are absent, as in Phase 3.
-- HAVING > 0 retains all groups in the original query.
-- Expected result rows (7 rows):
-- student_id | student_number | first_name | last_name | booking_count
-- S01 | S202401 | Ava | Cole | 5
-- S02 | S202402 | Leo | Chen | 2
-- S03 | S202403 | Mia | Park | 2
-- S04 | S202404 | Noah | Diaz | 1
-- S05 | S202405 | Iris | Ng | 1
-- S06 | S202406 | Owen | Bell | 1
-- S07 | S202407 | Lina | Kim | 1
SELECT v.student_id, s.student_number, u.first_name, u.last_name,
       COUNT(v.reservation_id) AS booking_count
FROM RESERVATION AS v
JOIN STUDENT AS s ON s.user_id = v.student_id
JOIN `USER` AS u ON u.user_id = s.user_id
GROUP BY v.student_id, s.student_number, u.first_name, u.last_name
HAVING COUNT(v.reservation_id) > 0
ORDER BY booking_count DESC, v.student_id;

-- Q12. Find the most reserved room, returning every tied maximum.
-- Expected output: room_id, building_code, room_number, booking_count for
-- all rooms tied at the greatest reservation count. All statuses count.
-- Empty RESERVATION means an empty result, matching Phase 3's T12 - L12.
-- Expected result rows (2 rows):
-- room_id | building_code | room_number | booking_count
-- RM01 | LIB | 101 | 3
-- RM04 | SCI | 104 | 3
SELECT rm.room_id, b.building_code, rm.room_number,
       COUNT(v.reservation_id) AS booking_count
FROM RESERVATION AS v
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
GROUP BY rm.room_id, b.building_code, rm.room_number
HAVING COUNT(v.reservation_id) = (
    SELECT MAX(counts.booking_count)
    FROM (
        SELECT COUNT(v2.reservation_id) AS booking_count
        FROM RESERVATION AS v2
        GROUP BY v2.room_id
    ) AS counts
)
ORDER BY rm.room_id;

-- Q13. Find students with more than n booked reservations.
-- Expected output: student_id, student_number, first_name, last_name,
-- booking_count for students with COUNT(booked reservations) > 1 by default.
-- Exactly n does not qualify. Other statuses do not contribute to the count.
-- Expected result rows (1 row):
-- student_id | student_number | first_name | last_name | booking_count
-- S01 | S202401 | Ava | Cole | 4
SELECT v.student_id, s.student_number, u.first_name, u.last_name,
       COUNT(v.reservation_id) AS booking_count
FROM RESERVATION AS v
JOIN STUDENT AS s ON s.user_id = v.student_id
JOIN `USER` AS u ON u.user_id = s.user_id
WHERE v.status = 'booked'
GROUP BY v.student_id, s.student_number, u.first_name, u.last_name
HAVING COUNT(v.reservation_id) > @booking_threshold
ORDER BY booking_count DESC, v.student_id;

-- Q14. Find average reservation group size for each room.
-- Expected output: every room, including rooms without reservations, with
-- avg_people across all statuses. No reservations -> NULL, not zero.
-- AVG ignores the NULL row introduced by LEFT JOIN.
-- Expected result rows (7 rows):
-- room_id | building_code | room_number | avg_people
-- RM01 | LIB | 101 | 3.0000
-- RM02 | ENG | 102 | 3.0000
-- RM03 | ART | 103 | 5.5000
-- RM04 | SCI | 104 | 2.0000
-- RM05 | COM | 105 | 1.5000
-- RM06 | DES | 106 | 2.0000
-- RM07 | GRA | 107 | NULL
SELECT rm.room_id, b.building_code, rm.room_number,
       AVG(v.number_of_people) AS avg_people
FROM ROOM AS rm
JOIN BUILDING AS b ON b.building_id = rm.building_id
LEFT JOIN RESERVATION AS v ON v.room_id = rm.room_id
GROUP BY rm.room_id, b.building_code, rm.room_number
ORDER BY rm.room_id;

-- Q15. Find all cancelled reservations.
-- Expected output: cancelled reservation details across all rooms with owner
-- and location labels. Other statuses are excluded; cancelled records remain.
-- Expected result rows (1 row):
-- reservation_id | student_id | room_id | number_of_people | start_time | end_time | status | created_at | student_number | first_name | last_name | building_code | room_number
-- R010 | S02 | RM02 | 2 | 2026-12-15 10:00:00 | 2026-12-15 11:00:00 | cancelled | 2026-12-13 10:00:00 | S202402 | Leo | Chen | ENG | 102
SELECT v.*, s.student_number, u.first_name, u.last_name,
       b.building_code, rm.room_number
FROM RESERVATION AS v
JOIN STUDENT AS s ON s.user_id = v.student_id
JOIN `USER` AS u ON u.user_id = s.user_id
JOIN ROOM AS rm ON rm.room_id = v.room_id
JOIN BUILDING AS b ON b.building_id = rm.building_id
WHERE v.status = 'cancelled'
ORDER BY v.start_time, v.reservation_id;
