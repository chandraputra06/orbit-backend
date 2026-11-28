from pydantic import BaseModel

class MonthlySales(BaseModel):
    month: str
    sales: float

class DashboardSummary(BaseModel):
    total_customers: int
    total_orders: int
    total_sales: float
    average_order_value: float
    repeat_purchase_rate: float
    average_recency: float
    date_start: str | None = None      # None untuk data RFM hasil impor
    date_end: str | None = None
    monthly_sales: list[MonthlySales]