-- M2. Contribution margin per order, using the cost sheet's own definition:
--   net revenue  = 22% x (GMV - discount) + delivery fee
--   contribution = net revenue - rider cost (by hour) - packaging - night store cost
-- Night store cost: Rs 2,300 per night-enabled store per night since launch, charged for
-- EVERY store-night (a full calendar) and spread over that store-night's orders.
CREATE OR REPLACE TABLE store_nights AS
WITH nights AS (
  SELECT unnest(generate_series(DATE '2026-09-28', (SELECT max(order_date) FROM orders), INTERVAL 1 DAY))::DATE AS night
)
SELECT s.store_id, s.city, n.night,
       (SELECT night_store_cost_per_store_per_night_inr FROM cost_sheet) AS store_cost,
       count(o.order_id) AS night_orders
FROM stores s CROSS JOIN nights n
LEFT JOIN orders o ON o.store_id = s.store_id AND o.order_date = n.night AND o.is_night
WHERE s.night_enabled
GROUP BY ALL;

CREATE OR REPLACE TABLE order_margin AS
SELECT *, variable_margin - store_cost AS contribution_margin
FROM (
  SELECT o.*,
    c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    rc.rider_cost_per_order                                         AS rider_cost,
    c.packaging_cost_per_order                                      AS packaging_cost,
    c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee
      - rc.rider_cost_per_order - c.packaging_cost_per_order        AS variable_margin,
    CASE WHEN o.is_night THEN sn.store_cost / sn.night_orders ELSE 0 END AS store_cost
  FROM orders o
  CROSS JOIN cost_sheet c
  JOIN rider_cost rc ON rc.hour = o.order_hour
  LEFT JOIN store_nights sn ON sn.store_id = o.store_id AND sn.night = o.order_date AND o.is_night
);
