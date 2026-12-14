-- CS 5200 | Phase 5 | Group 2 | Meixuan Li
-- Load once into a fresh schema after dbDDL.sql. Fictional accounts.
-- Campus time (America/Los_Angeles), December 15, 2026.
-- S01 check-in: R012 [10:10,10:25), backup R013 [10:15,10:30).
-- Keep R008 and R009 for update and cancellation. RM07 has no reservations.
-- At 09:45 RM01 is occupied and RM02 is closed.

START TRANSACTION;

INSERT INTO `USER` (user_id, email, first_name, last_name, created_at) VALUES
    ('S01', 'ava.cole@example.edu', 'Ava', 'Cole', '2026-10-23 09:00:00'),
    ('S02', 'leo.chen@example.edu', 'Leo', 'Chen', '2026-10-23 09:00:00'),
    ('S03', 'mia.park@example.edu', 'Mia', 'Park', '2026-10-23 09:00:00'),
    ('S04', 'noah.diaz@example.edu', 'Noah', 'Diaz', '2026-10-23 09:00:00'),
    ('S05', 'iris.ng@example.edu', 'Iris', 'Ng', '2026-10-23 09:00:00'),
    ('S06', 'owen.bell@example.edu', 'Owen', 'Bell', '2026-10-23 09:00:00'),
    ('S07', 'lina.kim@example.edu', 'Lina', 'Kim', '2026-10-23 09:00:00'),
    ('A01', 'sam.reed@example.edu', 'Sam', 'Reed', '2026-10-23 09:00:00'),
    ('A02', 'nora.lane@example.edu', 'Nora', 'Lane', '2026-10-23 09:00:00'),
    ('A03', 'ian.west@example.edu', 'Ian', 'West', '2026-10-23 09:00:00'),
    ('A04', 'jade.lin@example.edu', 'Jade', 'Lin', '2026-10-23 09:00:00'),
    ('A05', 'alex.tran@example.edu', 'Alex', 'Tran', '2026-10-23 09:00:00'),
    ('A06', 'eva.dunn@example.edu', 'Eva', 'Dunn', '2026-10-23 09:00:00'),
    ('A07', 'ben.ross@example.edu', 'Ben', 'Ross', '2026-10-23 09:00:00');

INSERT INTO STUDENT (user_id, student_number) VALUES
    ('S01', 'S202401'),
    ('S02', 'S202402'),
    ('S03', 'S202403'),
    ('S04', 'S202404'),
    ('S05', 'S202405'),
    ('S06', 'S202406'),
    ('S07', 'S202407');

INSERT INTO ADMINISTRATOR (user_id, employee_number) VALUES
    ('A01', 'A202401'),
    ('A02', 'A202402'),
    ('A03', 'A202403'),
    ('A04', 'A202404'),
    ('A05', 'A202405'),
    ('A06', 'A202406'),
    ('A07', 'A202407');

INSERT INTO BUILDING (building_id, building_code, building_name, address) VALUES
    ('B01', 'LIB', 'Library', '10 Campus Way'),
    ('B02', 'ENG', 'Engineering', '20 Campus Way'),
    ('B03', 'ART', 'Arts', '30 Campus Way'),
    ('B04', 'SCI', 'Science', '40 Campus Way'),
    ('B05', 'COM', 'Commons', '50 Campus Way'),
    ('B06', 'DES', 'Design', '60 Campus Way'),
    ('B07', 'GRA', 'Graduate Center', '70 Campus Way');

INSERT INTO ROOM (room_id, building_id, room_number, capacity) VALUES
    ('RM01', 'B01', '101', 6),
    ('RM02', 'B02', '102', 4),
    ('RM03', 'B03', '103', 8),
    ('RM04', 'B04', '104', 3),
    ('RM05', 'B05', '105', 4),
    ('RM06', 'B06', '106', 2),
    ('RM07', 'B07', '107', 10);

INSERT INTO AMENITY (amenity_id, amenity_name, description) VALUES
    ('AM01', 'Whiteboard', 'Dry-erase board'),
    ('AM02', 'Monitor', 'External display'),
    ('AM03', 'Projector', 'Ceiling projector'),
    ('AM04', 'Speakerphone', 'Conference phone'),
    ('AM05', 'Webcam', 'USB camera'),
    ('AM06', 'Charging hub', 'Multiport USB charger'),
    ('AM07', 'Desk lamp', 'Adjustable reading light');

INSERT INTO ROOM_AMENITY (room_id, amenity_id, quantity) VALUES
    ('RM01', 'AM01', 2),
    ('RM01', 'AM02', 1),
    ('RM02', 'AM01', 1),
    ('RM03', 'AM03', 1),
    ('RM04', 'AM04', 1),
    ('RM05', 'AM05', 1),
    ('RM06', 'AM06', 2),
    ('RM07', 'AM07', 3),
    ('RM07', 'AM01', 1);

-- The DDL trigger inserts booked event 1 for every reservation.
INSERT INTO RESERVATION (reservation_id, student_id, room_id, number_of_people, start_time, end_time, status, created_at) VALUES
    ('R001', 'S01', 'RM01', 2, '2026-12-09 09:00:00', '2026-12-09 10:00:00', 'completed', '2026-12-07 09:00:00'),
    ('R002', 'S02', 'RM02', 4, '2026-12-10 10:00:00', '2026-12-10 11:00:00', 'completed', '2026-12-08 10:00:00'),
    ('R003', 'S03', 'RM03', 5, '2026-12-11 13:00:00', '2026-12-11 14:00:00', 'completed', '2026-12-09 13:00:00'),
    ('R004', 'S04', 'RM04', 3, '2026-12-12 14:00:00', '2026-12-12 15:00:00', 'completed', '2026-12-10 14:00:00'),
    ('R005', 'S05', 'RM05', 1, '2026-12-13 11:00:00', '2026-12-13 12:00:00', 'completed', '2026-12-11 11:00:00'),
    ('R006', 'S06', 'RM06', 2, '2026-12-14 09:00:00', '2026-12-14 10:00:00', 'completed', '2026-12-12 09:00:00'),
    ('123', 'S07', 'RM01', 3, '2026-12-15 09:00:00', '2026-12-15 10:00:00', 'checked_in', '2026-12-13 09:00:00'),
    ('R008', 'S01', 'RM01', 4, '2026-12-15 13:00:00', '2026-12-15 14:00:00', 'booked', '2026-12-13 13:00:00'),
    ('R009', 'S01', 'RM03', 6, '2026-12-16 10:00:00', '2026-12-16 11:00:00', 'booked', '2026-12-14 10:00:00'),
    ('R010', 'S02', 'RM02', 2, '2026-12-15 10:00:00', '2026-12-15 11:00:00', 'cancelled', '2026-12-13 10:00:00'),
    ('R012', 'S01', 'RM04', 2, '2026-12-15 10:10:00', '2026-12-15 10:40:00', 'booked', '2026-12-13 09:40:00'),
    ('R013', 'S01', 'RM05', 2, '2026-12-15 10:15:00', '2026-12-15 10:45:00', 'booked', '2026-12-13 09:55:00'),
    ('R011', 'S03', 'RM04', 1, '2026-12-14 14:00:00', '2026-12-14 15:00:00', 'no_show', '2026-12-12 14:00:00');

INSERT INTO CHECK_IN (checkin_id, reservation_id, checked_in_at) VALUES
    ('CI-R001', 'R001', '2026-12-09 09:02:00'),
    ('CI-R002', 'R002', '2026-12-10 10:02:00'),
    ('CI-R003', 'R003', '2026-12-11 13:02:00'),
    ('CI-R004', 'R004', '2026-12-12 14:02:00'),
    ('CI-R005', 'R005', '2026-12-13 11:02:00'),
    ('CI-R006', 'R006', '2026-12-14 09:02:00'),
    ('CI-123', '123', '2026-12-15 09:02:00');

INSERT INTO ROOM_CLOSURE (closure_id, room_id, created_by_admin_id, start_time, end_time, reason, created_at) VALUES
    ('C01', 'RM01', 'A01', '2026-12-17 09:00:00', '2026-12-17 12:00:00', 'Lighting repair', '2026-12-14 12:00:00'),
    ('C02', 'RM02', 'A02', '2026-12-15 09:00:00', '2026-12-15 12:00:00', 'Door lock replacement', '2026-12-14 12:00:00'),
    ('C03', 'RM03', 'A03', '2026-12-17 09:00:00', '2026-12-17 12:00:00', 'Projector maintenance', '2026-12-14 12:00:00'),
    ('C04', 'RM04', 'A04', '2026-12-17 09:00:00', '2026-12-17 12:00:00', 'Carpet cleaning', '2026-12-14 12:00:00'),
    ('C05', 'RM05', 'A05', '2026-12-17 09:00:00', '2026-12-17 12:00:00', 'Network upgrade', '2026-12-14 12:00:00'),
    ('C06', 'RM06', 'A06', '2026-12-17 09:00:00', '2026-12-17 12:00:00', 'Desk replacement', '2026-12-14 12:00:00'),
    ('C07', 'RM07', 'A07', '2026-12-17 09:00:00', '2026-12-17 12:00:00', 'Window repair', '2026-12-14 12:00:00');

INSERT INTO NOTIFICATION (notification_id, reservation_id, student_id, notification_type, message, created_at, read_at) VALUES
    ('N-R001', 'R001', 'S01', 'booking_confirmation', 'Your room is reserved.', '2026-12-07 09:00:00', '2026-12-07 09:05:00'),
    ('N-R002', 'R002', 'S02', 'booking_confirmation', 'Your room is reserved.', '2026-12-08 10:00:00', '2026-12-08 10:05:00'),
    ('N-R003', 'R003', 'S03', 'booking_confirmation', 'Your room is reserved.', '2026-12-09 13:00:00', '2026-12-09 13:05:00'),
    ('N-R004', 'R004', 'S04', 'booking_confirmation', 'Your room is reserved.', '2026-12-10 14:00:00', '2026-12-10 14:05:00'),
    ('N-123', '123', 'S07', 'booking_confirmation', 'Your room is reserved.', '2026-12-13 09:00:00', NULL),
    ('N-R008', 'R008', 'S01', 'booking_confirmation', 'Your room is reserved.', '2026-12-13 13:00:00', NULL),
    ('N-R009', 'R009', 'S01', 'booking_confirmation', 'Your room is reserved.', '2026-12-14 10:00:00', NULL),
    ('N-R010', 'R010', 'S02', 'cancellation', 'Booking cancelled.', '2026-12-14 10:00:00', NULL),
    ('N-R012', 'R012', 'S01', 'booking_confirmation', 'Your room is reserved.', '2026-12-13 09:40:00', NULL),
    ('N-R013', 'R013', 'S01', 'booking_confirmation', 'Your room is reserved.', '2026-12-13 09:55:00', NULL),
    ('N-R011', 'R011', 'S03', 'no_show', 'No check-in was recorded.', '2026-12-14 15:00:00', NULL);

INSERT INTO RESERVATION_STATUS_HISTORY (reservation_id, event_no, status, changed_at, change_reason) VALUES
    ('R001', 2, 'checked_in', '2026-12-09 09:02:00', 'Student checked in'),
    ('R001', 3, 'completed', '2026-12-09 10:00:00', 'Reservation ended'),
    ('R002', 2, 'checked_in', '2026-12-10 10:02:00', 'Student checked in'),
    ('R002', 3, 'completed', '2026-12-10 11:00:00', 'Reservation ended'),
    ('R003', 2, 'checked_in', '2026-12-11 13:02:00', 'Student checked in'),
    ('R003', 3, 'completed', '2026-12-11 14:00:00', 'Reservation ended'),
    ('R004', 2, 'checked_in', '2026-12-12 14:02:00', 'Student checked in'),
    ('R004', 3, 'completed', '2026-12-12 15:00:00', 'Reservation ended'),
    ('R005', 2, 'checked_in', '2026-12-13 11:02:00', 'Student checked in'),
    ('R005', 3, 'completed', '2026-12-13 12:00:00', 'Reservation ended'),
    ('R006', 2, 'checked_in', '2026-12-14 09:02:00', 'Student checked in'),
    ('R006', 3, 'completed', '2026-12-14 10:00:00', 'Reservation ended'),
    ('123', 2, 'checked_in', '2026-12-15 09:02:00', 'Student checked in'),
    ('R010', 2, 'cancelled', '2026-12-14 10:00:00', 'Cancelled by owner'),
    ('R011', 2, 'no_show', '2026-12-14 15:00:00', 'No check-in recorded');

-- Waitlist: who is waiting for a room and time that is taken.
-- W01/W02 wait for R009's slot (ART 103, Dec 16 10:00). Cancel R009 and Leo (W01) gets it.
INSERT INTO WAITLIST (waitlist_id, student_id, room_id, start_time, end_time, number_of_people, status, replaces_reservation_id, promoted_reservation_id, created_at) VALUES
    ('W01', 'S02', 'RM03', '2026-12-16 10:00:00', '2026-12-16 11:00:00', 7, 'waiting',   NULL, NULL,   '2026-12-14 11:00:00'),
    ('W02', 'S05', 'RM03', '2026-12-16 10:00:00', '2026-12-16 11:00:00', 5, 'waiting',   NULL, NULL,   '2026-12-14 12:00:00'),
    ('W03', 'S04', 'RM01', '2026-12-15 13:00:00', '2026-12-15 14:00:00', 3, 'waiting',   NULL, NULL,   '2026-12-14 09:30:00'),
    ('W04', 'S06', 'RM01', '2026-12-15 09:00:00', '2026-12-15 10:00:00', 2, 'expired',   NULL, NULL,   '2026-12-13 10:00:00'),
    ('W05', 'S03', 'RM02', '2026-12-10 10:00:00', '2026-12-10 11:00:00', 4, 'expired',   NULL, NULL,   '2026-12-09 08:00:00'),
    ('W06', 'S07', 'RM04', '2026-12-12 14:00:00', '2026-12-12 15:00:00', 2, 'expired',   NULL, NULL,   '2026-12-11 08:00:00'),
    ('W07', 'S07', 'RM05', '2026-12-13 11:00:00', '2026-12-13 12:00:00', 1, 'cancelled', NULL, NULL,   '2026-12-12 08:00:00'),
    ('W08', 'S03', 'RM03', '2026-12-11 13:00:00', '2026-12-11 14:00:00', 5, 'promoted',  NULL, 'R003', '2026-12-08 09:00:00');

COMMIT;
