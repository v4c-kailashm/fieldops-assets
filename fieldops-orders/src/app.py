import os
from flask import Flask, jsonify
from databricks.sdk import WorkspaceClient

app = Flask(__name__)
TABLE = os.environ["ORDERS_TABLE"]


@app.route("/health")
def health():
    return jsonify(status="ok")


@app.route("/")
def index():
    w = WorkspaceClient()
    res = w.statement_execution.execute_statement(
        warehouse_id=os.environ["DATABRICKS_WAREHOUSE_ID"],
        statement=f"SELECT order_id, site, item, qty, status FROM {TABLE} ORDER BY order_id",
        wait_timeout="30s",
    )
    rows = res.result.data_array if res.result else []
    body = "".join(f"<tr>{''.join(f'<td>{c}</td>' for c in r)}</tr>" for r in rows)
    return ("<h2>Field orders</h2><table border=1 cellpadding=6>"
            "<tr><th>Order</th><th>Site</th><th>Item</th><th>Qty</th><th>Status</th></tr>" + body + "</table>")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("DATABRICKS_APP_PORT", "8000")))
