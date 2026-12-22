-- Q11. Raw rows stamped in UTC (legacy_pos rows; all and only these end in 'Z')
SELECT count(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';
