-- Sweet Shop Billing System - Database Schema (PostgreSQL)

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT,
    unit_type TEXT NOT NULL CHECK(unit_type IN ('kg', 'piece')),
    price NUMERIC NOT NULL,          -- price per kg, or price per piece
    gst_percent NUMERIC DEFAULT 0,   -- 0 = no tax, e.g. 5 for 5% GST
    image_url TEXT,                  -- optional photo URL for the product tile
    active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS bills (
    id SERIAL PRIMARY KEY,
    bill_number TEXT UNIQUE NOT NULL,
    customer_name TEXT,
    customer_phone TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT (NOW() AT TIME ZONE 'Asia/Kolkata'),
    subtotal NUMERIC NOT NULL,
    tax_amount NUMERIC NOT NULL DEFAULT 0,
    discount NUMERIC NOT NULL DEFAULT 0,
    total NUMERIC NOT NULL
);

CREATE TABLE IF NOT EXISTS bill_items (
    id SERIAL PRIMARY KEY,
    bill_id INTEGER NOT NULL REFERENCES bills(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    product_name TEXT NOT NULL,   -- snapshot, in case product is edited later
    unit_type TEXT NOT NULL,
    quantity NUMERIC NOT NULL,    -- kg (e.g. 0.5) or count (e.g. 3)
    price NUMERIC NOT NULL,       -- price per unit at time of billing
    gst_percent NUMERIC NOT NULL DEFAULT 0,
    item_total NUMERIC NOT NULL
);
