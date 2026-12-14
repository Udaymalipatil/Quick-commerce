**
📦 Quick-Commerce SLA & Profitability Intelligence Dashboard**

An end-to-end Supply Chain & Operations Analytics platform built with Python, Flask, DuckDB, and Chart.js. This application transforms raw quick-commerce order and shipment logs into real-time executive insights—quantifying how Service-Level Agreement (SLA) breaches impact net profit margins, customer return rates, and regional fulfillment bottlenecks.

🎯 Business Problem & Objectives

High-velocity quick-commerce operations rely on strict delivery windows (Same-Day, Express, Standard). When fulfillment centers or third-party logistics (3PL) carriers miss promised delivery SLAs, businesses suffer compounding losses from elevated return rates and eroded unit economics.

This project addresses four core operational objectives:

Quantify SLA Margin Erosion: Measure the exact profitability gap and return-rate spike between on-time deliveries and SLA-breached shipments.

Pinpoint Hub × Carrier Bottlenecks: Cross-analyze fulfillment centers and logistics carriers to isolate high-risk lanes.

Real-Time Multi-Dimensional Slicing: Enable operations teams to filter KPIs dynamically by Fulfillment Hub, Carrier, Delivery Tier, and Product Category.

Actionable Data Export: Allow instant CSV exports of filtered operational slices for downstream root-cause investigation.

🏗️ System Architecture & Data Pipeline

┌───────────────────────┐     ┌──────────────────────────────┐     ┌─────────────────────────────┐
│   Data Generation &   │     │    Flask + DuckDB Backend    │     │   Interactive BI Frontend   │
│   ETL Pipeline        │────▶│    (In-Memory OLAP Engine)   │────▶│   (HTML5 / CSS3 / Chart.js) │
├───────────────────────┤     ├──────────────────────────────┤     ├─────────────────────────────┤
│ • generate_data.py    │     │ • Dynamic Schema Mapping     │     │ • Executive KPI Cards       │
│ • orders.csv          │     │ • Parameterized SQL Queries  │     │ • Automated Bottleneck Alert│
│ • shipments.csv       │     │ • REST API (/api/data, etc.) │     │ • 4 Interactive Charts      │
│ • quickcommerce_      │     │ • CSV Stream Exporter        │     │ • Hub × Carrier Risk Matrix │
│   master.csv          │     │                              │     │                             │
└───────────────────────┘     └──────────────────────────────┘     └─────────────────────────────┘


🛠️ Tech Stack

Backend & Query Engine: Python 3, Flask, DuckDB (in-memory vectorized SQL analytics)

Data Engineering: NumPy, Pandas, CSV / Relational Star Schema (orders & shipments)

Frontend & Visualization: HTML5, Modern CSS Grid/Flexbox (Dark Executive Theme), Vanilla JavaScript (ES6+), Chart.js

📂 Project Structure

QuickCommerce_Analytics/
├── generate_data.py           # Synthetic quick-commerce order & shipment generator
├── run_sql_analysis.py        # Standalone SQL analytical validation script
├── orders.csv                 # Transactional order records (revenue, COGS, category)
├── shipments.csv              # Logistics records (FC hub, carrier, SLA hours, returns)
├── quickcommerce_master.csv   # Unified analytical dataset
├── dashboard.py               # Self-contained Flask + DuckDB server & UI
└── README.md                  # Project documentation


🚀 Getting Started

1. Prerequisites

Ensure you have Python 3.8+ installed, then install the required dependencies:

pip install flask duckdb numpy pandas


2. Generate the Dataset (Optional if CSVs already exist)

python generate_data.py


3. Launch the Analytics Dashboard

Run the Flask + DuckDB server from the project directory:

python dashboard.py


The application will automatically launch in your default browser at:

http://127.0.0.1:8050


🔌 REST API Endpoints

Method

Endpoint

Description

GET

/

Serves the interactive executive analytics dashboard.

GET

/api/filters

Returns distinct values for Fulfillment Hubs, Carriers, Delivery Tiers, and Categories.

GET

/api/data

Executes parameterized DuckDB aggregations for KPIs, SLA impact, monthly trends, and hub bottlenecks.

GET

/api/export

Streams a filtered CSV report matching the active dashboard slicer selections.

Supported Query Parameters (/api/data & /api/export):
?fc=<HUB>&carrier=<CARRIER>&tier=<TIER>&category=<CATEGORY>

📊 Key Analytical Features & KPIs

Executive KPI Summary: Tracks Total Orders, On-Time vs. Breached Volume, Overall SLA Breach Rate (%), Total Net Profit (₹), Gross Revenue (₹), Average Net Margin (%), and Return Rate (%).

Automated SQL Bottleneck Alert: Dynamically identifies the worst-performing Fulfillment Center × Carrier pair and quantifies the margin drop caused by SLA delays.

SLA Compliance Impact Chart: Side-by-side comparison of Net Margin (%) and Return Rate (%) across On-Time vs. Breached orders.

Hub × Carrier Bottleneck Matrix: Ranked visualization and tabular breakdown highlighting high-risk fulfillment lanes with severity badges.

Time-Series & Category Rollups: Tracks monthly net profit trajectories and category-level profit contributions (Electronics, Apparel, Home & Kitchen, Beauty).

🔮 Future Enhancements

Predictive Delay Risk Scoring: Integrate a Gradient Boosted Decision Tree (XGBoost / LightGBM) classifier to flag high-risk shipments at checkout.

Real-Time Weather & Traffic Enrichment: Factor external transit disruption feeds into carrier SLA predictions.

Database Persistence: Connect DuckDB directly to Parquet data lakes or PostgreSQL for multi-million-row historical querying.

👤 Author

Uday

Registration No.: 2023BCSE07AED475

B.Tech Computer Science & Engineering
