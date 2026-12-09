-- ============================================================================
-- LogiFlow MySQL Relational & Analytics Warehouse Schema
-- Compatible with MySQL 8.0+
-- ============================================================================

CREATE DATABASE IF NOT EXISTS logiflow_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE logiflow_db;

CREATE TABLE IF NOT EXISTS hubs (
    hub_id VARCHAR(20) NOT NULL,
    hub_name VARCHAR(120) NOT NULL,
    city VARCHAR(80) NOT NULL,
    state VARCHAR(80) NOT NULL,
    capacity INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (hub_id),
    UNIQUE KEY uq_hubs_name (hub_name),
    KEY idx_hubs_city (city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS customers (
    customer_id VARCHAR(20) NOT NULL,
    customer_name VARCHAR(120) NOT NULL,
    segment VARCHAR(40) NOT NULL,
    primary_city VARCHAR(80) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (customer_id),
    KEY idx_customers_city (primary_city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS shipments (
    shipment_id VARCHAR(25) NOT NULL,
    awb_number VARCHAR(25) NOT NULL,
    customer_id VARCHAR(20) NOT NULL,
    origin_city VARCHAR(80) NOT NULL,
    destination_city VARCHAR(80) NOT NULL,
    origin_hub VARCHAR(120) NOT NULL,
    destination_hub VARCHAR(120) NOT NULL,
    shipment_type VARCHAR(30) NOT NULL,
    booking_date DATETIME NOT NULL,
    expected_delivery_date DATETIME NOT NULL,
    actual_delivery_date DATETIME NULL,
    shipment_status VARCHAR(40) NOT NULL,
    delivery_attempts INT NOT NULL DEFAULT 0,
    weight DECIMAL(8, 2) NOT NULL,
    distance_km DECIMAL(8, 2) NOT NULL,
    delivery_duration_hours DECIMAL(10, 2) NULL,
    delivery_delay_hours DECIMAL(10, 2) NULL,
    is_delayed TINYINT(1) NOT NULL DEFAULT 0,
    is_rto TINYINT(1) NOT NULL DEFAULT 0,
    first_attempt_success TINYINT(1) NOT NULL DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (shipment_id),
    UNIQUE KEY uq_shipments_awb (awb_number),
    KEY idx_shipments_booking_date (booking_date),
    KEY idx_shipments_status (shipment_status),
    KEY idx_shipments_origin_city (origin_city),
    KEY idx_shipments_dest_city (destination_city),
    KEY idx_shipments_origin_hub (origin_hub),
    KEY idx_shipments_dest_hub (destination_hub),
    CONSTRAINT fk_shipments_customer FOREIGN KEY (customer_id)
        REFERENCES customers (customer_id),
    CONSTRAINT fk_shipments_origin_hub FOREIGN KEY (origin_hub)
        REFERENCES hubs (hub_name),
    CONSTRAINT fk_shipments_dest_hub FOREIGN KEY (destination_hub)
        REFERENCES hubs (hub_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS tracking_events (
    event_id VARCHAR(30) NOT NULL,
    shipment_id VARCHAR(25) NOT NULL,
    event_timestamp DATETIME NOT NULL,
    current_location VARCHAR(80) NOT NULL,
    hub_name VARCHAR(120) NOT NULL,
    event_status VARCHAR(40) NOT NULL,
    remarks VARCHAR(255) NULL,
    PRIMARY KEY (event_id),
    UNIQUE KEY uq_tracking_shipment_ts_status (shipment_id, event_timestamp, event_status),
    KEY idx_tracking_shipment_ts (shipment_id, event_timestamp),
    KEY idx_tracking_hub (hub_name),
    CONSTRAINT fk_tracking_shipment FOREIGN KEY (shipment_id)
        REFERENCES shipments (shipment_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dim_date (
    date_key INT NOT NULL,
    full_date DATE NOT NULL,
    day_of_week VARCHAR(15) NOT NULL,
    week_of_year INT NOT NULL,
    month_num INT NOT NULL,
    month_name VARCHAR(15) NOT NULL,
    quarter_num INT NOT NULL,
    year_num INT NOT NULL,
    is_weekend TINYINT(1) NOT NULL DEFAULT 0,
    PRIMARY KEY (date_key),
    UNIQUE KEY uq_dim_date_full (full_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dim_hub (
    hub_key INT NOT NULL AUTO_INCREMENT,
    hub_id VARCHAR(20) NOT NULL,
    hub_name VARCHAR(120) NOT NULL,
    city VARCHAR(80) NOT NULL,
    state VARCHAR(80) NOT NULL,
    capacity INT NOT NULL,
    PRIMARY KEY (hub_key),
    UNIQUE KEY uq_dim_hub_id (hub_id),
    UNIQUE KEY uq_dim_hub_name (hub_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS fact_shipment_performance (
    fact_id BIGINT NOT NULL AUTO_INCREMENT,
    shipment_id VARCHAR(25) NOT NULL,
    booking_date_key INT NOT NULL,
    origin_hub_key INT NOT NULL,
    destination_hub_key INT NOT NULL,
    shipment_type VARCHAR(30) NOT NULL,
    shipment_status VARCHAR(40) NOT NULL,
    weight DECIMAL(8, 2) NOT NULL,
    distance_km DECIMAL(8, 2) NOT NULL,
    delivery_attempts INT NOT NULL DEFAULT 0,
    delivery_duration_hours DECIMAL(10, 2) NULL,
    delivery_delay_hours DECIMAL(10, 2) NULL,
    is_delivered TINYINT(1) NOT NULL DEFAULT 0,
    is_delayed TINYINT(1) NOT NULL DEFAULT 0,
    is_rto TINYINT(1) NOT NULL DEFAULT 0,
    first_attempt_success TINYINT(1) NOT NULL DEFAULT 0,
    PRIMARY KEY (fact_id),
    UNIQUE KEY uq_fact_shipment_id (shipment_id),
    KEY idx_fact_date (booking_date_key),
    KEY idx_fact_origin_hub (origin_hub_key),
    KEY idx_fact_dest_hub (destination_hub_key),
    KEY idx_fact_status (shipment_status),
    CONSTRAINT fk_fact_shipment FOREIGN KEY (shipment_id)
        REFERENCES shipments (shipment_id) ON DELETE CASCADE,
    CONSTRAINT fk_fact_date FOREIGN KEY (booking_date_key)
        REFERENCES dim_date (date_key),
    CONSTRAINT fk_fact_origin_hub FOREIGN KEY (origin_hub_key)
        REFERENCES dim_hub (hub_key),
    CONSTRAINT fk_fact_dest_hub FOREIGN KEY (destination_hub_key)
        REFERENCES dim_hub (hub_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS etl_pipeline_runs (
    run_id VARCHAR(40) NOT NULL,
    started_at DATETIME NOT NULL,
    finished_at DATETIME NULL,
    status VARCHAR(20) NOT NULL,
    shipments_extracted INT NOT NULL DEFAULT 0,
    events_extracted INT NOT NULL DEFAULT 0,
    shipments_valid INT NOT NULL DEFAULT 0,
    events_valid INT NOT NULL DEFAULT 0,
    shipments_loaded INT NOT NULL DEFAULT 0,
    events_loaded INT NOT NULL DEFAULT 0,
    duplicate_records INT NOT NULL DEFAULT 0,
    missing_value_records INT NOT NULL DEFAULT 0,
    invalid_records INT NOT NULL DEFAULT 0,
    error_message TEXT NULL,
    PRIMARY KEY (run_id),
    KEY idx_etl_started_at (started_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
