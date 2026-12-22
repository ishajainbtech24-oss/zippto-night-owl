-- Q9. Refunded GMV as % of GMV, by the ORIGINAL order's time band
SELECT if(is_night, 'night', 'day') AS period, round(sum(refund_gmv), 2) AS refunded_gmv,
       round(sum(gmv), 2) AS gmv, round(100.0 * sum(refund_gmv) / sum(gmv), 2) AS refund_rate_pct
FROM orders WHERE since_launch GROUP BY ALL ORDER BY period DESC;
