-- Q7. Contribution margin per night order by city (first row = most negative)
WITH m AS (
  SELECT city, count(*) AS night_orders, sum(variable_margin) AS vm
  FROM order_margin WHERE since_launch AND is_night GROUP BY city
), s AS (SELECT city, sum(store_cost) AS store_cost FROM store_nights GROUP BY city)
SELECT city, night_orders, round(vm / night_orders, 2) AS margin_before_store_cost,
       round(store_cost / night_orders, 2) AS store_cost_per_order,
       round((vm - store_cost) / night_orders, 2) AS margin_per_night_order
FROM m JOIN s USING (city) ORDER BY margin_per_night_order;
