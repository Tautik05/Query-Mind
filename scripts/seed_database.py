"""Deterministic synthetic e-commerce dataset seeder for QueryMind.

Creates the `analytics` schema and populates:
- categories
- products
- customers
- orders
- order_items

Usage:
    python scripts/seed_database.py
    python scripts/seed_database.py --reset
"""

from __future__ import annotations

import argparse
import os
import random
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import psycopg
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

SCHEMA_SQL = """
CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS analytics.categories (
    category_id SERIAL PRIMARY KEY,
    category_name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS analytics.products (
    product_id SERIAL PRIMARY KEY,
    product_name VARCHAR(150) NOT NULL,
    category_id INTEGER NOT NULL REFERENCES analytics.categories(category_id) ON DELETE RESTRICT,
    price NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    cost NUMERIC(10, 2) NOT NULL CHECK (cost >= 0),
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.customers (
    customer_id SERIAL PRIMARY KEY,
    customer_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    city VARCHAR(100) NOT NULL,
    country VARCHAR(100) NOT NULL,
    customer_segment VARCHAR(50) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.orders (
    order_id SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES analytics.customers(customer_id) ON DELETE RESTRICT,
    order_date DATE NOT NULL,
    order_status VARCHAR(30) NOT NULL,
    total_amount NUMERIC(12, 2) NOT NULL CHECK (total_amount >= 0)
);

CREATE TABLE IF NOT EXISTS analytics.order_items (
    order_item_id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES analytics.orders(order_id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES analytics.products(product_id) ON DELETE RESTRICT,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(10, 2) NOT NULL CHECK (unit_price >= 0),
    discount NUMERIC(4, 2) NOT NULL DEFAULT 0.00 CHECK (discount >= 0 AND discount < 1)
);

CREATE INDEX IF NOT EXISTS idx_products_category ON analytics.products(category_id);
CREATE INDEX IF NOT EXISTS idx_customers_segment ON analytics.customers(customer_segment);
CREATE INDEX IF NOT EXISTS idx_customers_country ON analytics.customers(country);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON analytics.orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_date ON analytics.orders(order_date);
CREATE INDEX IF NOT EXISTS idx_orders_status ON analytics.orders(order_status);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON analytics.order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_product ON analytics.order_items(product_id);
"""

CATEGORIES_AND_PRODUCTS: dict[str, list[tuple[str, str, str]]] = {
    'Electronics': [
        ('Noise-Cancelling Headphones', '249.99', '115.00'),
        ('4K USB-C Monitor 27"', '399.99', '220.00'),
        ('Mechanical Wireless Keyboard', '139.99', '58.00'),
        ('Ergonomic Wireless Mouse', '79.99', '30.00'),
        ('Portable SSD 2TB', '179.99', '95.00'),
        ('Smart Home Hub Pro', '129.99', '55.00'),
    ],
    'Home & Kitchen': [
        ('Espresso Machine Barista', '449.00', '235.00'),
        ('Air Fryer Digital 6QT', '119.99', '52.00'),
        ('Cast Iron Dutch Oven', '89.99', '36.00'),
        ('HEPA Air Purifier', '199.99', '92.00'),
        ('Robot Vacuum Cleaner', '329.00', '165.00'),
        ('Chef Knife Set 8-Piece', '149.99', '60.00'),
    ],
    'Apparel': [
        ('Merino Wool Crewneck', '95.00', '38.00'),
        ('All-Weather Rain Jacket', '145.00', '58.00'),
        ('Performance Running Shoes', '129.00', '52.00'),
        ('Selvedge Denim Jeans', '110.00', '44.00'),
        ('Organic Cotton Hoodie', '68.00', '25.00'),
        ('Cashmere Scarf', '85.00', '34.00'),
    ],
    'Sports & Outdoors': [
        ('Carbon Trekking Poles', '89.00', '35.00'),
        ('Insulated Water Bottle 32oz', '34.99', '11.00'),
        ('2-Person Backpacking Tent', '259.00', '125.00'),
        ('Adjustable Dumbbell Set', '299.00', '155.00'),
        ('Yoga Mat Pro Grip', '64.99', '22.00'),
        ('GPS Fitness Watch', '229.00', '110.00'),
    ],
    'Office & Stationery': [
        ('Ergonomic Mesh Office Chair', '349.00', '175.00'),
        ('Electric Standing Desk Frame', '429.00', '225.00'),
        ('LED Desk Lamp with Wireless Charger', '59.99', '22.00'),
        ('Fountain Pen Brass Edition', '74.99', '26.00'),
        ('Leather Bound Planner', '29.99', '9.50'),
        ('Monitor Arm Dual Mount', '109.99', '45.00'),
    ],
    'Beauty & Personal Care': [
        ('Sonic Electric Toothbrush', '99.99', '38.00'),
        ('Vitamin C Facial Serum', '44.99', '12.00'),
        ('Ionic Hair Dryer Pro', '159.99', '68.00'),
        ('Hydrating Night Cream', '54.99', '16.00'),
        ('Aromatherapy Diffuser', '49.99', '18.00'),
        ('Mineral Sunscreen SPF 50', '28.99', '8.50'),
    ],
}

LOCATIONS: list[tuple[str, str]] = [
    ('New York', 'United States'),
    ('San Francisco', 'United States'),
    ('Austin', 'United States'),
    ('Chicago', 'United States'),
    ('London', 'United Kingdom'),
    ('Manchester', 'United Kingdom'),
    ('Toronto', 'Canada'),
    ('Vancouver', 'Canada'),
    ('Berlin', 'Germany'),
    ('Munich', 'Germany'),
    ('Sydney', 'Australia'),
    ('Melbourne', 'Australia'),
    ('Bengaluru', 'India'),
    ('Mumbai', 'India'),
    ('Paris', 'France'),
]

FIRST_NAMES = [
    'Aarav', 'Emma', 'Liam', 'Olivia', 'Noah', 'Sophia', 'Ethan', 'Maya',
    'Lucas', 'Isabella', 'Mason', 'Ava', 'Oliver', 'Chloe', 'Elijah', 'Zoe',
    'James', 'Nora', 'Benjamin', 'Hannah', 'Daniel', 'Priya', 'Rohan', 'Claire',
]

LAST_NAMES = [
    'Smith', 'Johnson', 'Patel', 'Williams', 'Brown', 'Jones', 'Garcia', 'Miller',
    'Davis', 'Sharma', 'Wilson', 'Taylor', 'Anderson', 'Thomas', 'Moore', 'Martin',
    'Lee', 'Walker', 'Hall', 'Young', 'King', 'Wright', 'Scott', 'Green',
]

SEGMENTS = ['Consumer', 'SMB', 'Enterprise', 'VIP']
SEGMENT_WEIGHTS = [0.48, 0.25, 0.15, 0.12]

ORDER_STATUSES = ['completed', 'shipped', 'processing', 'cancelled', 'refunded']
STATUS_WEIGHTS = [0.82, 0.08, 0.04, 0.04, 0.02]


def _generate_month_slots() -> list[tuple[int, int, int]]:
    """Return (year, month, order_count) with realistic growth and seasonal spikes."""
    slots: list[tuple[int, int, int]] = []
    # 2024: baseline ~50-85 orders/month, Q4 holiday spike
    base_2024 = [52, 48, 56, 60, 64, 68, 62, 66, 72, 78, 98, 115]
    # 2025: ~25% YoY growth, plus an unusual dip in 2025-07 and spike in 2025-11
    base_2025 = [65, 62, 72, 76, 82, 86, 42, 85, 92, 98, 132, 145]
    # 2026 (Jan-Nov): continued growth
    base_2026 = [80, 76, 88, 94, 100, 106, 98, 104, 112, 118, 148]

    for m_idx, count in enumerate(base_2024, start=1):
        slots.append((2024, m_idx, count))
    for m_idx, count in enumerate(base_2025, start=1):
        slots.append((2025, m_idx, count))
    for m_idx, count in enumerate(base_2026, start=1):
        slots.append((2026, m_idx, count))
    return slots


def _days_in_month(year: int, month: int) -> int:
    if month == 12:
        return 31
    return (date(year, month + 1, 1) - date(year, month, 1)).days


def seed_database(reset: bool = False, seed: int = 42) -> dict[str, int]:
    """Create schema and seed deterministic e-commerce data."""
    database_url = os.environ.get('DATABASE_URL')
    if not database_url:
        raise RuntimeError('DATABASE_URL environment variable is not set.')

    rng = random.Random(seed)

    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)

            if reset:
                cur.execute(
                    """
                    TRUNCATE TABLE
                        analytics.order_items,
                        analytics.orders,
                        analytics.products,
                        analytics.customers,
                        analytics.categories
                    RESTART IDENTITY CASCADE;
                    """
                )
            else:
                cur.execute('SELECT COUNT(*) FROM analytics.orders;')
                existing = cur.fetchone()[0]
                if existing > 0:
                    return {'skipped': 1, 'orders': existing}

            # 1. Categories & Products
            category_ids: dict[str, int] = {}
            product_rows: list[tuple[int, Decimal]] = []

            for category_name, items in CATEGORIES_AND_PRODUCTS.items():
                cur.execute(
                    """
                    INSERT INTO analytics.categories (category_name)
                    VALUES (%s)
                    RETURNING category_id;
                    """,
                    (category_name,),
                )
                cat_id = cur.fetchone()[0]
                category_ids[category_name] = cat_id

                for prod_name, price_str, cost_str in items:
                    created = datetime(2023, 10, 1, tzinfo=UTC) + timedelta(
                        days=rng.randint(0, 60)
                    )
                    cur.execute(
                        """
                        INSERT INTO analytics.products
                            (product_name, category_id, price, cost, created_at)
                        VALUES (%s, %s, %s, %s, %s)
                        RETURNING product_id, price;
                        """,
                        (
                            prod_name,
                            cat_id,
                            Decimal(price_str),
                            Decimal(cost_str),
                            created,
                        ),
                    )
                    prod_id, prod_price = cur.fetchone()
                    product_rows.append((prod_id, prod_price))

            # 2. Customers (250 deterministic customers)
            customer_ids: list[int] = []
            customer_segments: dict[int, str] = {}
            for idx in range(1, 251):
                first = FIRST_NAMES[(idx * 7 + rng.randint(0, 3)) % len(FIRST_NAMES)]
                last = LAST_NAMES[(idx * 11 + rng.randint(0, 5)) % len(LAST_NAMES)]
                name = f'{first} {last}'
                email = f'{first.lower()}.{last.lower()}.{idx}@example.com'
                city, country = rng.choice(LOCATIONS)
                segment = rng.choices(SEGMENTS, weights=SEGMENT_WEIGHTS, k=1)[0]
                created_at = datetime(2023, 11, 1, tzinfo=UTC) + timedelta(
                    days=rng.randint(0, 950)
                )
                cur.execute(
                    """
                    INSERT INTO analytics.customers
                        (customer_name, email, city, country, customer_segment, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING customer_id;
                    """,
                    (name, email, city, country, segment, created_at),
                )
                cust_id = cur.fetchone()[0]
                customer_ids.append(cust_id)
                customer_segments[cust_id] = segment

            # 3. Orders & Order Items (batched via Psycopg 3 executemany)
            discount_choices = [
                Decimal('0.00'),
                Decimal('0.00'),
                Decimal('0.00'),
                Decimal('0.05'),
                Decimal('0.10'),
                Decimal('0.15'),
                Decimal('0.20'),
            ]

            order_params: list[tuple[int, date, str, Decimal]] = []
            order_pending_items: list[list[tuple[int, int, Decimal, Decimal]]] = []

            for year, month, order_count in _generate_month_slots():
                max_day = _days_in_month(year, month)
                for _ in range(order_count):
                    cust_id = rng.choice(customer_ids)
                    segment = customer_segments[cust_id]
                    order_dt = date(year, month, rng.randint(1, max_day))
                    status = rng.choices(ORDER_STATUSES, weights=STATUS_WEIGHTS, k=1)[0]

                    max_items = 5 if segment in ('Enterprise', 'VIP') else 3
                    num_items = rng.randint(1, max_items)
                    chosen_products = rng.sample(product_rows, k=num_items)

                    order_total = Decimal('0.00')
                    pending_items: list[tuple[int, int, Decimal, Decimal]] = []

                    for prod_id, unit_price in chosen_products:
                        qty_max = 4 if segment == 'Enterprise' else 2
                        qty = rng.randint(1, qty_max)
                        discount = rng.choice(discount_choices)
                        line_total = (
                            unit_price * Decimal(qty) * (Decimal('1.00') - discount)
                        ).quantize(Decimal('0.01'))
                        order_total += line_total
                        pending_items.append((prod_id, qty, unit_price, discount))

                    order_params.append((cust_id, order_dt, status, order_total))
                    order_pending_items.append(pending_items)

            cur.executemany(
                """
                INSERT INTO analytics.orders
                    (customer_id, order_date, order_status, total_amount)
                VALUES (%s, %s, %s, %s)
                RETURNING order_id;
                """,
                order_params,
                returning=True,
            )

            inserted_order_ids: list[int] = []
            while True:
                row = cur.fetchone()
                if row is not None:
                    inserted_order_ids.append(row[0])
                if not cur.nextset():
                    break

            item_params: list[tuple[int, int, int, Decimal, Decimal]] = []
            for order_id, pending_items in zip(
                inserted_order_ids, order_pending_items, strict=True
            ):
                for prod_id, qty, unit_price, discount in pending_items:
                    item_params.append((order_id, prod_id, qty, unit_price, discount))

            cur.executemany(
                """
                INSERT INTO analytics.order_items
                    (order_id, product_id, quantity, unit_price, discount)
                VALUES (%s, %s, %s, %s, %s);
                """,
                item_params,
            )

            total_orders = len(inserted_order_ids)
            total_items = len(item_params)

        conn.commit()

    return {
        'categories': len(CATEGORIES_AND_PRODUCTS),
        'products': len(product_rows),
        'customers': len(customer_ids),
        'orders': total_orders,
        'order_items': total_items,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description='Seed QueryMind analytical database.')
    parser.add_argument(
        '--reset',
        action='store_true',
        help='Truncate and re-seed all analytical tables.',
    )
    args = parser.parse_args()
    summary = seed_database(reset=args.reset)
    print(f'Seed summary: {summary}')


if __name__ == '__main__':
    main()
