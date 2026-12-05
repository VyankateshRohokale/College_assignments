-- JDBC MySQL database
CREATE DATABASE IF NOT EXISTS jdbc_demo;
USE jdbc_demo;

-- Used by CRUD_PreparedStatement and ResultSetDemo
DROP TABLE IF EXISTS COMPANY;

CREATE TABLE COMPANY (
    ID INT NOT NULL,
    NAME VARCHAR(50) NOT NULL,
    AGE INT NOT NULL,
    ADDRESS VARCHAR(50),
    SALARY INT,
    PRIMARY KEY (ID)
);

-- Used by prepared_statement, statement, and callable_statement
DROP PROCEDURE IF EXISTS add_student;
DROP TABLE IF EXISTS student;

CREATE TABLE student (
    rollno INT NOT NULL,
    name VARCHAR(50) NOT NULL,
    PRIMARY KEY (rollno)
);

-- Stored procedure used by callable_statement
DELIMITER //

CREATE PROCEDURE add_student(
    IN p_rollno INT,
    IN p_name VARCHAR(50),
    OUT p_success INT
)
BEGIN
    INSERT INTO student (rollno, name)
    VALUES (p_rollno, p_name);
    SET p_success = 1;
END //

DELIMITER ;
