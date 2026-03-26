# """
# Food Supplier Database - Flask Backend
# Run: python app.py
# Then open: http://localhost:5000
# """

# from flask import Flask, jsonify, request, send_from_directory
# from flask_cors import CORS
# import psycopg2
# import psycopg2.extras
# import os

# app = Flask(__name__, static_folder=".")
# CORS(app)

# # ─── DATABASE CONFIG ────────────────────────────────────────
# # Edit your password below before running
# DB_CONFIG = {
#     "host":     "localhost",
#     "port":     5432,
#     "dbname":   "food_supplier_db",
#     "user":     "postgres",
#     "password": "Harvi@57",   # <-- CHANGE THIS
# }

# def get_conn():
#     return psycopg2.connect(**DB_CONFIG)

# def db(query, params=None, fetch="all"):
#     conn = get_conn()
#     try:
#         cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
#         cur.execute(query, params or [])
#         if fetch == "all":
#             result = cur.fetchall()
#         elif fetch == "one":
#             result = cur.fetchone()
#         else:
#             result = None
#         conn.commit()
#         return result
#     finally:
#         conn.close()

# # ─── SERVE FRONTEND ─────────────────────────────────────────
# @app.route("/")
# def index():
#     return send_from_directory(".", "food_supplier_webapp.html")

# # ─── STATS ──────────────────────────────────────────────────
# @app.route("/api/stats")
# def stats():
#     buyers     = db("SELECT COUNT(*) AS n FROM buyers", fetch="one")["n"]
#     countries  = db("SELECT COUNT(DISTINCT country) AS n FROM buyers WHERE country IS NOT NULL", fetch="one")["n"]
#     products   = db("SELECT COUNT(*) AS n FROM products", fetch="one")["n"]
#     shipments  = db("SELECT COUNT(*) AS n FROM buyer_products", fetch="one")["n"]
#     return jsonify({"buyers": buyers, "countries": countries, "products": products, "shipments": shipments})

# # ─── CATEGORIES & PRODUCTS ──────────────────────────────────
# @app.route("/api/categories")
# def categories():
#     rows = db("""
#         SELECT c.id, c.name AS category,
#                json_agg(json_build_object('id', p.id, 'name', p.name) ORDER BY p.name) AS products
#         FROM categories c
#         JOIN products p ON p.category_id = c.id
#         GROUP BY c.id, c.name
#         ORDER BY c.name
#     """)
#     return jsonify([dict(r) for r in rows])

# @app.route("/api/product-counts")
# def product_counts():
#     rows = db("""
#         SELECT p.name AS product, c.name AS category, COUNT(DISTINCT bp.buyer_id) AS buyer_count
#         FROM products p
#         JOIN categories c ON c.id = p.category_id
#         LEFT JOIN buyer_products bp ON bp.product_id = p.id
#         GROUP BY p.name, c.name
#         ORDER BY c.name, p.name
#     """)
#     return jsonify([dict(r) for r in rows])

# # ─── COUNTRIES LIST ─────────────────────────────────────────
# @app.route("/api/countries")
# def countries():
#     rows = db("SELECT DISTINCT country FROM buyers WHERE country IS NOT NULL ORDER BY country")
#     return jsonify([r["country"] for r in rows])

# # ─── SEARCH BUYERS ──────────────────────────────────────────
# @app.route("/api/buyers")
# def buyers():
#     q        = request.args.get("q", "").strip()
#     country  = request.args.get("country", "").strip()
#     category = request.args.get("category", "").strip()
#     product  = request.args.get("product", "").strip()

#     where = ["1=1"]
#     params = []

#     if q:
#         where.append("""(
#             b.name ILIKE %s
#             OR EXISTS (
#                 SELECT 1 FROM buyer_products bp2
#                 WHERE bp2.buyer_id = b.id AND bp2.seller ILIKE %s
#             )
#         )""")
#         params += [f"%{q}%", f"%{q}%"]

#     if country:
#         where.append("b.country = %s")
#         params.append(country)

#     if product:
#         where.append("""EXISTS (
#             SELECT 1 FROM buyer_products bp3
#             JOIN products p3 ON p3.id = bp3.product_id
#             WHERE bp3.buyer_id = b.id AND p3.name = %s
#         )""")
#         params.append(product)
#     elif category:
#         where.append("""EXISTS (
#             SELECT 1 FROM buyer_products bp4
#             JOIN products p4 ON p4.id = bp4.product_id
#             JOIN categories c4 ON c4.id = p4.category_id
#             WHERE bp4.buyer_id = b.id AND c4.name = %s
#         )""")
#         params.append(category)

#     sql = f"""
#         SELECT
#             b.id, b.name, b.country, b.state, b.city,
#             b.address, b.contact, b.email, b.email2, b.destination_port,
#             COUNT(DISTINCT bp.id)      AS shipment_count,
#             COUNT(DISTINCT bp.product_id) AS product_count,
#             json_agg(DISTINCT p.name) FILTER (WHERE p.name IS NOT NULL) AS products
#         FROM buyers b
#         LEFT JOIN buyer_products bp ON bp.buyer_id = b.id
#         LEFT JOIN products p ON p.id = bp.product_id
#         WHERE {' AND '.join(where)}
#         GROUP BY b.id, b.name, b.country, b.state, b.city,
#                  b.address, b.contact, b.email, b.email2, b.destination_port
#         ORDER BY b.name
#         LIMIT 500
#     """
#     rows = db(sql, params)
#     return jsonify([dict(r) for r in rows])

# # ─── BUYER DETAIL ───────────────────────────────────────────
# @app.route("/api/buyers/<int:buyer_id>")
# def buyer_detail(buyer_id):
#     buyer = db("SELECT * FROM buyers WHERE id = %s", [buyer_id], fetch="one")
#     if not buyer:
#         return jsonify({"error": "Not found"}), 404

#     shipments = db("""
#         SELECT bp.*, p.name AS product_name, c.name AS category_name
#         FROM buyer_products bp
#         JOIN products p ON p.id = bp.product_id
#         JOIN categories c ON c.id = p.category_id
#         WHERE bp.buyer_id = %s
#         ORDER BY bp.ship_date DESC NULLS LAST
#     """, [buyer_id])

#     contacts = db("""
#         SELECT bc.*, p.name AS product_name
#         FROM buyer_contacts bc
#         LEFT JOIN products p ON p.id = bc.product_id
#         WHERE bc.buyer_id = %s
#     """, [buyer_id])

#     return jsonify({
#         "buyer":     dict(buyer),
#         "shipments": [dict(s) for s in shipments],
#         "contacts":  [dict(c) for c in contacts],
#     })

# # ─── ADD BUYER ──────────────────────────────────────────────
# @app.route("/api/buyers", methods=["POST"])
# def add_buyer():
#     d = request.json
#     name = (d.get("name") or "").strip()
#     if not name:
#         return jsonify({"error": "Name is required"}), 400

#     conn = get_conn()
#     try:
#         cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

#         # Check duplicate
#         cur.execute("SELECT id FROM buyers WHERE LOWER(name) = LOWER(%s)", [name])
#         existing = cur.fetchone()
#         if existing:
#             buyer_id = existing["id"]
#         else:
#             cur.execute("""
#                 INSERT INTO buyers (name, country, state, city, address, contact, email, email2, destination_port)
#                 VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
#             """, (name, d.get("country"), d.get("state"), d.get("city"),
#                   d.get("address"), d.get("contact"), d.get("email"),
#                   d.get("email2"), d.get("destination_port")))
#             buyer_id = cur.fetchone()["id"]

#         # Link products
#         products_linked = 0
#         for prod_name in (d.get("products") or []):
#             cur.execute("SELECT id FROM products WHERE name = %s", [prod_name])
#             prod = cur.fetchone()
#             if prod:
#                 cur.execute("""
#                     INSERT INTO buyer_products (buyer_id, product_id, unit, value_inr)
#                     VALUES (%s, %s, %s, %s)
#                     ON CONFLICT DO NOTHING
#                 """, (buyer_id, prod["id"], d.get("unit"), d.get("value_inr")))
#                 products_linked += 1

#         # Add contact person
#         if d.get("person_name"):
#             cur.execute("""
#                 INSERT INTO buyer_contacts (buyer_id, person_name, email, contact)
#                 VALUES (%s, %s, %s, %s)
#             """, (buyer_id, d.get("person_name"), d.get("person_email"), d.get("contact")))

#         conn.commit()
#         return jsonify({"id": buyer_id, "products_linked": products_linked}), 201
#     except Exception as e:
#         conn.rollback()
#         return jsonify({"error": str(e)}), 500
#     finally:
#         conn.close()

# # ─── UPDATE BUYER ───────────────────────────────────────────
# @app.route("/api/buyers/<int:buyer_id>", methods=["PUT"])
# def update_buyer(buyer_id):
#     d = request.json
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("""
#             UPDATE buyers SET
#                 name=COALESCE(%s, name), country=COALESCE(%s, country),
#                 state=COALESCE(%s, state), city=COALESCE(%s, city),
#                 address=COALESCE(%s, address), contact=COALESCE(%s, contact),
#                 email=COALESCE(%s, email), destination_port=COALESCE(%s, destination_port)
#             WHERE id = %s
#         """, (d.get("name"), d.get("country"), d.get("state"), d.get("city"),
#               d.get("address"), d.get("contact"), d.get("email"),
#               d.get("destination_port"), buyer_id))
#         conn.commit()
#         return jsonify({"ok": True})
#     except Exception as e:
#         conn.rollback()
#         return jsonify({"error": str(e)}), 500
#     finally:
#         conn.close()

# # ─── DELETE BUYER ───────────────────────────────────────────
# @app.route("/api/buyers/<int:buyer_id>", methods=["DELETE"])
# def delete_buyer(buyer_id):
#     conn = get_conn()
#     try:
#         cur = conn.cursor()
#         cur.execute("DELETE FROM buyer_contacts WHERE buyer_id = %s", [buyer_id])
#         cur.execute("DELETE FROM buyer_products WHERE buyer_id = %s", [buyer_id])
#         cur.execute("DELETE FROM buyers WHERE id = %s", [buyer_id])
#         conn.commit()
#         return jsonify({"ok": True})
#     except Exception as e:
#         conn.rollback()
#         return jsonify({"error": str(e)}), 500
#     finally:
#         conn.close()

# # ─── ADD SHIPMENT ───────────────────────────────────────────
# @app.route("/api/shipments", methods=["POST"])
# def add_shipment():
#     d = request.json
#     conn = get_conn()
#     try:
#         cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
#         cur.execute("SELECT id FROM products WHERE name = %s", [d.get("product_name")])
#         prod = cur.fetchone()
#         if not prod:
#             return jsonify({"error": "Product not found"}), 404

#         cur.execute("""
#             INSERT INTO buyer_products
#             (buyer_id, product_id, shipment_id, hs_code, product_description,
#              unit, quantity, value_inr, unit_price, seller, seller_country,
#              seller_state, seller_city, seller_address, origin_port, ship_date)
#             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
#             RETURNING id
#         """, (d["buyer_id"], prod["id"], d.get("shipment_id"), d.get("hs_code"),
#               d.get("product_description"), d.get("unit"), d.get("quantity"),
#               d.get("value_inr"), d.get("unit_price"), d.get("seller"),
#               d.get("seller_country"), d.get("seller_state"), d.get("seller_city"),
#               d.get("seller_address"), d.get("origin_port"), d.get("ship_date")))
#         new_id = cur.fetchone()["id"]
#         conn.commit()
#         return jsonify({"id": new_id}), 201
#     except Exception as e:
#         conn.rollback()
#         return jsonify({"error": str(e)}), 500
#     finally:
#         conn.close()

# if __name__ == "__main__":
#     print("=" * 55)
#     print("  Food Supplier DB  →  http://localhost:5000")
#     print("=" * 55)
#     app.run(debug=True, port=5000)



"""
Food Supplier Database - Flask Backend (v2)
New: smart product text search + exclude keywords + price/qty range + sort
Run: python app.py  →  open http://localhost:5000
"""

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import psycopg2
import psycopg2.extras
import re

app = Flask(__name__, static_folder=".")
CORS(app)

# ─── DATABASE CONFIG ────────────────────────────────────────
DB_CONFIG = {
    "host":     "localhost",
    "port":     5432,
    "dbname":   "food_supplier_db",
    "user":     "postgres",
    "password": "your_password_here",   # <-- CHANGE THIS
}

def get_conn():
    return psycopg2.connect(**DB_CONFIG)

def db(query, params=None, fetch="all"):
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(query, params or [])
        if fetch == "all":   result = cur.fetchall()
        elif fetch == "one": result = cur.fetchone()
        else:                result = None
        conn.commit()
        return result
    finally:
        conn.close()

# ─── MIGRATION: add full-text search index if not exists ─────
# Run once on startup — safe to re-run
MIGRATION_SQL = """
-- Full-text search index on buyer_products for fast product search
CREATE INDEX IF NOT EXISTS idx_bp_desc_fts
    ON buyer_products USING gin(to_tsvector('english', COALESCE(product_description,'')));

CREATE INDEX IF NOT EXISTS idx_bp_hs ON buyer_products(hs_code);

-- Numeric columns for price/qty sorting (already stored as text/numeric — ensure qty is numeric)
-- quantity is already NUMERIC in schema, value_inr is TEXT (we parse client-side for display)
"""

def run_migration():
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(MIGRATION_SQL)
        conn.commit()
        conn.close()
        print("  ✓ DB indexes verified.")
    except Exception as e:
        print(f"  [!] Migration warning: {e}")

# ─── SERVE FRONTEND ─────────────────────────────────────────
@app.route("/")
def index():
    return send_from_directory(".", "food_supplier_webapp.html")

# ─── STATS ──────────────────────────────────────────────────
@app.route("/api/stats")
def stats():
    buyers    = db("SELECT COUNT(*) AS n FROM buyers", fetch="one")["n"]
    countries = db("SELECT COUNT(DISTINCT country) AS n FROM buyers WHERE country IS NOT NULL", fetch="one")["n"]
    products  = db("SELECT COUNT(*) AS n FROM products", fetch="one")["n"]
    shipments = db("SELECT COUNT(*) AS n FROM buyer_products", fetch="one")["n"]
    return jsonify({"buyers": buyers, "countries": countries, "products": products, "shipments": shipments})

# ─── CATEGORIES & PRODUCTS ──────────────────────────────────
@app.route("/api/categories")
def categories():
    rows = db("""
        SELECT c.id, c.name AS category,
               json_agg(json_build_object('id', p.id, 'name', p.name) ORDER BY p.name) AS products
        FROM categories c
        JOIN products p ON p.category_id = c.id
        GROUP BY c.id, c.name ORDER BY c.name
    """)
    return jsonify([dict(r) for r in rows])

@app.route("/api/product-counts")
def product_counts():
    rows = db("""
        SELECT p.name AS product, c.name AS category, COUNT(DISTINCT bp.buyer_id) AS buyer_count
        FROM products p
        JOIN categories c ON c.id = p.category_id
        LEFT JOIN buyer_products bp ON bp.product_id = p.id
        GROUP BY p.name, c.name ORDER BY c.name, p.name
    """)
    return jsonify([dict(r) for r in rows])

# ─── COUNTRIES LIST ─────────────────────────────────────────
@app.route("/api/countries")
def countries():
    rows = db("SELECT DISTINCT country FROM buyers WHERE country IS NOT NULL ORDER BY country")
    return jsonify([r["country"] for r in rows])

# ─── HELPER: parse include/exclude keywords ─────────────────
# e.g. "okra frozen -seeds -raw" → include=["okra","frozen"], exclude=["seeds","raw"]
def parse_keyword_query(raw):
    include, exclude = [], []
    for token in raw.strip().split():
        if token.startswith("-") and len(token) > 1:
            exclude.append(token[1:].lower())
        else:
            include.append(token.lower())
    return include, exclude

# ─── SEARCH BUYERS (v2) ─────────────────────────────────────
@app.route("/api/buyers")
def buyers():
    q          = request.args.get("q", "").strip()
    country    = request.args.get("country", "").strip()
    category   = request.args.get("category", "").strip()
    product    = request.args.get("product", "").strip()

    # Product description keyword search (new)
    prod_search = request.args.get("prod_search", "").strip()

    # Price / Qty filters (new)
    qty_min    = request.args.get("qty_min", "").strip()
    qty_max    = request.args.get("qty_max", "").strip()
    sort_by    = request.args.get("sort_by", "").strip()   # qty_asc, qty_desc, price_asc, price_desc, name_asc, name_desc
    limit      = int(request.args.get("limit", 500))

    where  = ["1=1"]
    params = []

    # ── Buyer name / seller search ──
    if q:
        where.append("""(
            b.name ILIKE %s
            OR EXISTS (
                SELECT 1 FROM buyer_products bp2
                WHERE bp2.buyer_id = b.id AND bp2.seller ILIKE %s
            )
        )""")
        params += [f"%{q}%", f"%{q}%"]

    # ── Country ──
    if country:
        where.append("b.country = %s")
        params.append(country)

    # ── Category / product sidebar filter ──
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

    # ── Smart product description search with exclude keywords ──
    if prod_search:
        include_kws, exclude_kws = parse_keyword_query(prod_search)

        # Build include conditions: all include keywords must appear in ANY of these fields
        for kw in include_kws:
            where.append("""EXISTS (
                SELECT 1 FROM buyer_products bps
                JOIN products ps ON ps.id = bps.product_id
                WHERE bps.buyer_id = b.id AND (
                    bps.product_description ILIKE %s
                    OR ps.name               ILIKE %s
                    OR bps.hs_code           ILIKE %s
                    OR bps.industry          ILIKE %s
                )
            )""")
            params += [f"%{kw}%", f"%{kw}%", f"%{kw}%", f"%{kw}%"]

        # Build exclude conditions: none of the exclude keywords should appear
        for ex in exclude_kws:
            where.append("""NOT EXISTS (
                SELECT 1 FROM buyer_products bpe
                JOIN products pe ON pe.id = bpe.product_id
                WHERE bpe.buyer_id = b.id AND (
                    bpe.product_description ILIKE %s
                    OR pe.name               ILIKE %s
                )
            )""")
            params += [f"%{ex}%", f"%{ex}%"]

    # ── Quantity range filter ──
    if qty_min:
        try:
            where.append("""EXISTS (
                SELECT 1 FROM buyer_products bpq
                WHERE bpq.buyer_id = b.id AND bpq.quantity >= %s
            )""")
            params.append(float(qty_min))
        except ValueError:
            pass

    if qty_max:
        try:
            where.append("""EXISTS (
                SELECT 1 FROM buyer_products bpq2
                WHERE bpq2.buyer_id = b.id AND bpq2.quantity <= %s
            )""")
            params.append(float(qty_max))
        except ValueError:
            pass

    # ── ORDER BY ──
    sort_map = {
        "qty_asc":    "MAX(bp.quantity) ASC  NULLS LAST",
        "qty_desc":   "MAX(bp.quantity) DESC NULLS LAST",
        "name_asc":   "b.name ASC",
        "name_desc":  "b.name DESC",
    }
    order_clause = sort_map.get(sort_by, "b.name ASC")

    sql = f"""
        SELECT
            b.id, b.name, b.country, b.state, b.city,
            b.address, b.contact, b.email, b.email2, b.destination_port,
            COUNT(DISTINCT bp.id)             AS shipment_count,
            COUNT(DISTINCT bp.product_id)     AS product_count,
            COALESCE(SUM(bp.quantity), 0)     AS total_quantity,
            MAX(bp.quantity)                  AS max_quantity,
            MIN(bp.quantity)                  AS min_quantity,
            json_agg(DISTINCT p.name)  FILTER (WHERE p.name IS NOT NULL)  AS products,
            json_agg(DISTINCT bp.unit) FILTER (WHERE bp.unit IS NOT NULL)  AS units
        FROM buyers b
        LEFT JOIN buyer_products bp ON bp.buyer_id = b.id
        LEFT JOIN products p ON p.id = bp.product_id
        WHERE {' AND '.join(where)}
        GROUP BY b.id, b.name, b.country, b.state, b.city,
                 b.address, b.contact, b.email, b.email2, b.destination_port
        ORDER BY {order_clause}
        LIMIT {limit}
    """
    rows = db(sql, params)
    return jsonify([dict(r) for r in rows])

# ─── PRODUCT DESCRIPTION SEARCH (standalone — for product search tab) ──
@app.route("/api/search-shipments")
def search_shipments():
    """
    Returns individual shipment rows matching the product description query.
    Used for the dedicated Product Search tab.
    Supports: include keywords + -exclude keywords
    Also supports qty/price range and sort.
    """
    prod_search = request.args.get("q", "").strip()
    country     = request.args.get("country", "").strip()
    qty_min     = request.args.get("qty_min", "").strip()
    qty_max     = request.args.get("qty_max", "").strip()
    sort_by     = request.args.get("sort_by", "qty_desc").strip()

    where  = ["1=1"]
    params = []

    if prod_search:
        include_kws, exclude_kws = parse_keyword_query(prod_search)
        for kw in include_kws:
            where.append("""(
                bp.product_description ILIKE %s
                OR p.name               ILIKE %s
                OR bp.hs_code           ILIKE %s
                OR bp.industry          ILIKE %s
            )""")
            params += [f"%{kw}%", f"%{kw}%", f"%{kw}%", f"%{kw}%"]

        for ex in exclude_kws:
            where.append("""NOT (
                bp.product_description ILIKE %s
                OR p.name               ILIKE %s
            )""")
            params += [f"%{ex}%", f"%{ex}%"]

    if country:
        where.append("b.country = %s")
        params.append(country)

    if qty_min:
        try:
            where.append("bp.quantity >= %s")
            params.append(float(qty_min))
        except ValueError:
            pass

    if qty_max:
        try:
            where.append("bp.quantity <= %s")
            params.append(float(qty_max))
        except ValueError:
            pass

    sort_map = {
        "qty_asc":   "bp.quantity ASC  NULLS LAST",
        "qty_desc":  "bp.quantity DESC NULLS LAST",
        "name_asc":  "b.name ASC",
        "name_desc": "b.name DESC",
    }
    order_clause = sort_map.get(sort_by, "bp.quantity DESC NULLS LAST")

    sql = f"""
        SELECT
            bp.id            AS shipment_id_pk,
            bp.shipment_id,
            bp.ship_date,
            bp.product_description,
            bp.hs_code,
            bp.industry,
            bp.quantity,
            bp.unit,
            bp.value_inr,
            bp.unit_price,
            bp.seller,
            bp.seller_country,
            bp.origin_port,
            p.name           AS product_name,
            c.name           AS category_name,
            b.id             AS buyer_id,
            b.name           AS buyer_name,
            b.country        AS buyer_country,
            b.email          AS buyer_email,
            b.contact        AS buyer_contact
        FROM buyer_products bp
        JOIN products p  ON p.id  = bp.product_id
        JOIN categories c ON c.id = p.category_id
        JOIN buyers b    ON b.id  = bp.buyer_id
        WHERE {' AND '.join(where)}
        ORDER BY {order_clause}
        LIMIT 1000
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
        cur.execute("SELECT id FROM buyers WHERE LOWER(name) = LOWER(%s)", [name])
        existing = cur.fetchone()
        buyer_id = existing["id"] if existing else None

        if not buyer_id:
            cur.execute("""
                INSERT INTO buyers (name, country, state, city, address, contact, email, email2, destination_port)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
            """, (name, d.get("country"), d.get("state"), d.get("city"),
                  d.get("address"), d.get("contact"), d.get("email"),
                  d.get("email2"), d.get("destination_port")))
            buyer_id = cur.fetchone()["id"]

        products_linked = 0
        for prod_name in (d.get("products") or []):
            cur.execute("SELECT id FROM products WHERE name = %s", [prod_name])
            prod = cur.fetchone()
            if prod:
                cur.execute("""
                    INSERT INTO buyer_products (buyer_id, product_id, unit, value_inr)
                    VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING
                """, (buyer_id, prod["id"], d.get("unit"), d.get("value_inr")))
                products_linked += 1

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
                name=COALESCE(%s,name), country=COALESCE(%s,country),
                state=COALESCE(%s,state), city=COALESCE(%s,city),
                address=COALESCE(%s,address), contact=COALESCE(%s,contact),
                email=COALESCE(%s,email), destination_port=COALESCE(%s,destination_port)
            WHERE id=%s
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
        cur.execute("DELETE FROM buyer_contacts WHERE buyer_id=%s", [buyer_id])
        cur.execute("DELETE FROM buyer_products  WHERE buyer_id=%s", [buyer_id])
        cur.execute("DELETE FROM buyers          WHERE id=%s",       [buyer_id])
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
        cur.execute("SELECT id FROM products WHERE name=%s", [d.get("product_name")])
        prod = cur.fetchone()
        if not prod:
            return jsonify({"error": "Product not found"}), 404

        cur.execute("""
            INSERT INTO buyer_products
            (buyer_id, product_id, shipment_id, hs_code, product_description,
             unit, quantity, value_inr, unit_price, seller, seller_country,
             seller_state, seller_city, seller_address, origin_port, ship_date)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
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
    run_migration()
    print("=" * 55)
    print("  Food Supplier DB  →  http://localhost:5000")
    print("=" * 55)
    app.run(debug=True, port=5000)
