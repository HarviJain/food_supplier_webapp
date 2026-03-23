"""
Food Supplier Database - Flask Backend
Run: python app.py
Then open: http://localhost:5000
"""

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import psycopg2
import psycopg2.extras
import os

app = Flask(__name__, static_folder=".")
CORS(app)

# ─── DATABASE CONFIG ────────────────────────────────────────
# Edit your password below before running
DB_CONFIG = {
    "host":     "localhost",
    "port":     5432,
    "dbname":   "food_supplier_db",
    "user":     "postgres",
    "password": "Harvi@57",   # <-- CHANGE THIS
}

def get_conn():
    return psycopg2.connect(**DB_CONFIG)

def db(query, params=None, fetch="all"):
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(query, params or [])
        if fetch == "all":
            result = cur.fetchall()
        elif fetch == "one":
            result = cur.fetchone()
        else:
            result = None
        conn.commit()
        return result
    finally:
        conn.close()

# ─── SERVE FRONTEND ─────────────────────────────────────────
@app.route("/")
def index():
    return send_from_directory(".", "food_supplier_webapp.html")

# ─── STATS ──────────────────────────────────────────────────
@app.route("/api/stats")
def stats():
    buyers     = db("SELECT COUNT(*) AS n FROM buyers", fetch="one")["n"]
    countries  = db("SELECT COUNT(DISTINCT country) AS n FROM buyers WHERE country IS NOT NULL", fetch="one")["n"]
    products   = db("SELECT COUNT(*) AS n FROM products", fetch="one")["n"]
    shipments  = db("SELECT COUNT(*) AS n FROM buyer_products", fetch="one")["n"]
    return jsonify({"buyers": buyers, "countries": countries, "products": products, "shipments": shipments})

# ─── CATEGORIES & PRODUCTS ──────────────────────────────────
@app.route("/api/categories")
def categories():
    rows = db("""
        SELECT c.id, c.name AS category,
               json_agg(json_build_object('id', p.id, 'name', p.name) ORDER BY p.name) AS products
        FROM categories c
        JOIN products p ON p.category_id = c.id
        GROUP BY c.id, c.name
        ORDER BY c.name
    """)
    return jsonify([dict(r) for r in rows])

@app.route("/api/product-counts")
def product_counts():
    rows = db("""
        SELECT p.name AS product, c.name AS category, COUNT(DISTINCT bp.buyer_id) AS buyer_count
        FROM products p
        JOIN categories c ON c.id = p.category_id
        LEFT JOIN buyer_products bp ON bp.product_id = p.id
        GROUP BY p.name, c.name
        ORDER BY c.name, p.name
    """)
    return jsonify([dict(r) for r in rows])

# ─── COUNTRIES LIST ─────────────────────────────────────────
@app.route("/api/countries")
def countries():
    rows = db("SELECT DISTINCT country FROM buyers WHERE country IS NOT NULL ORDER BY country")
    return jsonify([r["country"] for r in rows])

# ─── SEARCH BUYERS ──────────────────────────────────────────
@app.route("/api/buyers")
def buyers():
    q        = request.args.get("q", "").strip()
    country  = request.args.get("country", "").strip()
    category = request.args.get("category", "").strip()
    product  = request.args.get("product", "").strip()

    where = ["1=1"]
    params = []

    if q:
        where.append("""(
            b.name ILIKE %s
            OR EXISTS (
                SELECT 1 FROM buyer_products bp2
                WHERE bp2.buyer_id = b.id AND bp2.seller ILIKE %s
            )
        )""")
        params += [f"%{q}%", f"%{q}%"]

    if country:
        where.append("b.country = %s")
        params.append(country)

    if product:
        where.append("""EXISTS (
            SELECT 1 FROM buyer_products bp3
            JOIN products p3 ON p3.id = bp3.product_id
            WHERE bp3.buyer_id = b.id AND p3.name = %s
        )""")
        params.append(product)
    elif category:
        where.append("""EXISTS (
            SELECT 1 FROM buyer_products bp4
            JOIN products p4 ON p4.id = bp4.product_id
            JOIN categories c4 ON c4.id = p4.category_id
            WHERE bp4.buyer_id = b.id AND c4.name = %s
        )""")
        params.append(category)

    sql = f"""
        SELECT
            b.id, b.name, b.country, b.state, b.city,
            b.address, b.contact, b.email, b.email2, b.destination_port,
            COUNT(DISTINCT bp.id)      AS shipment_count,
            COUNT(DISTINCT bp.product_id) AS product_count,
            json_agg(DISTINCT p.name) FILTER (WHERE p.name IS NOT NULL) AS products
        FROM buyers b
        LEFT JOIN buyer_products bp ON bp.buyer_id = b.id
        LEFT JOIN products p ON p.id = bp.product_id
        WHERE {' AND '.join(where)}
        GROUP BY b.id, b.name, b.country, b.state, b.city,
                 b.address, b.contact, b.email, b.email2, b.destination_port
        ORDER BY b.name
        LIMIT 500
    """
    rows = db(sql, params)
    return jsonify([dict(r) for r in rows])

# ─── BUYER DETAIL ───────────────────────────────────────────
@app.route("/api/buyers/<int:buyer_id>")
def buyer_detail(buyer_id):
    buyer = db("SELECT * FROM buyers WHERE id = %s", [buyer_id], fetch="one")
    if not buyer:
        return jsonify({"error": "Not found"}), 404

    shipments = db("""
        SELECT bp.*, p.name AS product_name, c.name AS category_name
        FROM buyer_products bp
        JOIN products p ON p.id = bp.product_id
        JOIN categories c ON c.id = p.category_id
        WHERE bp.buyer_id = %s
        ORDER BY bp.ship_date DESC NULLS LAST
    """, [buyer_id])

    contacts = db("""
        SELECT bc.*, p.name AS product_name
        FROM buyer_contacts bc
        LEFT JOIN products p ON p.id = bc.product_id
        WHERE bc.buyer_id = %s
    """, [buyer_id])

    return jsonify({
        "buyer":     dict(buyer),
        "shipments": [dict(s) for s in shipments],
        "contacts":  [dict(c) for c in contacts],
    })

# ─── ADD BUYER ──────────────────────────────────────────────
@app.route("/api/buyers", methods=["POST"])
def add_buyer():
    d = request.json
    name = (d.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Name is required"}), 400

    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        # Check duplicate
        cur.execute("SELECT id FROM buyers WHERE LOWER(name) = LOWER(%s)", [name])
        existing = cur.fetchone()
        if existing:
            buyer_id = existing["id"]
        else:
            cur.execute("""
                INSERT INTO buyers (name, country, state, city, address, contact, email, email2, destination_port)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
            """, (name, d.get("country"), d.get("state"), d.get("city"),
                  d.get("address"), d.get("contact"), d.get("email"),
                  d.get("email2"), d.get("destination_port")))
            buyer_id = cur.fetchone()["id"]

        # Link products
        products_linked = 0
        for prod_name in (d.get("products") or []):
            cur.execute("SELECT id FROM products WHERE name = %s", [prod_name])
            prod = cur.fetchone()
            if prod:
                cur.execute("""
                    INSERT INTO buyer_products (buyer_id, product_id, unit, value_inr)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                """, (buyer_id, prod["id"], d.get("unit"), d.get("value_inr")))
                products_linked += 1

        # Add contact person
        if d.get("person_name"):
            cur.execute("""
                INSERT INTO buyer_contacts (buyer_id, person_name, email, contact)
                VALUES (%s, %s, %s, %s)
            """, (buyer_id, d.get("person_name"), d.get("person_email"), d.get("contact")))

        conn.commit()
        return jsonify({"id": buyer_id, "products_linked": products_linked}), 201
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

# ─── UPDATE BUYER ───────────────────────────────────────────
@app.route("/api/buyers/<int:buyer_id>", methods=["PUT"])
def update_buyer(buyer_id):
    d = request.json
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE buyers SET
                name=COALESCE(%s, name), country=COALESCE(%s, country),
                state=COALESCE(%s, state), city=COALESCE(%s, city),
                address=COALESCE(%s, address), contact=COALESCE(%s, contact),
                email=COALESCE(%s, email), destination_port=COALESCE(%s, destination_port)
            WHERE id = %s
        """, (d.get("name"), d.get("country"), d.get("state"), d.get("city"),
              d.get("address"), d.get("contact"), d.get("email"),
              d.get("destination_port"), buyer_id))
        conn.commit()
        return jsonify({"ok": True})
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

# ─── DELETE BUYER ───────────────────────────────────────────
@app.route("/api/buyers/<int:buyer_id>", methods=["DELETE"])
def delete_buyer(buyer_id):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM buyer_contacts WHERE buyer_id = %s", [buyer_id])
        cur.execute("DELETE FROM buyer_products WHERE buyer_id = %s", [buyer_id])
        cur.execute("DELETE FROM buyers WHERE id = %s", [buyer_id])
        conn.commit()
        return jsonify({"ok": True})
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

# ─── ADD SHIPMENT ───────────────────────────────────────────
@app.route("/api/shipments", methods=["POST"])
def add_shipment():
    d = request.json
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SELECT id FROM products WHERE name = %s", [d.get("product_name")])
        prod = cur.fetchone()
        if not prod:
            return jsonify({"error": "Product not found"}), 404

        cur.execute("""
            INSERT INTO buyer_products
            (buyer_id, product_id, shipment_id, hs_code, product_description,
             unit, quantity, value_inr, unit_price, seller, seller_country,
             seller_state, seller_city, seller_address, origin_port, ship_date)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            RETURNING id
        """, (d["buyer_id"], prod["id"], d.get("shipment_id"), d.get("hs_code"),
              d.get("product_description"), d.get("unit"), d.get("quantity"),
              d.get("value_inr"), d.get("unit_price"), d.get("seller"),
              d.get("seller_country"), d.get("seller_state"), d.get("seller_city"),
              d.get("seller_address"), d.get("origin_port"), d.get("ship_date")))
        new_id = cur.fetchone()["id"]
        conn.commit()
        return jsonify({"id": new_id}), 201
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

if __name__ == "__main__":
    print("=" * 55)
    print("  Food Supplier DB  →  http://localhost:5000")
    print("=" * 55)
    app.run(debug=True, port=5000)
