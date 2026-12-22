-- Q5. On-time %, night vs day, since launch (delivered_minutes <= promised_minutes)
SELECT if(is_night, 'night', 'day') AS period, round(100.0 * avg(on_time::INT), 2) AS on_time_pct
FROM orders WHERE since_launch GROUP BY ALL ORDER BY period DESC;
