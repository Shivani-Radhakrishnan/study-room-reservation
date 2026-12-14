-- ============================================================
-- CS 5200 Phase 4 - Group 2 - Study Room Reservation System
-- dbDROP.sql : removes every object created by dbDDL.sql so the
--              database can be rebuilt from a clean state.
-- Order: procedure, function, trigger, view, then tables from
-- the most dependent to the least dependent.
-- ============================================================

DROP PROCEDURE IF EXISTS cancel_reservation;
DROP PROCEDURE IF EXISTS promote_waitlist;
DROP FUNCTION  IF EXISTS room_is_available;
DROP TRIGGER   IF EXISTS trg_reservation_initial_history;
DROP VIEW      IF EXISTS reservation_details;

-- Indexes are dropped together with their tables.
DROP TABLE IF EXISTS WAITLIST;
DROP TABLE IF EXISTS RESERVATION_STATUS_HISTORY;
DROP TABLE IF EXISTS NOTIFICATION;
DROP TABLE IF EXISTS CHECK_IN;
DROP TABLE IF EXISTS ROOM_CLOSURE;
DROP TABLE IF EXISTS RESERVATION;
DROP TABLE IF EXISTS ROOM_AMENITY;
DROP TABLE IF EXISTS AMENITY;
DROP TABLE IF EXISTS ROOM;
DROP TABLE IF EXISTS BUILDING;
DROP TABLE IF EXISTS ADMINISTRATOR;
DROP TABLE IF EXISTS STUDENT;
DROP TABLE IF EXISTS `USER`;
