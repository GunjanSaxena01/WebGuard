-- WEBGUARD MySQL Database Schema
-- Stores real infrastructure monitoring snapshots and service state transitions.

CREATE DATABASE IF NOT EXISTS webguard
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE webguard;

CREATE TABLE IF NOT EXISTS monitoring_history (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  cpu_percent DECIMAL(5, 2) NOT NULL,
  ram_percent DECIMAL(5, 2) NOT NULL,
  disk_percent DECIMAL(5, 2) NOT NULL,
  apache_status VARCHAR(16) NOT NULL,
  flask_status VARCHAR(16) NOT NULL,
  mysql_status VARCHAR(16) NOT NULL,
  apache_response_ms DECIMAL(8, 2) NULL,
  flask_response_ms DECIMAL(8, 2) NULL,
  mysql_response_ms DECIMAL(8, 2) NULL,
  overall_status VARCHAR(16) NOT NULL,
  recorded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  INDEX idx_recorded_at (recorded_at)
);

CREATE TABLE IF NOT EXISTS service_events (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  service_name VARCHAR(64) NOT NULL,
  previous_status VARCHAR(16) NULL,
  new_status VARCHAR(16) NOT NULL,
  message VARCHAR(512) NOT NULL,
  source VARCHAR(32) NOT NULL DEFAULT 'monitor',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  INDEX idx_created_at (created_at),
  INDEX idx_service_name (service_name)
);

CREATE TABLE IF NOT EXISTS service_acknowledgements (
  service_name VARCHAR(64) NOT NULL,
  acknowledged_by VARCHAR(64) NOT NULL DEFAULT 'noc-operator',
  comment VARCHAR(512) NOT NULL,
  status_at_ack VARCHAR(16) NOT NULL DEFAULT 'WARNING',
  acknowledged_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (service_name)
);
