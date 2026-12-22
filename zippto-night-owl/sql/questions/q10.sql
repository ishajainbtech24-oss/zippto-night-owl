-- Q10. Duplicate rows removed (extra copies of an order_id, across all statuses)
SELECT count(*) - count(DISTINCT order_id) AS duplicate_rows_removed FROM raw_orders;
