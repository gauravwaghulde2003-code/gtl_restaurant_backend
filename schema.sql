-- GTL Utsav Dining — Database Setup
-- Run this in MySQL before starting the app

CREATE DATABASE IF NOT EXISTS gtl_utsav_db;
USE gtl_utsav_db;

CREATE TABLE IF NOT EXISTS users (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    user_id       VARCHAR(50)  UNIQUE NOT NULL,
    email         VARCHAR(100) UNIQUE NOT NULL,
    password      VARCHAR(255) NOT NULL DEFAULT '',
    google_id     VARCHAR(100) DEFAULT NULL,
    mfa_secret    VARCHAR(64)  DEFAULT NULL,
    mfa_enabled   TINYINT(1)   DEFAULT 0,
    created_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

-- Table bookings
CREATE TABLE IF NOT EXISTS bookings (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    user_id     VARCHAR(50)  NOT NULL,
    name        VARCHAR(100) NOT NULL,
    email       VARCHAR(100) NOT NULL,
    phone       VARCHAR(20)  NOT NULL,
    date        DATE         NOT NULL,
    time        TIME         NOT NULL,
    guests      INT          NOT NULL DEFAULT 2,
    message     TEXT         DEFAULT NULL,
    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

-- Table orders
CREATE TABLE IF NOT EXISTS orders (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    user_id     VARCHAR(50)  NOT NULL,
    items       TEXT         NOT NULL,
    total       DECIMAL(10,2) NOT NULL,
    address     TEXT         NOT NULL,
    status      VARCHAR(30)  DEFAULT 'pending',
    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

-- If upgrading existing DB, run:
-- ALTER TABLE users ADD COLUMN mfa_secret VARCHAR(64) DEFAULT NULL;
-- ALTER TABLE users ADD COLUMN mfa_enabled TINYINT(1) DEFAULT 0;
