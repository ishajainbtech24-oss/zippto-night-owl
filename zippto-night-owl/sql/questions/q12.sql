-- Q12. Night orders per ASSIGNED user (everyone assigned, including zero-order users)
WITH g AS (
  SELECT e.experiment_group, count(DISTINCT e.customer_id) AS assigned_users, count(o.order_id) AS night_orders
  FROM experiment e
  LEFT JOIN orders o ON o.customer_id = e.customer_id AND o.since_launch AND o.is_night
  GROUP BY 1
)
SELECT f.assigned_users AS free_users, f.night_orders AS free_orders,
       c.assigned_users AS control_users, c.night_orders AS control_orders,
       round(f.night_orders / f.assigned_users, 4) AS free_per_user,
       round(c.night_orders / c.assigned_users, 4) AS control_per_user,
       round(100 * ((f.night_orders / f.assigned_users) / (c.night_orders / c.assigned_users) - 1), 2) AS lift_pct
FROM g f, g c WHERE f.experiment_group = 'free_delivery' AND c.experiment_group = 'control';
