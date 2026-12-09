-- ============================================================================
-- LogiFlow Core Logistics Performance Analytical SQL Queries
-- ============================================================================

-- 1. Total shipments
SELECT
    COUNT(*) AS total_shipments
FROM fact_shipment_performance;

-- 2. Delivered shipments
SELECT
    SUM(is_delivered) AS delivered_shipments
FROM fact_shipment_performance;

-- 3. Delayed shipments (among delivered shipments)
SELECT
    SUM(CASE WHEN is_delivered = 1 AND is_delayed = 1 THEN 1 ELSE 0 END) AS delayed_shipments
FROM fact_shipment_performance;

-- 4. Delivery success rate (%)
SELECT
    ROUND(100.0 * SUM(is_delivered) / NULLIF(COUNT(*), 0), 2) AS delivery_success_rate_pct
FROM fact_shipment_performance;

-- 5. Average delivery duration (hours)
SELECT
    ROUND(AVG(delivery_duration_hours), 2) AS avg_delivery_duration_hours
FROM fact_shipment_performance
WHERE is_delivered = 1;

-- 6. Hub-wise shipment performance (destination hub)
SELECT
    h.hub_name,
    h.city,
    h.capacity,
    COUNT(f.shipment_id) AS total_shipments,
    SUM(f.is_delivered) AS delivered_shipments,
    SUM(CASE WHEN f.is_delivered = 1 AND f.is_delayed = 1 THEN 1 ELSE 0 END) AS delayed_shipments,
    ROUND(100.0 * SUM(f.is_delivered) / NULLIF(COUNT(f.shipment_id), 0), 2) AS delivery_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN f.is_delivered = 1 AND f.is_delayed = 1 THEN 1 ELSE 0 END) / NULLIF(SUM(f.is_delivered), 0), 2) AS delay_rate_pct,
    ROUND(AVG(CASE WHEN f.is_delivered = 1 THEN f.delivery_duration_hours END), 2) AS avg_delivery_hours
FROM fact_shipment_performance f
JOIN dim_hub h ON f.destination_hub_key = h.hub_key
GROUP BY h.hub_key, h.hub_name, h.city, h.capacity
ORDER BY total_shipments DESC;

-- 7. City-wise delivery performance (destination city)
SELECT
    s.destination_city AS city,
    COUNT(*) AS total_shipments,
    SUM(CASE WHEN s.shipment_status = 'Delivered' THEN 1 ELSE 0 END) AS delivered_shipments,
    SUM(CASE WHEN s.shipment_status = 'Delivered' AND s.is_delayed = 1 THEN 1 ELSE 0 END) AS delayed_shipments,
    SUM(s.is_rto) AS rto_shipments,
    ROUND(100.0 * SUM(CASE WHEN s.shipment_status = 'Delivered' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS delivery_success_rate_pct,
    ROUND(AVG(CASE WHEN s.shipment_status = 'Delivered' THEN s.delivery_duration_hours END), 2) AS avg_delivery_hours
FROM shipments s
GROUP BY s.destination_city
ORDER BY total_shipments DESC;

-- 8. Return-to-origin (RTO) percentage
SELECT
    SUM(is_rto) AS rto_shipments,
    ROUND(100.0 * SUM(is_rto) / NULLIF(COUNT(*), 0), 2) AS rto_percentage
FROM fact_shipment_performance;

-- 9. First-attempt delivery success rate (%)
SELECT
    SUM(first_attempt_success) AS first_attempt_delivered,
    ROUND(100.0 * SUM(first_attempt_success) / NULLIF(SUM(is_delivered), 0), 2) AS first_attempt_success_rate_pct
FROM fact_shipment_performance;

-- 10. Daily shipment trends
SELECT
    d.full_date AS booking_date,
    COUNT(f.shipment_id) AS total_shipments,
    SUM(f.is_delivered) AS delivered_shipments,
    SUM(CASE WHEN f.is_delivered = 1 AND f.is_delayed = 1 THEN 1 ELSE 0 END) AS delayed_shipments,
    SUM(f.is_rto) AS rto_shipments
FROM fact_shipment_performance f
JOIN dim_date d ON f.booking_date_key = d.date_key
GROUP BY d.full_date
ORDER BY d.full_date ASC;
