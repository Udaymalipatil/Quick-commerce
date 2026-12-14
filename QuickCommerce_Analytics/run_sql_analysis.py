import duckdb

con = duckdb.connect()

# 1. Join orders + shipments, compute SLA status, net profit, margin %, and hub delay rank
con.execute("""
CREATE OR REPLACE TABLE quickcommerce_enriched AS
WITH base_joined AS (
    SELECT
        o.order_id,
        CAST(o.order_date AS DATE) AS order_date,
        DATE_TRUNC('month', CAST(o.order_date AS DATE)) AS order_month,
        o.customer_segment,
        o.channel,
        o.shipping_tier,
        o.category,
        o.order_value,
        o.cogs,
        o.shipping_cost,
        o.is_returned,
        s.shipment_id,
        s.fulfillment_center,
        s.carrier,
        s.promised_hours,
        s.actual_hours,
        ROUND(s.actual_hours - s.promised_hours, 1) AS delay_hours,
        CASE
            WHEN s.actual_hours > s.promised_hours THEN 'Breached'
            ELSE 'On-Time'
        END AS sla_status,
        s.delay_reason,
        ROUND(
            CASE
                WHEN o.is_returned = 1 THEN -(o.shipping_cost + (o.order_value * 0.12))
                ELSE (o.order_value - o.cogs - o.shipping_cost)
            END, 2
        ) AS net_profit
    FROM read_csv_auto('orders.csv') o
    INNER JOIN read_csv_auto('shipments.csv') s
        ON o.order_id = s.order_id
)
SELECT
    *,
    ROUND((net_profit / NULLIF(order_value, 0)) * 100, 2) AS net_margin_pct,
    RANK() OVER (
        PARTITION BY fulfillment_center
        ORDER BY delay_hours DESC
    ) AS hub_delay_rank
FROM base_joined;
""")

# Export SQL-enriched table for Tableau & BI analysis
con.execute("COPY quickcommerce_enriched TO 'quickcommerce_master.csv' (HEADER, DELIMITER ',');")

print("--- QUERY A: SLA STATUS VS RETURN RATE & PROFITABILITY ---")
print(con.execute("""
SELECT
    sla_status,
    COUNT(*) AS total_orders,
    ROUND(AVG(is_returned) * 100, 2) AS return_rate_pct,
    ROUND(SUM(order_value), 2) AS gross_revenue,
    ROUND(SUM(net_profit), 2) AS total_net_profit,
    ROUND(AVG(net_margin_pct), 2) AS avg_margin_pct
FROM quickcommerce_enriched
GROUP BY sla_status;
""").df().to_string(index=False))

print("\n--- QUERY B: TOP SLA BOTTLENECK PAIRS (HUB x CARRIER) ---")
print(con.execute("""
SELECT
    fulfillment_center,
    carrier,
    COUNT(*) AS shipments,
    ROUND(AVG(CASE WHEN sla_status = 'Breached' THEN 1.0 ELSE 0.0 END) * 100, 2) AS breach_rate_pct,
    ROUND(AVG(delay_hours), 2) AS avg_variance_hrs,
    ROUND(SUM(net_profit), 2) AS net_profit
FROM quickcommerce_enriched
GROUP BY 1, 2
ORDER BY breach_rate_pct DESC
LIMIT 6;
""").df().to_string(index=False))

print("\n--- QUERY C: MONTHLY TREND WITH MOM PROFIT DELTA ---")
print(con.execute("""
WITH monthly AS (
    SELECT
        order_month,
        COUNT(*) AS orders,
        ROUND(AVG(CASE WHEN sla_status = 'Breached' THEN 1.0 ELSE 0.0 END) * 100, 2) AS breach_rate_pct,
        ROUND(SUM(net_profit), 2) AS monthly_profit
    FROM quickcommerce_enriched
    GROUP BY 1
)
SELECT
    order_month,
    orders,
    breach_rate_pct,
    monthly_profit,
    ROUND(monthly_profit - LAG(monthly_profit) OVER (ORDER BY order_month), 2) AS mom_profit_change
FROM monthly
ORDER BY order_month;
""").df().to_string(index=False))