-- M1. Raw CSVs -> one clean row per real order. Run from the repo root (DuckDB).
-- Everything is read as text first so that no bad value is silently coerced.
CREATE OR REPLACE TABLE raw_orders AS
SELECT row_number() OVER () AS raw_row, *
FROM read_csv('data/raw/orders.csv', all_varchar = true);

CREATE OR REPLACE TABLE customers  AS FROM 'data/raw/customers.csv';
CREATE OR REPLACE TABLE stores     AS FROM 'data/raw/stores.csv';
CREATE OR REPLACE TABLE riders     AS FROM 'data/raw/riders.csv';
CREATE OR REPLACE TABLE experiment AS FROM 'data/raw/experiment_assignment.csv';
CREATE OR REPLACE TABLE rider_cost AS FROM 'data/raw/cost_rider_by_hour.csv';
CREATE OR REPLACE TABLE cost_sheet AS FROM read_json('data/raw/cost_sheet.json');

-- 1. Standardise types, city names and timestamps.
--    lower(trim()) matters: 'bengaluru ' and 'hyderabad ' carry a trailing space.
--    An unknown spelling becomes NULL, and the pipeline's checks then fail loudly.
CREATE OR REPLACE TABLE std_orders AS
SELECT
  raw_row, order_id, customer_id, store_id, rider_id,
  city AS raw_city,
  CASE
    WHEN lower(trim(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
    WHEN lower(trim(city)) IN ('mumbai', 'bombay')              THEN 'Mumbai'
    WHEN lower(trim(city)) IN ('gurugram', 'gurgaon')           THEN 'Gurugram'
    WHEN lower(trim(city)) IN ('hyderabad', 'hyd')              THEN 'Hyderabad'
  END AS city,
  source_system,
  created_at AS raw_created_at,
  -- legacy_pos stamps UTC (ISO format, trailing Z); app stamps IST. IST = UTC + 5:30.
  CASE WHEN created_at LIKE '%Z'
       THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE
       ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S')
  END AS ts_ist,
  status,
  gmv::DOUBLE AS gmv, discount::DOUBLE AS discount, delivery_fee::DOUBLE AS delivery_fee,
  promo_code,
  promised_minutes::INT AS promised_minutes, delivered_minutes::DOUBLE AS delivered_minutes,
  is_test = 'True' AS is_test
FROM raw_orders;

-- 2. One row per order_id. Done AFTER standardising, because the copies differ in
--    city spelling and in UTC/IST format. Refund rows have their own id ('...-R').
CREATE OR REPLACE TABLE dedup_orders AS
SELECT * EXCLUDE (rn) FROM (
  SELECT *, row_number() OVER (PARTITION BY order_id ORDER BY raw_row) AS rn FROM std_orders
) WHERE rn = 1;

-- 3. Refunds: negative rows, linked back to the order they refund.
--    Each is stamped exactly 6 hours after its order, so its own timestamp puts it in
--    the wrong hour band. Always use the ORIGINAL order's time.
CREATE OR REPLACE TABLE refunds AS
SELECT regexp_replace(order_id, '-R$', '') AS order_id, -gmv AS refund_gmv, ts_ist AS refund_ts_ist
FROM dedup_orders WHERE status = 'REFUNDED' AND NOT is_test;

-- 4. The analysis table: delivered, non-test, de-duplicated orders.
CREATE OR REPLACE TABLE orders AS
SELECT
  o.order_id, o.customer_id, o.store_id, o.rider_id, o.city, o.source_system, o.ts_ist,
  o.ts_ist::DATE                             AS order_date,
  hour(o.ts_ist)                             AS order_hour,
  hour(o.ts_ist) < 4                         AS is_night,
  o.ts_ist >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch,
  datediff('day', DATE '2026-08-03', o.ts_ist::DATE) // 7 + 1 AS week_no,
  CASE WHEN hour(o.ts_ist) < 4  THEN '1. Night 00-04'
       WHEN hour(o.ts_ist) < 10 THEN '2. Morning 06-10'
       WHEN hour(o.ts_ist) < 16 THEN '3. Midday 10-16'
       WHEN hour(o.ts_ist) < 22 THEN '4. Evening 16-22'
       ELSE '5. Late 22-24' END              AS hour_band,
  o.gmv, o.discount, o.delivery_fee, o.promo_code,
  o.promised_minutes, o.delivered_minutes,
  o.delivered_minutes <= o.promised_minutes  AS on_time,
  coalesce(r.refund_gmv, 0)                  AS refund_gmv,
  e.experiment_group
FROM dedup_orders o
LEFT JOIN refunds r    USING (order_id)
LEFT JOIN experiment e USING (customer_id)
WHERE o.status = 'DELIVERED' AND NOT o.is_test;
