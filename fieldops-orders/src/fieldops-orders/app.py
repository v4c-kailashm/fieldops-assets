import os
import html
import psycopg
from flask import Flask, jsonify, redirect, request
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config

app = Flask(__name__)
TABLE = os.environ["ORDERS_TABLE"]
SCHEMA = "fieldops_orders"
_w = None


def w():
    global _w
    if _w is None:
        _w = WorkspaceClient()
    return _w


def viewer():
    """Warehouse queries run as the person looking at the app (user authorization, scope sql), so they only see data
    that person may read. Lakebase always uses the app's own service principal."""
    tok = request.headers.get("X-Forwarded-Access-Token")
    if not tok:
        return w()
    return WorkspaceClient(config=Config(host=os.environ["DATABRICKS_HOST"] if os.environ["DATABRICKS_HOST"].startswith("http")
                                         else "https://" + os.environ["DATABRICKS_HOST"], token=tok, auth_type="pat"))


def pg():
    # Short-lived OAuth token for the app's own service principal; PG* variables are injected by the platform.
    token = w().postgres.generate_database_credential(endpoint=os.environ["LAKEBASE_ENDPOINT"]).token
    return psycopg.connect(host=os.environ["PGHOST"], port=int(os.environ.get("PGPORT", "5432")),
                           dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"], password=token,
                           sslmode="require", autocommit=True)


def init_schema():
    with pg() as c:
        c.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
        c.execute(f"CREATE TABLE IF NOT EXISTS {SCHEMA}.notes (id serial PRIMARY KEY, order_id int, note text, created_at timestamptz DEFAULT now())")


@app.route("/health")
def health():
    return jsonify(status="ok")


@app.route("/")
def index():
    res = viewer().statement_execution.execute_statement(
        warehouse_id=os.environ["DATABRICKS_WAREHOUSE_ID"],
        statement=f"SELECT order_id, site, item, qty, status FROM {TABLE} ORDER BY order_id", wait_timeout="30s")
    rows = res.result.data_array if res.result else []
    orders = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % html.escape(str(c)) for c in r) for r in rows)
    with pg() as c:
        notes = c.execute(f"SELECT order_id, note, created_at FROM {SCHEMA}.notes ORDER BY id DESC LIMIT 20").fetchall()
    nrows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (n[0], html.escape(n[1]), n[2].strftime("%Y-%m-%d %H:%M")) for n in notes)
    return ("<h2>Field orders</h2><table border=1 cellpadding=6><tr><th>Order</th><th>Site</th><th>Item</th><th>Qty</th><th>Status</th></tr>"
            + orders + "</table><h2>Delivery notes</h2><form method=post action=/notes>Order <input name=order_id size=4> "
            "Note <input name=note size=40> <button>Add</button></form><table border=1 cellpadding=6><tr><th>Order</th><th>Note</th><th>When</th></tr>"
            + nrows + "</table>")


@app.route("/notes", methods=["POST"])
def add_note():
    with pg() as c:
        c.execute(f"INSERT INTO {SCHEMA}.notes (order_id, note) VALUES (%s, %s)", (int(request.form["order_id"]), request.form["note"][:500]))
    return redirect("/")


init_schema()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("DATABRICKS_APP_PORT", "8000")))
