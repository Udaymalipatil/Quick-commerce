import os
import io
import csv
import duckdb
from flask import Flask, render_template, request, jsonify, Response

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MASTER_CSV = os.path.join(BASE_DIR, "quickcommerce_master.csv")
ORDERS_CSV = os.path.join(BASE_DIR, "orders.csv")
SHIPMENTS_CSV = os.path.join(BASE_DIR, "shipments.csv")


def get_connection():
    """Creates an in-memory DuckDB connection and registers a unified 'analytics' view."""
    con = duckdb.connect(":memory:")

    if os.path.exists(MASTER_CSV):
        con.execute(f"CREATE VIEW raw_data AS SELECT * FROM read_csv_auto('{MASTER_CSV.replace(chr(92), '/')}')")
    elif os.path.exists(ORDERS_CSV) and os.path.exists(SHIPMENTS_CSV):
        con.execute(f"""
            CREATE VIEW raw_data AS
            SELECT o.*, s.fc, s.carrier, s.delivery_tier, s.promised_hrs, s.actual_hrs,
                   s.shipping_cost, s.is_delayed, s.is_returned
            FROM read_csv_auto('{ORDERS_CSV.replace(chr(92), '/')}') o
            JOIN read_csv_auto('{SHIPMENTS_CSV.replace(chr(92), '/')}') s USING (order_id)
        """)
    else:
        raise FileNotFoundError("Could not find quickcommerce_master.csv or orders.csv/shipments.csv")

    cols = {row[0].lower(): row[0] for row in con.execute("DESCRIBE raw_data").fetchall()}

    def pick(candidates, fallback):
        for c in candidates:
            if c.lower() in cols:
                return f'"{cols[c.lower()]}"'
        return fallback

    order_id_col = pick(["order_id", "id"], "ROW_NUMBER() OVER ()")
    date_col = pick(["order_date", "date", "created_at"], "CURRENT_DATE")
    cat_col = pick(["category", "product_category"], "'General'")
    fc_col = pick(["fc", "fulfillment_center", "hub"], "'FC-Main'")
    carrier_col = pick(["carrier", "courier", "logistics_partner"], "'StandardCarrier'")
    tier_col = pick(["delivery_tier", "tier", "shipping_tier"], "'Standard'")
    rev_col = pick(["order_value", "revenue", "sales", "amount"], "0.0")
    cogs_col = pick(["cogs", "cost"], "0.0")
    ship_col = pick(["shipping_cost", "delivery_cost"], "0.0")
    prom_col = pick(["promised_hrs", "sla_hrs"], "24.0")
    act_col = pick(["actual_hrs", "delivery_hrs"], "24.0")

    profit_expr = (
        f'CAST({cols["net_profit"]} AS DOUBLE)'
        if "net_profit" in cols
        else f"(CAST({rev_col} AS DOUBLE) - CAST({cogs_col} AS DOUBLE) - CAST({ship_col} AS DOUBLE))"
    )

    delayed_expr = (
        f"CASE WHEN LOWER(CAST({cols['is_delayed']} AS VARCHAR)) IN ('1', 'true', 't', 'yes') THEN 1 ELSE 0 END"
        if "is_delayed" in cols
        else f"CASE WHEN CAST({act_col} AS DOUBLE) > CAST({prom_col} AS DOUBLE) THEN 1 ELSE 0 END"
    )

    returned_expr = (
        f"CASE WHEN LOWER(CAST({cols['is_returned']} AS VARCHAR)) IN ('1', 'true', 't', 'yes') THEN 1 ELSE 0 END"
        if "is_returned" in cols
        else "0"
    )

    con.execute(f"""
        CREATE VIEW analytics AS
        SELECT
            CAST({order_id_col} AS VARCHAR) AS order_id,
            SUBSTR(CAST({date_col} AS VARCHAR), 1, 7) AS order_month,
            CAST({cat_col} AS VARCHAR) AS category,
            CAST({fc_col} AS VARCHAR) AS fc,
            CAST({carrier_col} AS VARCHAR) AS carrier,
            CAST({tier_col} AS VARCHAR) AS delivery_tier,
            CAST({rev_col} AS DOUBLE) AS revenue,
            CAST({cogs_col} AS DOUBLE) AS cogs,
            CAST({ship_col} AS DOUBLE) AS shipping_cost,
            {profit_expr} AS net_profit,
            CAST({prom_col} AS DOUBLE) AS promised_hrs,
            CAST({act_col} AS DOUBLE) AS actual_hrs,
            {delayed_expr} AS is_delayed,
            {returned_expr} AS is_returned
        FROM raw_data
    """)
    return con


def build_where_clause(args):
    clauses = []
    params = []
    for param_name, col_name in [("carrier", "carrier"), ("fc", "fc"), ("tier", "delivery_tier"), ("category", "category")]:
        val = args.get(param_name, "ALL")
        if val and val != "ALL":
            clauses.append(f"{col_name} = ?")
            params.append(val)
    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where_sql, params


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/filters")
def get_filters():
    con = get_connection()
    filters = {}
    for key, col in [("carriers", "carrier"), ("fcs", "fc"), ("tiers", "delivery_tier"), ("categories", "category")]:
        rows = con.execute(f"SELECT DISTINCT {col} FROM analytics WHERE {col} IS NOT NULL ORDER BY 1").fetchall()
        filters[key] = [r[0] for r in rows]
    con.close()
    return jsonify(filters)


@app.route("/api/dashboard")
def get_dashboard():
    con = get_connection()
    where_sql, params = build_where_clause(request.args)

    # 1. Executive KPIs
    kpi_row = con.execute(f"""
        SELECT
            COUNT(*) AS total_orders,
            SUM(CASE WHEN is_delayed = 0 THEN 1 ELSE 0 END) AS on_time_orders,
            SUM(is_delayed) AS breached_orders,
            ROUND(COALESCE(AVG(is_delayed) * 100, 0), 2) AS breach_rate,
            ROUND(COALESCE(AVG(is_returned) * 100, 0), 2) AS return_rate,
            ROUND(COALESCE(SUM(revenue), 0), 2) AS total_revenue,
            ROUND(COALESCE(SUM(net_profit), 0), 2) AS total_profit,
            ROUND(COALESCE(SUM(net_profit) / NULLIF(SUM(revenue), 0) * 100, 0), 2) AS avg_margin,
            ROUND(COALESCE(AVG(actual_hrs - promised_hrs), 0), 2) AS avg_variance_hrs
        FROM analytics
        {where_sql}
    """, params).fetchone()

    kpis = {
        "total_orders": kpi_row[0],
        "on_time_orders": kpi_row[1] or 0,
        "breached_orders": kpi_row[2] or 0,
        "breach_rate": kpi_row[3],
        "return_rate": kpi_row[4],
        "total_revenue": kpi_row[5],
        "total_profit": kpi_row[6],
        "avg_margin": kpi_row[7],
        "avg_variance_hrs": kpi_row[8],
    }

    # 2. On-Time vs Breached SLA Impact
    sla_rows = con.execute(f"""
        SELECT
            CASE WHEN is_delayed = 0 THEN 'On-Time' ELSE 'SLA Breached' END AS status,
            COUNT(*) AS orders,
            ROUND(COALESCE(AVG(is_returned) * 100, 0), 2) AS return_rate,
            ROUND(COALESCE(SUM(net_profit) / NULLIF(SUM(revenue), 0) * 100, 0), 2) AS avg_margin,
            ROUND(COALESCE(AVG(net_profit), 0), 2) AS profit_per_order
        FROM analytics
        {where_sql}
        GROUP BY 1
        ORDER BY 1 DESC
    """, params).fetchall()

    sla_impact = [
        {"status": r[0], "orders": r[1], "return_rate": r[2], "avg_margin": r[3], "profit_per_order": r[4]}
        for r in sla_rows
    ]

    # 3. Hub x Carrier Bottleneck Matrix
    hub_rows = con.execute(f"""
        SELECT
            fc,
            carrier,
            COUNT(*) AS shipments,
            SUM(is_delayed) AS breached,
            ROUND(AVG(is_delayed) * 100, 2) AS breach_rate,
            ROUND(AVG(is_returned) * 100, 2) AS return_rate,
            ROUND(SUM(net_profit) / NULLIF(SUM(revenue), 0) * 100, 2) AS avg_margin,
            ROUND(SUM(net_profit), 2) AS net_profit
        FROM analytics
        {where_sql}
        GROUP BY fc, carrier
        ORDER BY breach_rate DESC, shipments DESC
    """, params).fetchall()

    bottlenecks = [
        {
            "fc": r[0], "carrier": r[1], "shipments": r[2], "breached": r[3],
            "breach_rate": r[4], "return_rate": r[5], "avg_margin": r[6], "net_profit": r[7]
        }
        for r in hub_rows
    ]

    # 4. Monthly Profit & Breach Trend
    month_rows = con.execute(f"""
        SELECT
            order_month,
            ROUND(SUM(net_profit), 2) AS net_profit,
            ROUND(SUM(revenue), 2) AS revenue,
            ROUND(AVG(is_delayed) * 100, 2) AS breach_rate
        FROM analytics
        {where_sql}
        GROUP BY order_month
        ORDER BY order_month ASC
    """, params).fetchall()

    monthly = [
        {"month": r[0], "net_profit": r[1], "revenue": r[2], "breach_rate": r[3]}
        for r in month_rows
    ]

    # 5. Category Profitability
    cat_rows = con.execute(f"""
        SELECT
            category,
            COUNT(*) AS orders,
            ROUND(SUM(net_profit), 2) AS net_profit,
            ROUND(SUM(net_profit) / NULLIF(SUM(revenue), 0) * 100, 2) AS avg_margin
        FROM analytics
        {where_sql}
        GROUP BY category
        ORDER BY net_profit DESC
    """, params).fetchall()

    categories = [
        {"category": r[0], "orders": r[1], "net_profit": r[2], "avg_margin": r[3]}
        for r in cat_rows
    ]

    con.close()
    return jsonify({
        "kpis": kpis,
        "sla_impact": sla_impact,
        "bottlenecks": bottlenecks,
        "monthly": monthly,
        "categories": categories,
    })


@app.route("/api/export-csv")
def export_csv():
    con = get_connection()
    where_sql, params = build_where_clause(request.args)
    rows = con.execute(f"SELECT * FROM analytics {where_sql} LIMIT 5000", params).fetchall()
    headers = [desc[0] for desc in con.description]
    con.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    writer.writerows(rows)

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=filtered_quickcommerce_report.csv"}
    )

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=True)