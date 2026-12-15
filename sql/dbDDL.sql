-- ============================================================
-- CS 5200 Phase 4 - Group 2 - Study Room Reservation System
-- dbDDL.sql : tables (Ziyue), indexes, view, function,
--             trigger and procedure (Shivani)
-- ============================================================

DROP PROCEDURE IF EXISTS cancel_reservation;
DROP PROCEDURE IF EXISTS promote_waitlist;
DROP FUNCTION IF EXISTS room_is_available;
DROP TRIGGER IF EXISTS trg_reservation_initial_history;
DROP VIEW IF EXISTS reservation_details;
DROP TABLE IF EXISTS WAITLIST;
DROP TABLE IF EXISTS RESERVATION_STATUS_HISTORY;
DROP TABLE IF EXISTS NOTIFICATION;
DROP TABLE IF EXISTS ROOM_CLOSURE;
DROP TABLE IF EXISTS CHECK_IN;
DROP TABLE IF EXISTS RESERVATION;
DROP TABLE IF EXISTS ROOM_AMENITY;
DROP TABLE IF EXISTS AMENITY;
DROP TABLE IF EXISTS ROOM;
DROP TABLE IF EXISTS BUILDING;
DROP TABLE IF EXISTS ADMINISTRATOR;
DROP TABLE IF EXISTS STUDENT;
DROP TABLE IF EXISTS `USER`;

CREATE TABLE `USER` (
    user_id varchar(50),
    email varchar(50) NOT NULL,
    first_name varchar(50),
    last_name varchar(50),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id),
    UNIQUE (email),
    CHECK (CAST(email AS BINARY) = CAST(LOWER(email) AS BINARY))
);

CREATE TABLE STUDENT (
    user_id varchar(50),
    student_number varchar(20) not null,
    PRIMARY KEY (user_id),
    UNIQUE (student_number),
    FOREIGN KEY (user_id) REFERENCES `USER`(user_id) ON DELETE CASCADE
);

CREATE TABLE ADMINISTRATOR(
    user_id varchar(50),
    employee_number varchar(50) NOT NULL,
    PRIMARY KEY (user_id),
    UNIQUE (employee_number),
    FOREIGN KEY (user_id) REFERENCES `USER`(user_id) ON DELETE CASCADE
);

CREATE TABLE BUILDING(
    building_id varchar(50),
    building_code varchar(50) NOT NULL UNIQUE,
    building_name varchar(50), 
    address varchar(50),
    PRIMARY KEY (building_id)
);

CREATE TABLE ROOM(
    room_id varchar(50),
    building_id varchar(50) NOT NULL,
    room_number varchar(50) NOT NULL,
    capacity int NOT NULL,
    CHECK (capacity > 0),
    UNIQUE (building_id, room_number),
    PRIMARY KEY (room_id),
    FOREIGN KEY (building_id) REFERENCES BUILDING(building_id) ON DELETE CASCADE
);

CREATE TABLE AMENITY(
    amenity_id varchar(50),
    amenity_name varchar(50) NOT NULL UNIQUE,
    description varchar(50),
    PRIMARY KEY (amenity_id)
);

CREATE TABLE ROOM_AMENITY(
    amenity_id varchar(50),
    room_id varchar(50),
    quantity int NOT NULL,
    PRIMARY KEY (amenity_id, room_id),
    FOREIGN KEY (amenity_id) REFERENCES AMENITY(amenity_id) ON DELETE CASCADE,
    FOREIGN KEY (room_id) REFERENCES ROOM(room_id) ON DELETE CASCADE,
    CHECK (quantity > 0)
);

CREATE TABLE RESERVATION(
    reservation_id varchar(50),
    student_id varchar(50) NOT NULL,
    room_id varchar(50) NOT NULL,
    number_of_people int NOT NULL,
    start_time datetime NOT NULL,
    end_time datetime NOT NULL,
    status varchar(50) NOT NULL,
    created_at datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (reservation_id),
    FOREIGN KEY (student_id) references STUDENT(user_id),
    FOREIGN KEY (room_id) references ROOM(room_id),
    CHECK (status in ('booked', 'checked_in', 'cancelled', 'no_show', 'completed')),
    CHECK (start_time < end_time),
    CHECK (number_of_people > 0)
);

CREATE TABLE CHECK_IN(
    checkin_id varchar(50),
    reservation_id varchar(50) NOT NULL,
    checked_in_at datetime NOT NULL,
    PRIMARY KEY (checkin_id),
    UNIQUE (reservation_id),
    FOREIGN KEY (reservation_id) REFERENCES RESERVATION(reservation_id)
);

CREATE TABLE ROOM_CLOSURE (
    closure_id          varchar(50),
    room_id             varchar(50) NOT NULL,
    created_by_admin_id varchar(50) NOT NULL,
    start_time          datetime NOT NULL,
    end_time            datetime NOT NULL,
    reason              varchar(255),
    created_at          datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (closure_id),
    FOREIGN KEY (room_id)             REFERENCES ROOM(room_id),
    FOREIGN KEY (created_by_admin_id) REFERENCES ADMINISTRATOR(user_id),
    CHECK (start_time < end_time)
);

CREATE TABLE NOTIFICATION (
    notification_id varchar(50),
    reservation_id varchar(50) NOT NULL,
    student_id varchar(50) NOT NULL,
    notification_type varchar(50) NOT NULL,
    message varchar(255),
    created_at datetime NOT NULL default CURRENT_TIMESTAMP,
    read_at datetime,
    primary key (notification_id),
    foreign key (reservation_id) references RESERVATION(reservation_id),
    foreign key (student_id) references STUDENT(user_id),
    CHECK (notification_type IN ('booking_confirmation', 'reservation_update', 'cancellation', 'no_show')),
    CHECK (read_at is NULL or read_at >= created_at)
);

CREATE TABLE RESERVATION_STATUS_HISTORY(
    reservation_id varchar(50),
    event_no int,
    status varchar(50) NOT NULL,
    changed_at datetime NOT NULL,
    change_reason varchar(50),
    PRIMARY KEY (reservation_id, event_no),
    FOREIGN KEY (reservation_id) REFERENCES RESERVATION(reservation_id) ON DELETE CASCADE,
    CHECK (status in ('booked', 'checked_in', 'cancelled', 'no_show', 'completed')),
    CHECK (event_no > 0)
);


-- Index for the availability and conflict queries
-- Students waiting for a room and time that is already taken.
-- replaces_reservation_id: the booking to move there once it frees up (NULL = make a new booking).
CREATE TABLE WAITLIST (
    waitlist_id             varchar(50),
    student_id              varchar(50) NOT NULL,
    room_id                 varchar(50) NOT NULL,
    start_time              datetime NOT NULL,
    end_time                datetime NOT NULL,
    number_of_people        int NOT NULL,
    status                  varchar(20) NOT NULL DEFAULT 'waiting',
    replaces_reservation_id varchar(50) NULL,
    promoted_reservation_id varchar(50) NULL,
    created_at              datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (waitlist_id),
    FOREIGN KEY (student_id) REFERENCES STUDENT(user_id),
    FOREIGN KEY (room_id) REFERENCES ROOM(room_id),
    FOREIGN KEY (replaces_reservation_id) REFERENCES RESERVATION(reservation_id),
    FOREIGN KEY (promoted_reservation_id) REFERENCES RESERVATION(reservation_id),
    CHECK (start_time < end_time),
    CHECK (number_of_people > 0),
    CHECK (status IN ('waiting', 'promoted', 'cancelled', 'expired'))
);

CREATE INDEX idx_res_room_time ON RESERVATION (room_id, start_time, end_time);
CREATE INDEX idx_closure_room_time ON ROOM_CLOSURE (room_id, start_time, end_time);
CREATE INDEX idx_waitlist_room_time ON WAITLIST (room_id, status, start_time, end_time);

-- ------------------------------------------------------------
-- View: reservation details with student, room and building
-- ------------------------------------------------------------
CREATE VIEW reservation_details AS
SELECT r.reservation_id,
       r.status,
       r.start_time,
       r.end_time,
       r.number_of_people,
       s.student_number,
       CONCAT(u.first_name, ' ', u.last_name) AS student_name,
       u.email                                AS student_email,
       b.building_code,
       b.building_name,
       rm.room_number,
       rm.capacity
FROM RESERVATION r
JOIN STUDENT  s  ON s.user_id = r.student_id
JOIN `USER`   u  ON u.user_id = s.user_id
JOIN ROOM     rm ON rm.room_id = r.room_id
JOIN BUILDING b  ON b.building_id = rm.building_id;

DELIMITER //

-- ------------------------------------------------------------
-- Function: is a room free for [p_start, p_end)?
-- Busy if a booked/checked_in reservation or a closure overlaps.
-- ------------------------------------------------------------
CREATE FUNCTION room_is_available(p_room_id VARCHAR(50), p_start DATETIME, p_end DATETIME)
RETURNS BOOLEAN
READS SQL DATA
BEGIN
    IF EXISTS (SELECT 1 FROM RESERVATION
               WHERE room_id = p_room_id
                 AND status IN ('booked', 'checked_in')
                 AND start_time < p_end AND end_time > p_start) THEN
        RETURN FALSE;
    END IF;
    IF EXISTS (SELECT 1 FROM ROOM_CLOSURE
               WHERE room_id = p_room_id
                 AND start_time < p_end AND end_time > p_start) THEN
        RETURN FALSE;
    END IF;
    RETURN TRUE;
END //

-- ------------------------------------------------------------
-- Trigger: every new reservation gets history event 1 ('booked').
-- dbDML.sql should NOT insert event_no 1; only later events.
-- ------------------------------------------------------------
-- Procedure: a room and time just freed up. Give it to whoever
-- has waited longest and still fits, one after another, until
-- nobody else fits. Runs inside the caller's transaction (no
-- COMMIT here). A trigger on RESERVATION cannot insert into
-- RESERVATION itself (MySQL error 1442), so this is a procedure.
-- New bookings it makes still get history row 1 from the trigger.
-- ------------------------------------------------------------
CREATE PROCEDURE promote_waitlist(IN p_room_id VARCHAR(50), IN p_start DATETIME, IN p_end DATETIME)
BEGIN
    DECLARE v_wid, v_student, v_replaces, v_res, v_lock VARCHAR(50);
    DECLARE v_start, v_end DATETIME;
    DECLARE v_people INT;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_wid = NULL;

    -- Same lock as booking and updating: one change to this room at a time.
    SELECT room_id INTO v_lock FROM ROOM WHERE room_id = p_room_id FOR UPDATE;

    promote: LOOP
        SET v_wid = NULL;
        SELECT w.waitlist_id, w.student_id, w.replaces_reservation_id, w.start_time, w.end_time, w.number_of_people
          INTO v_wid, v_student, v_replaces, v_start, v_end, v_people
        FROM WAITLIST w
        JOIN ROOM rm ON rm.room_id = w.room_id
        WHERE w.room_id = p_room_id
          AND w.status = 'waiting'
          AND w.start_time < p_end AND w.end_time > p_start
          AND rm.capacity >= w.number_of_people
          AND room_is_available(w.room_id, w.start_time, w.end_time)
        ORDER BY w.created_at, w.waitlist_id
        LIMIT 1
        FOR UPDATE;

        IF v_wid IS NULL THEN
            LEAVE promote;
        END IF;

        IF v_replaces IS NOT NULL
           AND EXISTS (SELECT 1 FROM RESERVATION WHERE reservation_id = v_replaces AND status = 'booked') THEN
            -- Move the student's existing booking into the freed slot.
            UPDATE RESERVATION
               SET room_id = p_room_id, start_time = v_start, end_time = v_end, number_of_people = v_people
             WHERE reservation_id = v_replaces;
            SET v_res = v_replaces;
            INSERT INTO NOTIFICATION (notification_id, reservation_id, student_id, notification_type, message)
            VALUES (CONCAT('N-', v_wid), v_res, v_student, 'reservation_update',
                    CONCAT('A spot opened up. Your booking moved to room ', p_room_id, ' at ', DATE_FORMAT(v_start, '%H:%i'), '.'));
        ELSE
            -- Make a new booking; the trigger writes its first history row.
            SET v_res = CONCAT('R-', v_wid);
            INSERT INTO RESERVATION (reservation_id, student_id, room_id, number_of_people, start_time, end_time, status, created_at)
            VALUES (v_res, v_student, p_room_id, v_people, v_start, v_end, 'booked', NOW());
            INSERT INTO NOTIFICATION (notification_id, reservation_id, student_id, notification_type, message)
            VALUES (CONCAT('N-', v_wid), v_res, v_student, 'booking_confirmation',
                    CONCAT('A spot opened up. You are booked in room ', p_room_id, ' at ', DATE_FORMAT(v_start, '%H:%i'), '.'));
        END IF;

        UPDATE WAITLIST SET status = 'promoted', promoted_reservation_id = v_res WHERE waitlist_id = v_wid;
    END LOOP;
END //

-- ------------------------------------------------------------
CREATE TRIGGER trg_reservation_initial_history
AFTER INSERT ON RESERVATION
FOR EACH ROW
BEGIN
    INSERT INTO RESERVATION_STATUS_HISTORY (reservation_id, event_no, status, changed_at, change_reason)
    VALUES (NEW.reservation_id, 1, 'booked', COALESCE(NEW.created_at, NOW()), 'Reservation created');
END //

-- ------------------------------------------------------------
-- Procedure: cancel a booked reservation in one transaction.
-- Sets status to cancelled, adds the next history event and
-- sends a cancellation notification to the owner.
-- Usage: CALL cancel_reservation('R003', 'Student cancelled');
-- ------------------------------------------------------------
CREATE PROCEDURE cancel_reservation(IN p_reservation_id VARCHAR(50), IN p_reason VARCHAR(50))
BEGIN
    DECLARE v_status  VARCHAR(50);
    DECLARE v_student VARCHAR(50);
    DECLARE v_next    INT;
    DECLARE v_room    VARCHAR(50);
    DECLARE v_start, v_end DATETIME;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT status, student_id, room_id, start_time, end_time
      INTO v_status, v_student, v_room, v_start, v_end
    FROM RESERVATION
    WHERE reservation_id = p_reservation_id
    FOR UPDATE;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Reservation not found';
    END IF;
    IF v_status <> 'booked' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only booked reservations can be cancelled';
    END IF;

    UPDATE RESERVATION SET status = 'cancelled' WHERE reservation_id = p_reservation_id;

    SELECT COALESCE(MAX(event_no), 0) + 1 INTO v_next
    FROM RESERVATION_STATUS_HISTORY
    WHERE reservation_id = p_reservation_id;

    INSERT INTO RESERVATION_STATUS_HISTORY (reservation_id, event_no, status, changed_at, change_reason)
    VALUES (p_reservation_id, v_next, 'cancelled', NOW(), p_reason);

    INSERT INTO NOTIFICATION (notification_id, reservation_id, student_id, notification_type, message)
    VALUES (CONCAT('N-', p_reservation_id, '-', v_next), p_reservation_id, v_student, 'cancellation',
            CONCAT('Your reservation ', p_reservation_id, ' was cancelled.'));

    -- The slot is free now: whoever waited longest gets it, in this same transaction.
    CALL promote_waitlist(v_room, v_start, v_end);

    COMMIT;
END //

DELIMITER ;
