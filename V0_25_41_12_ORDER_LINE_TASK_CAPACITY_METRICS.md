# v0.25.41.12 — Order / Pick-Line / Task Metrics + Capacity Check

- Separates Orders Released, Orders Completed, and Order Backlog.
- Separates Pick Lines Released, Pick Lines Completed, and Pick Line Backlog.
- Separates Tasks Created, Tasks Completed, and Tasks Open.
- Orders Completed is now driven by `ORDER_PICK_COMPLETE`, not `TASK_COMPLETE`.
- Capacity Check compares configured/released demand with observed DES completion throughput.
- Shows backlog growth, average completed order cycle, average assigned-to-complete task time,
  average travel per completed task, and a service-time-implied fleet capacity indicator.
- Current `discrete_order` task generation normally creates one multi-stop task per order,
  but the UI no longer assumes tasks and orders are universally identical.
