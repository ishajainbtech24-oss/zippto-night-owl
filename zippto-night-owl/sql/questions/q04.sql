-- Q4. Average order value (GMV), night vs day, since launch
SELECT if(is_night, 'night', 'day') AS period, round(avg(gmv), 2) AS aov
FROM orders WHERE since_launch GROUP BY ALL ORDER BY period DESC;
