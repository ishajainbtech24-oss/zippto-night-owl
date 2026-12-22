-- Q6. Contribution margin per order since launch.
-- Night store cost is summed from the store-night calendar, so empty nights still count.
WITH m AS (
  SELECT is_night, count(*) AS orders, sum(net_revenue) AS net_revenue,
         sum(rider_cost) AS rider, sum(packaging_cost) AS packaging
  FROM order_margin WHERE since_launch GROUP BY is_night
)
SELECT if(is_night, 'night', 'day') AS period, orders,
       round(net_revenue / orders, 2) AS net_revenue, round(rider / orders, 2) AS rider,
       round(packaging / orders, 2) AS packaging,
       round(if(is_night, (SELECT sum(store_cost) FROM store_nights), 0) / orders, 2) AS store,
       round((net_revenue - rider - packaging
              - if(is_night, (SELECT sum(store_cost) FROM store_nights), 0)) / orders, 2) AS margin_per_order
FROM m ORDER BY period DESC;
