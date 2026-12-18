"""Column and key names shared by source producers and readers."""

USAGE_FIELDS = (
    "usage_event_id", "customer_id", "network_area_id", "event_time",
    "usage_amount", "usage_unit",
)
CUSTOMER_FIELDS = ("customer_id", "plan_id", "signup_date", "status")
PLAN_FIELDS = ("plan_id", "plan_name")
AREA_FIELDS = ("area_id", "area_name", "network_type")
