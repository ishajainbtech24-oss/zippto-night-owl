-- Q3. Night share of orders since launch
SELECT count(*) FILTER (is_night) AS night_orders, count(*) AS all_orders,
       round(100.0 * count(*) FILTER (is_night) / count(*), 2) AS night_share_pct
FROM orders WHERE since_launch;
