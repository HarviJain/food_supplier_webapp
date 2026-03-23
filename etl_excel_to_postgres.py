"""
Food Supplier Database - ETL Script
Converts Excel data to PostgreSQL database.

Usage:
    pip install pandas openpyxl psycopg2-binary
    python etl_excel_to_postgres.py

Configure DB connection at the top of the file.
"""

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
import re
import sys

# ─── DATABASE CONFIG ───────────────────────────────────────────────────────────
DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "food_supplier_db",
    "user": "postgres",
    "password": "Harvi@57",   # <-- CHANGE THIS to your PostgreSQL password
}

EXCEL_FILE = r"C:\Users\Lenovo\Downloads\files (1)\IQF & RTE- 2026 (1).xlsx"

# ─── CATEGORY MAPPING ──────────────────────────────────────────────────────────
SHEET_TO_PRODUCT = {
    "OKRA": ("Vegetables", "Okra"),
    "CORN": ("Vegetables", "Corn"),
    "GREEN PEAS": ("Vegetables", "Green Peas"),
    "MIX VEG": ("Vegetables", "Mix Veg"),
    "FRENCH BEANS ": ("Vegetables", "French Beans"),
    "CARROT": ("Vegetables", "Carrot"),
    "CAULIFLOWER": ("Vegetables", "Cauliflower"),
    "BROCOLLI ": ("Vegetables", "Broccoli"),
    "SPINACH": ("Vegetables", "Spinach"),
    "FRENCH FRIES": ("RTC", "French Fries"),
    "SAMOSA": ("RTC", "Samosa"),
    "Aloo Tikki ": ("RTC", "Aloo Tikki"),
    "MIX NAAN ": ("RTC", "Mix Naan"),
    "ALOO PARATHA ": ("RTC", "Aloo Paratha"),
}

RTE_PRODUCTS = [
    "Dal Makhni", "Chole Chana", "Rajma Masala", "Dal Tadka",
    "Pav Bhaji", "Jeera Rice",
    "Rice + Dal Makhni", "Rice + Chole", "Rice + Rajma",
]


# ─── SQL SCHEMA ────────────────────────────────────────────────────────────────
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id SERIAL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    category_id INTEGER REFERENCES categories(id),
    UNIQUE(name, category_id)
);

CREATE TABLE IF NOT EXISTS buyers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(500) NOT NULL UNIQUE,
    country VARCHAR(200),
    state VARCHAR(200),
    city VARCHAR(200),
    address TEXT,
    contact VARCHAR(200),
    email VARCHAR(300),
    email2 VARCHAR(300),
    destination_port VARCHAR(200)
);

CREATE TABLE IF NOT EXISTS buyer_products (
    id SERIAL PRIMARY KEY,
    buyer_id INTEGER REFERENCES buyers(id),
    product_id INTEGER REFERENCES products(id),
    shipment_id VARCHAR(100),
    hs_code VARCHAR(50),
    industry VARCHAR(200),
    product_description TEXT,
    unit VARCHAR(50),
    quantity NUMERIC,
    value_inr TEXT,
    unit_price TEXT,
    seller VARCHAR(500),
    seller_country VARCHAR(200),
    seller_state VARCHAR(200),
    seller_city VARCHAR(200),
    seller_address TEXT,
    origin_port VARCHAR(200),
    ship_date DATE,
    UNIQUE(buyer_id, shipment_id)
);

CREATE TABLE IF NOT EXISTS buyer_contacts (
    id SERIAL PRIMARY KEY,
    buyer_id INTEGER REFERENCES buyers(id),
    person_name VARCHAR(300),
    email VARCHAR(300),
    contact VARCHAR(200),
    product_id INTEGER REFERENCES products(id)
);

CREATE INDEX IF NOT EXISTS idx_buyers_name ON buyers USING gin(to_tsvector('english', name));
CREATE INDEX IF NOT EXISTS idx_buyers_country ON buyers(country);
CREATE INDEX IF NOT EXISTS idx_buyer_products_buyer ON buyer_products(buyer_id);
CREATE INDEX IF NOT EXISTS idx_buyer_products_product ON buyer_products(product_id);
"""


def clean(val):
    if pd.isna(val):
        return None
    v = str(val).strip()
    return v if v and v.lower() not in ("nan", "none", "-") else None


def parse_date(val):
    if pd.isna(val):
        return None
    try:
        return pd.to_datetime(val).date()
    except Exception:
        return None


def detect_header_row(df):
    """Find the row index where 'buyer_name' appears."""
    for i, row in df.iterrows():
        vals = [str(v).lower().strip() for v in row.values if not pd.isna(v)]
        if "buyer_name" in vals:
            return i
    return None


def read_product_sheet(xl, sheet_name):
    df_raw = xl.parse(sheet_name, header=None)
    hdr_row = detect_header_row(df_raw)
    if hdr_row is None:
        print(f"  [!] Could not detect header in sheet '{sheet_name}', skipping.")
        return pd.DataFrame()

    df = xl.parse(sheet_name, header=hdr_row)
    # Normalize column names
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    # Drop fully empty rows
    df.dropna(how="all", inplace=True)
    return df


def upsert_buyer(cur, name, country, state, city, address, contact, email, email2, dest_port):
    cur.execute("""
        INSERT INTO buyers (name, country, state, city, address, contact, email, email2, destination_port)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (name) DO UPDATE SET
            country = COALESCE(EXCLUDED.country, buyers.country),
            state   = COALESCE(EXCLUDED.state,   buyers.state),
            city    = COALESCE(EXCLUDED.city,    buyers.city),
            address = COALESCE(EXCLUDED.address, buyers.address),
            contact = COALESCE(EXCLUDED.contact, buyers.contact),
            email   = COALESCE(EXCLUDED.email,   buyers.email),
            email2  = COALESCE(EXCLUDED.email2,  buyers.email2),
            destination_port = COALESCE(EXCLUDED.destination_port, buyers.destination_port)
        RETURNING id
    """, (name, country, state, city, address, contact, email, email2, dest_port))
    return cur.fetchone()[0]


def main():
    print("Connecting to PostgreSQL...")
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = False
    cur = conn.cursor()

    print("Creating schema...")
    cur.execute(SCHEMA_SQL)
    conn.commit()

    xl = pd.ExcelFile(EXCEL_FILE)

    # ── Insert categories & products ─────────────────────────────────────────
    categories = {}
    products = {}

    all_cats = set(v[0] for v in SHEET_TO_PRODUCT.values()) | {"RTE"}
    for cat in sorted(all_cats):
        cur.execute("INSERT INTO categories(name) VALUES(%s) ON CONFLICT(name) DO UPDATE SET name=EXCLUDED.name RETURNING id", (cat,))
        categories[cat] = cur.fetchone()[0]

    for sheet, (cat_name, prod_name) in SHEET_TO_PRODUCT.items():
        cur.execute(
            "INSERT INTO products(name, category_id) VALUES(%s,%s) ON CONFLICT(name,category_id) DO UPDATE SET name=EXCLUDED.name RETURNING id",
            (prod_name, categories[cat_name])
        )
        products[prod_name.lower()] = cur.fetchone()[0]

    for rte_prod in RTE_PRODUCTS:
        cur.execute(
            "INSERT INTO products(name, category_id) VALUES(%s,%s) ON CONFLICT(name,category_id) DO UPDATE SET name=EXCLUDED.name RETURNING id",
            (rte_prod, categories["RTE"])
        )
        products[rte_prod.lower()] = cur.fetchone()[0]

    conn.commit()
    print(f"  ✓ {len(categories)} categories, {len(products)} products inserted.")

    # ── Process each product sheet ───────────────────────────────────────────
    total_shipments = 0
    for sheet_name, (cat_name, prod_name) in SHEET_TO_PRODUCT.items():
        if sheet_name not in xl.sheet_names:
            continue
        print(f"\nProcessing sheet: {sheet_name} → {cat_name} / {prod_name}")
        df = read_product_sheet(xl, sheet_name)
        if df.empty:
            continue

        product_id = products[prod_name.lower()]
        sheet_count = 0

        for _, row in df.iterrows():
            buyer_name = clean(row.get("buyer_name"))
            if not buyer_name:
                continue

            country    = clean(row.get("country") or row.get("buyer_country"))
            state      = clean(row.get("buyer_state"))
            city       = clean(row.get("buyer_city"))
            address    = clean(row.get("buyer_address"))
            contact    = clean(row.get("contact") or row.get("conatct"))
            email      = clean(row.get("email"))
            email2     = None  # second email col varies
            dest_port  = clean(row.get("destination_port"))

            # Handle duplicate email columns
            email_cols = [c for c in df.columns if "email" in c]
            if len(email_cols) >= 2:
                email  = clean(row.get(email_cols[0]))
                email2 = clean(row.get(email_cols[1]))

            buyer_id = upsert_buyer(cur, buyer_name, country, state, city, address, contact, email, email2, dest_port)

            shipment_id = clean(row.get("shipment_id"))
            hs_code     = clean(row.get("hs_code"))
            industry    = clean(row.get("industry"))
            product_desc= clean(row.get("product_name"))
            unit        = clean(row.get("unit"))
            quantity    = None
            try:
                q = row.get("quantity")
                if q and not pd.isna(q):
                    quantity = float(str(q).replace(",", "").strip())
            except Exception:
                pass
            value_inr   = clean(row.get("value(inr)"))
            unit_price  = clean(row.get("unit_price"))
            seller      = clean(row.get("seller"))
            seller_ctr  = clean(row.get("seller_country"))
            seller_st   = clean(row.get("seller_state"))
            seller_city = clean(row.get("seller_city"))
            seller_addr = clean(row.get("seller_address"))
            origin_port = clean(row.get("origin_port"))
            ship_date   = parse_date(row.get("date"))

            try:
                cur.execute("""
                    INSERT INTO buyer_products
                    (buyer_id, product_id, shipment_id, hs_code, industry, product_description,
                     unit, quantity, value_inr, unit_price, seller, seller_country, seller_state,
                     seller_city, seller_address, origin_port, ship_date)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (buyer_id, shipment_id) DO NOTHING
                """, (buyer_id, product_id, shipment_id, hs_code, industry, product_desc,
                      unit, quantity, value_inr, unit_price, seller, seller_ctr, seller_st,
                      seller_city, seller_addr, origin_port, ship_date))
                sheet_count += 1
            except Exception as e:
                print(f"    [!] Row error: {e}")
                conn.rollback()
                continue

        conn.commit()
        total_shipments += sheet_count
        print(f"  ✓ {sheet_count} shipment records inserted.")

    # ── Process BUYER sheet ──────────────────────────────────────────────────
    print("\nProcessing BUYER contact sheet...")
    if "BUYER" in xl.sheet_names:
        df_b = xl.parse("BUYER", header=None)
        # Find header row
        hdr = None
        for i, row in df_b.iterrows():
            vals = [str(v).lower().strip() for v in row.values if not pd.isna(v)]
            if "buyer_name" in vals:
                hdr = i
                break

        if hdr is not None:
            df_b = xl.parse("BUYER", header=hdr)
            df_b.columns = [str(c).strip().lower().replace(" ", "_") for c in df_b.columns]
            df_b.dropna(how="all", inplace=True)

            contact_count = 0
            for _, row in df_b.iterrows():
                buyer_name   = clean(row.get("buyer_name"))
                country      = clean(row.get("country"))
                person_name  = clean(row.get("person_name"))
                email        = clean(row.get("email"))
                contact      = clean(row.get("contact"))
                prod_name_raw= clean(row.get("product_name"))

                if not (buyer_name or person_name):
                    continue

                # Upsert buyer
                if buyer_name:
                    buyer_id = upsert_buyer(cur, buyer_name, country, None, None, None, contact, email, None, None)
                else:
                    # continuation row — find last buyer
                    cur.execute("SELECT id FROM buyers ORDER BY id DESC LIMIT 1")
                    row_r = cur.fetchone()
                    buyer_id = row_r[0] if row_r else None

                if not buyer_id:
                    continue

                # Resolve product
                prod_id = None
                if prod_name_raw:
                    for pk, pv in products.items():
                        if pk in prod_name_raw.lower():
                            prod_id = pv
                            break

                cur.execute("""
                    INSERT INTO buyer_contacts (buyer_id, person_name, email, contact, product_id)
                    VALUES (%s,%s,%s,%s,%s)
                """, (buyer_id, person_name, email, contact, prod_id))
                contact_count += 1

            conn.commit()
            print(f"  ✓ {contact_count} buyer contacts inserted.")

    print(f"\n{'='*50}")
    print(f"ETL Complete!")
    print(f"  Categories : {len(categories)}")
    print(f"  Products   : {len(products)}")
    print(f"  Shipments  : {total_shipments}")
    print(f"{'='*50}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
