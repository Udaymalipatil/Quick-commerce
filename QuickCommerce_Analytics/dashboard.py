import os, io, csv, webbrowser, threading
import duckdb
from flask import Flask, request, jsonify, Response

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MASTER_CSV = os.path.join(BASE_DIR, "quickcommerce_master.csv")
ORDERS_CSV = os.path.join(BASE_DIR, "orders.csv")
SHIPMENTS_CSV = os.path.join(BASE_DIR, "shipments.csv")

def get_con():
    con = duckdb.connect(":memory:")
    if os.path.exists(MASTER_CSV):
        con.execute(f"CREATE VIEW raw AS SELECT * FROM read_csv_auto('{MASTER_CSV.replace(chr(92), '/')}')")
    else:
        con.execute(f"""
            CREATE VIEW raw AS
            SELECT o.*, s.fc, s.carrier, s.delivery_tier, s.promised_hrs, s.actual_hrs,
                   s.shipping_cost, s.is_delayed, s.is_returned
            FROM read_csv_auto('{ORDERS_CSV.replace(chr(92), '/')}') o
            JOIN read_csv_auto('{SHIPMENTS_CSV.replace(chr(92), '/')}') s USING (order_id)
        """)
    cols = {r[0].lower(): r[0] for r in con.execute("DESCRIBE raw").fetchall()}
    pick = lambda keys, fb: next((f'"{cols[k]}"' for k in keys if k in cols), fb)

    date_c = pick(["order_date", "date"], "CURRENT_DATE")
    cat_c = pick(["category"], "'General'")
    fc_c = pick(["fc", "fulfillment_center"], "'FC-Main'")
    car_c = pick(["carrier"], "'Standard'")
    tier_c = pick(["delivery_tier", "tier"], "'Standard'")
    rev_c = pick(["order_value", "revenue"], "0.0")
    cogs_c = pick(["cogs"], "0.0")
    ship_c = pick(["shipping_cost"], "0.0")
    prom_c = pick(["promised_hrs"], "24.0")
    act_c = pick(["actual_hrs"], "24.0")

    prof_e = f'CAST({cols["net_profit"]} AS DOUBLE)' if "net_profit" in cols else f"(CAST({rev_c} AS DOUBLE)-CAST({cogs_c} AS DOUBLE)-CAST({ship_c} AS DOUBLE))"
    del_e = f"CASE WHEN LOWER(CAST({cols['is_delayed']} AS VARCHAR)) IN ('1','true','t') THEN 1 ELSE 0 END" if "is_delayed" in cols else f"CASE WHEN CAST({act_c} AS DOUBLE)>CAST({prom_c} AS DOUBLE) THEN 1 ELSE 0 END"
    ret_e = f"CASE WHEN LOWER(CAST({cols['is_returned']} AS VARCHAR)) IN ('1','true','t') THEN 1 ELSE 0 END" if "is_returned" in cols else "0"

    con.execute(f"""
        CREATE VIEW analytics AS SELECT
            SUBSTR(CAST({date_c} AS VARCHAR),1,7) AS order_month,
            CAST({cat_c} AS VARCHAR) AS category,
            CAST({fc_c} AS VARCHAR) AS fc,
            CAST({car_c} AS VARCHAR) AS carrier,
            CAST({tier_c} AS VARCHAR) AS delivery_tier,
            CAST({rev_c} AS DOUBLE) AS revenue,
            {prof_e} AS net_profit,
            {del_e} AS is_delayed,
            {ret_e} AS is_returned
        FROM raw
    """)
    return con

def where_sql(args):
    clauses, params = [], []
    for p, c in [("fc","fc"),("carrier","carrier"),("tier","delivery_tier"),("category","category")]:
        v = args.get(p, "ALL")
        if v and v != "ALL":
            clauses.append(f"{c} = ?")
            params.append(v)
    return ("WHERE " + " AND ".join(clauses) if clauses else ""), params

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><title>Quick-Commerce SLA & Profitability Dashboard</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
  :root{--bg:#0b1120;--side:#0f172a;--card:#1e293b;--bdr:#334155;--txt:#f8fafc;--mut:#94a3b8;--acc:#38bdf8;--ok:#10b981;--bad:#ef4444;}
  *{box-sizing:border-box;margin:0;padding:0;font-family:'Segoe UI',system-ui,sans-serif;}
  body{background:var(--bg);color:var(--txt);display:flex;min-height:100vh;}
  .side{width:250px;background:var(--side);border-right:1px solid var(--bdr);padding:22px;display:flex;flex-direction:column;gap:18px;}
  .side h2{font-size:1.1rem;color:var(--acc);}
  label{font-size:.75rem;text-transform:uppercase;color:var(--mut);display:block;margin-bottom:5px;}
  select,button{width:100%;padding:9px 11px;border-radius:8px;border:1px solid var(--bdr);background:var(--card);color:var(--txt);font-size:.88rem;cursor:pointer;}
  button.primary{background:var(--acc);color:#0f172a;font-weight:700;border:none;}
  .main{flex:1;padding:26px 30px;overflow-y:auto;}
  h1{font-size:1.5rem;margin-bottom:4px;} .sub{color:var(--mut);font-size:.9rem;margin-bottom:20px;}
  .alert{background:rgba(239,68,68,.15);border:1px solid rgba(239,68,68,.4);padding:12px 16px;border-radius:10px;margin-bottom:20px;font-size:.9rem;}
  .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px;margin-bottom:22px;}
  .kpi{background:var(--card);border:1px solid var(--bdr);border-radius:12px;padding:18px;}
  .kpi .t{font-size:.75rem;text-transform:uppercase;color:var(--mut);}
  .kpi .v{font-size:1.75rem;font-weight:700;margin:6px 0;}
  .kpi .s{font-size:.8rem;color:var(--mut);}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:18px;margin-bottom:22px;}
  .box{background:var(--card);border:1px solid var(--bdr);border-radius:12px;padding:18px;}
  .box h3{font-size:.98rem;margin-bottom:12px;}
  .cwrap{height:250px;}
  table{width:100%;border-collapse:collapse;font-size:.86rem;}
  th,td{padding:10px 12px;border-bottom:1px solid var(--bdr);text-align:left;}
  th{color:var(--mut);font-size:.75rem;text-transform:uppercase;}
  .pill{padding:3px 8px;border-radius:999px;font-size:.75rem;font-weight:600;}
  .hi{background:rgba(239,68,68,.2);color:#fca5a5;} .lo{background:rgba(16,185,129,.2);color:#6ee7b7;}
</style>
</head>
<body>
<aside class="side">
  <h2>QuickCommerce BI</h2>
  <div><label>Fulfillment Hub</label><select id="fc"><option value="ALL">All Hubs</option></select></div>
  <div><label>Carrier</label><select id="carrier"><option value="ALL">All Carriers</option></select></div>
  <div><label>Delivery Tier</label><select id="tier"><option value="ALL">All Tiers</option></select></div>
  <div><label>Category</label><select id="category"><option value="ALL">All Categories</option></select></div>
  <button onclick="resetF()">Reset Filters</button>
  <button class="primary" onclick="exportCSV()">Export Filtered CSV</button>
</aside>
<main class="main">
  <h1>Quick-Commerce SLA & Profitability Intelligence</h1>
  <p class="sub">Powered by Python Flask + DuckDB Live SQL Engine</p>
  <div class="alert" id="alertBox">Loading live SQL analytics...</div>
  <div class="kpis">
    <div class="kpi"><div class="t">Total Orders</div><div class="v" id="kOrd">—</div><div class="s" id="kOrdS">—</div></div>
    <div class="kpi"><div class="t">SLA Breach Rate</div><div class="v" id="kBr" style="color:var(--bad)">—</div><div class="s" id="kBrS">—</div></div>
    <div class="kpi"><div class="t">Total Net Profit</div><div class="v" id="kPr" style="color:var(--ok)">—</div><div class="s" id="kPrS">—</div></div>
    <div class="kpi"><div class="t">Avg Net Margin</div><div class="v" id="kMg">—</div><div class="s" id="kMgS">—</div></div>
  </div>
  <div class="grid">
    <div class="box"><h3>SLA Impact: Margin (%) vs Return Rate (%)</h3><div class="cwrap"><canvas id="c1"></canvas></div></div>
    <div class="box"><h3>Hub × Carrier Breach Rate (%)</h3><div class="cwrap"><canvas id="c2"></canvas></div></div>
    <div class="box"><h3>Monthly Net Profit Trend</h3><div class="cwrap"><canvas id="c3"></canvas></div></div>
    <div class="box"><h3>Net Profit by Category</h3><div class="cwrap"><canvas id="c4"></canvas></div></div>
  </div>
  <div class="box"><h3>Fulfillment Hub × Carrier Breakdown</h3>
    <table><thead><tr><th>Hub</th><th>Carrier</th><th>Orders</th><th>Breach Rate</th><th>Return Rate</th><th>Avg Margin</th><th>Net Profit</th></tr></thead>
    <tbody id="tbl"></tbody></table>
  </div>
</main>
<script>
const ch={};
const qs=()=>new URLSearchParams({fc:fc.value,carrier:carrier.value,tier:tier.value,category:category.value}).toString();
async function init(){
  const f=await (await fetch('/api/filters')).json();
  [['fc',f.fcs,'All Hubs'],['carrier',f.carriers,'All Carriers'],['tier',f.tiers,'All Tiers'],['category',f.categories,'All Categories']].forEach(([id,arr,lbl])=>{
    document.getElementById(id).innerHTML=`<option value="ALL">${lbl}</option>`+arr.map(x=>`<option value="${x}">${x}</option>`).join('');
    document.getElementById(id).onchange=load;
  });
  load();
}
async function load(){
  const d=await (await fetch('/api/data?'+qs())).json();
  kOrd.textContent=d.k.orders.toLocaleString();
  kOrdS.textContent=`${d.k.ontime.toLocaleString()} On-Time • ${d.k.breached.toLocaleString()} Breached`;
  kBr.textContent=d.k.breach_rate+'%';
  kBrS.textContent=`${d.k.breached.toLocaleString()} delayed shipments`;
  kPr.textContent='₹'+d.k.profit.toLocaleString();
  kPrS.textContent='Revenue: ₹'+d.k.revenue.toLocaleString();
  kMg.textContent=d.k.margin+'%';
  kMgS.textContent=`Return Rate: ${d.k.return_rate}%`;
  if(d.hubs.length && d.sla.length>=2){
    const w=d.hubs[0], ot=d.sla[0], br=d.sla[1];
    alertBox.innerHTML=`<strong>Bottleneck Alert:</strong> <b>${w.fc} × ${w.carrier}</b> shows a <b>${w.breach_rate}%</b> SLA breach rate. Breached orders cut margin from <b>${ot.margin}%</b> to <b>${br.margin}%</b> and raise returns to <b>${br.ret}%</b>.`;
  }
  draw('c1','bar',{labels:d.sla.map(x=>x.st),datasets:[{label:'Avg Margin (%)',data:d.sla.map(x=>x.margin),backgroundColor:'#10b981'},{label:'Return Rate (%)',data:d.sla.map(x=>x.ret),backgroundColor:'#ef4444'}]});
  draw('c2','bar',{labels:d.hubs.slice(0,6).map(x=>`${x.fc} (${x.carrier})`),datasets:[{label:'Breach Rate (%)',data:d.hubs.slice(0,6).map(x=>x.breach_rate),backgroundColor:'#38bdf8'}]},{indexAxis:'y'});
  draw('c3','line',{labels:d.mon.map(x=>x.m),datasets:[{label:'Net Profit (₹)',data:d.mon.map(x=>x.p),borderColor:'#38bdf8',fill:true,backgroundColor:'rgba(56,189,248,.15)',tension:.3}]});
  draw('c4','doughnut',{labels:d.cat.map(x=>x.c),datasets:[{data:d.cat.map(x=>x.p),backgroundColor:['#38bdf8','#10b981','#f59e0b','#a855f7']}]});
  tbl.innerHTML=d.hubs.map(r=>`<tr><td><b>${r.fc}</b></td><td>${r.carrier}</td><td>${r.n}</td><td><span class="pill ${r.breach_rate>50?'hi':'lo'}">${r.breach_rate}%</span></td><td>${r.ret}%</td><td>${r.margin}%</td><td>₹${r.p.toLocaleString()}</td></tr>`).join('');
}
function draw(id,type,data,extra={}){if(ch[id])ch[id].destroy();ch[id]=new Chart(document.getElementById(id),{type,data,options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{color:'#cbd5e1'}}},scales:type==='doughnut'?{}:{x:{ticks:{color:'#94a3b8'}},y:{ticks:{color:'#94a3b8'}}},...extra}});}
function resetF(){['fc','carrier','tier','category'].forEach(i=>document.getElementById(i).value='ALL');load();}
function exportCSV(){window.location='/api/export?'+qs();}
init();
</script>
</body>
</html>"""

@app.route("/")
def home(): return HTML_PAGE

@app.route("/api/filters")
def filters():
    con = get_con()
    res = {k: [r[0] for r in con.execute(f"SELECT DISTINCT {c} FROM analytics ORDER BY 1").fetchall()]
           for k, c in [("fcs","fc"),("carriers","carrier"),("tiers","delivery_tier"),("categories","category")]}
    con.close()
    return jsonify(res)

@app.route("/api/data")
def data():
    con = get_con()
    w, p = where_sql(request.args)
    k = con.execute(f"SELECT COUNT(*), SUM(CASE WHEN is_delayed=0 THEN 1 ELSE 0 END), SUM(is_delayed), ROUND(AVG(is_delayed)*100,2), ROUND(AVG(is_returned)*100,2), ROUND(SUM(revenue),2), ROUND(SUM(net_profit),2), ROUND(SUM(net_profit)/NULLIF(SUM(revenue),0)*100,2) FROM analytics {w}", p).fetchone()
    sla = con.execute(f"SELECT CASE WHEN is_delayed=0 THEN 'On-Time' ELSE 'SLA Breached' END, ROUND(AVG(is_returned)*100,2), ROUND(SUM(net_profit)/NULLIF(SUM(revenue),0)*100,2) FROM analytics {w} GROUP BY 1 ORDER BY 1 DESC", p).fetchall()
    hubs = con.execute(f"SELECT fc, carrier, COUNT(*), ROUND(AVG(is_delayed)*100,2) br, ROUND(AVG(is_returned)*100,2), ROUND(SUM(net_profit)/NULLIF(SUM(revenue),0)*100,2), ROUND(SUM(net_profit),2) FROM analytics {w} GROUP BY 1,2 ORDER BY br DESC", p).fetchall()
    mon = con.execute(f"SELECT order_month, ROUND(SUM(net_profit),2) FROM analytics {w} GROUP BY 1 ORDER BY 1", p).fetchall()
    cat = con.execute(f"SELECT category, ROUND(SUM(net_profit),2) FROM analytics {w} GROUP BY 1 ORDER BY 2 DESC", p).fetchall()
    con.close()
    return jsonify({
        "k": {"orders":k[0],"ontime":k[1] or 0,"breached":k[2] or 0,"breach_rate":k[3] or 0,"return_rate":k[4] or 0,"revenue":k[5] or 0,"profit":k[6] or 0,"margin":k[7] or 0},
        "sla": [{"st":r[0],"ret":r[1],"margin":r[2]} for r in sla],
        "hubs": [{"fc":r[0],"carrier":r[1],"n":r[2],"breach_rate":r[3],"ret":r[4],"margin":r[5],"p":r[6]} for r in hubs],
        "mon": [{"m":r[0],"p":r[1]} for r in mon],
        "cat": [{"c":r[0],"p":r[1]} for r in cat],
    })

@app.route("/api/export")
def export():
    con = get_con()
    w, p = where_sql(request.args)
    rows = con.execute(f"SELECT * FROM analytics {w}", p).fetchall()
    hdrs = [d[0] for d in con.description]
    con.close()
    out = io.StringIO()
    cw = csv.writer(out)
    cw.writerow(hdrs)
    cw.writerows(rows)
    return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition":"attachment; filename=quickcommerce_filtered.csv"})

if __name__ == "__main__":
    threading.Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:8050")).start()
    app.run(host="127.0.0.1", port=8050, debug=False)