-- Q8. Night repeat rate: customers with 2+ night orders / customers with 1+
WITH n AS (SELECT customer_id, count(*) AS k FROM orders WHERE since_launch AND is_night GROUP BY 1)
SELECT count(*) AS night_customers, count(*) FILTER (k >= 2) AS repeaters,
       round(100.0 * count(*) FILTER (k >= 2) / count(*), 2) AS repeat_rate_pct
FROM n;
