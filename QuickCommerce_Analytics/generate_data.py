import pandas as pd
import numpy as np

np.random.seed(42)
n_orders = 2500

dates = pd.date_range("2026-06-01", "2026-11-30", freq="h")
order_dates = np.random.choice(dates, n_orders)

channels = np.random.choice(["App", "Web", "Store Pickup"], n_orders, p=[0.55, 0.35, 0.10])
tiers = np.random.choice(["Same-Day", "Express", "Standard"], n_orders, p=[0.25, 0.40, 0.35])
segments = np.random.choice(["Prime/Loyalty", "Regular", "Corporate"], n_orders, p=[0.45, 0.45, 0.10])
categories = np.random.choice(["Electronics", "Apparel", "Home & Kitchen", "Beauty"], n_orders, p=[0.30, 0.30, 0.25, 0.15])

base_val = {
    "Electronics": (1800, 6500),
    "Apparel": (600, 2400),
    "Home & Kitchen": (800, 3500),
    "Beauty": (400, 1600),
}
order_values = np.array([round(np.random.uniform(*base_val[c]), 2) for c in categories])
cogs = np.round(order_values * np.random.uniform(0.52, 0.68, n_orders), 2)

tier_cost = {"Same-Day": 190, "Express": 110, "Standard": 55}
shipping_costs = np.round([tier_cost[t] * np.random.uniform(0.85, 1.35) for t in tiers], 2)

fcs = np.random.choice(["FC-South-01", "FC-West-02", "FC-North-03", "FC-Central-04"], n_orders, p=[0.32, 0.28, 0.25, 0.15])
carriers = np.random.choice(["SwiftXpress", "BlueLine", "MetroCargo", "PrimeFleet"], n_orders)
promised_hrs = np.array([6 if t == "Same-Day" else (24 if t == "Express" else 72) for t in tiers])

delay_multiplier = np.where((fcs == "FC-North-03") & (carriers == "SwiftXpress"), 1.45, 0.92)
actual_hrs = np.round(promised_hrs * delay_multiplier * np.random.uniform(0.65, 1.35, n_orders), 1)

is_delayed = actual_hrs > promised_hrs
return_prob = np.where(is_delayed, 0.24, 0.06)
is_returned = np.random.binomial(1, return_prob)

delay_reasons = np.where(
    ~is_delayed,
    "None",
    np.random.choice(["Hub Congestion", "Linehaul Delay", "Address/Last-Mile", "Weather/Traffic"], n_orders, p=[0.40, 0.30, 0.20, 0.10])
)

orders_df = pd.DataFrame({
    "order_id": [f"ORD-{10000+i}" for i in range(n_orders)],
    "order_date": pd.to_datetime(order_dates).strftime("%Y-%m-%d"),
    "customer_segment": segments,
    "channel": channels,
    "shipping_tier": tiers,
    "category": categories,
    "order_value": order_values,
    "cogs": cogs,
    "shipping_cost": shipping_costs,
    "is_returned": is_returned
})

shipments_df = pd.DataFrame({
    "shipment_id": [f"SHP-{50000+i}" for i in range(n_orders)],
    "order_id": orders_df["order_id"],
    "fulfillment_center": fcs,
    "carrier": carriers,
    "promised_hours": promised_hrs,
    "actual_hours": actual_hrs,
    "delay_reason": delay_reasons
})

orders_df.to_csv("orders.csv", index=False)
shipments_df.to_csv("shipments.csv", index=False)
print("Generated orders.csv and shipments.csv successfully.")