"""
Stefab Smart Demand & Production Planning System
Database Seeding Script

Creates reference data ONLY:
- ADMIN and PRODUCTION_MANAGER users (passwords from environment, bcrypt-hashed)
- Categories, regions, customer segments
- Machine models, components and Bill of Materials links
- The single-row data_version counter

Operational sample data (inventory snapshots, component stock and 24 months of
orders) is created only when --demo-data is passed explicitly.

Schema creation is the exclusive responsibility of Alembic:
    alembic upgrade head
    python scripts/seed.py [--demo-data] [--branch DEL]

The script is idempotent: existing users, catalogue rows and demo data are left
untouched, so it is safe to run after every deployment.
"""

import argparse
import os
import random
import sys
from datetime import date, timedelta

# Ensure backend root is on sys.path
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, BASE_DIR)

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

from app.config import settings
from app.database import SessionLocal, engine
from app.models.branch import Branch
from app.models.category import Category
from app.models.customer_segment import CustomerSegment
from app.models.inventory import BOMItem, Component, ComponentStock, InventoryLevel
from app.models.machine import Machine
from app.models.order import Order
from app.models.region import Region
from app.models.user import User, UserRole
from app.utils.auth import hash_password
from app.utils.time import business_today


def _assert_schema_is_current() -> None:
    """Refuse to seed unless Alembic has created and upgraded the schema."""
    inspector = inspect(engine)
    required = {"users", "machines", "data_version", "alembic_version"}
    missing = sorted(required - set(inspector.get_table_names()))
    if missing:
        print("ERROR: database schema is not initialized.")
        print(f"Missing tables: {', '.join(missing)}")
        print("Run: alembic upgrade head")
        sys.exit(1)

    alembic_cfg = AlembicConfig(os.path.join(BASE_DIR, "alembic.ini"))
    head = ScriptDirectory.from_config(alembic_cfg).get_current_head()
    with engine.connect() as connection:
        current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    if current != head:
        print("ERROR: database migrations are not at head.")
        print(f"Current revision: {current or 'none'} | Required: {head}")
        print("Run: alembic upgrade head")
        sys.exit(1)


def _resolve_branch_id(db, branch_code: str | None):
    if not branch_code:
        return None
    code = branch_code.strip().upper()
    if not code:
        return None
    # Branch table may not exist pre-004; treat as optional.
    try:
        branch = db.query(Branch).filter(Branch.code == code).first()
    except Exception:
        print(f"  [!] Branch lookup unavailable; ignoring --branch {code}")
        return None
    if not branch:
        print(f"  [!] Branch {code} not found; user will be created without branch assignment")
        return None
    if not branch.is_active:
        print(f"  [!] Branch {code} is inactive; user will be created without branch assignment")
        return None
    return branch.id


def _ensure_user(db, email: str, full_name: str, password: str, role: str, branch_id=None) -> bool:
    email = email.lower().strip()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        # If branch support exists and user has no branch but one was provided (and not admin), assign it.
        if branch_id is not None and role != UserRole.ADMIN and getattr(existing, "branch_id", None) is None:
            try:
                existing.branch_id = branch_id
                db.add(existing)
                print(f"  [~] Updated existing user branch: {email} -> branch_id={branch_id}")
                return False
            except Exception:
                pass
        print(f"  [=] User already exists, credentials unchanged: {email} ({existing.role})")
        return False
    if not password:
        raise ValueError(f"Password for {email} is empty; set it in the environment.")
    user = User(
        email=email,
        full_name=full_name.strip(),
        hashed_password=hash_password(password),
        role=role,
        is_active=True,
    )
    # branch_id column exists after migration 004
    if hasattr(user, "branch_id"):
        user.branch_id = None if role == UserRole.ADMIN else branch_id
    db.add(user)
    print(f"  [+] Created user: {email} ({role}) branch_id={getattr(user, 'branch_id', None)}")
    return True


def _ensure_reference_data(db) -> dict:
    categories_data = [
        ("Washer Extractors", "Commercial and heavy industrial automated washer extractors"),
        ("Dryers", "High-efficiency tumbling industrial dryers"),
        ("Ironers", "Flatwork cylinder ironers for flat linen & bedsheets"),
        ("Tunnel Washers", "Continuous batch tunnel washing systems"),
        ("Dry Cleaning", "Closed-circuit eco dry cleaning systems"),
        ("Hydro Extractors", "Centrifugal water extraction systems"),
        ("Finishing", "Pneumatic pressing and garment finishing machines"),
    ]
    cat_map = {}
    for name, description in categories_data:
        cat = db.query(Category).filter(Category.name == name).first()
        if not cat:
            cat = Category(name=name, description=description)
            db.add(cat)
            db.flush()
            print(f"  [+] Category: {name}")
        cat_map[name] = cat.id

    regions_data = [
        ("North India", "North", "India", 0.28, 12.0),
        ("South India", "South", "India", 0.32, 18.0),
        ("East India", "East", "India", 0.15, 8.0),
        ("West India", "West", "India", 0.18, 14.0),
        ("Export", "Export", "Global", 0.07, 22.0),
    ]
    region_map = {}
    for name, short_name, country, weight, growth in regions_data:
        region = db.query(Region).filter(Region.name == name).first()
        if not region:
            region = Region(
                name=name,
                short_name=short_name,
                country=country,
                market_weight=weight,
                historical_growth_pct=growth,
            )
            db.add(region)
            db.flush()
            print(f"  [+] Region: {name}")
        region_map[name] = region.id

    segments_data = [
        ("Hotels", 14.0, 0.22, "#0F4C81"),
        ("Hospitals", 22.0, 0.28, "#14B8A6"),
        ("Commercial Laundries", 10.0, 0.20, "#7c3aed"),
        ("Industrial", 8.0, 0.15, "#ea580c"),
        ("Textile", 12.0, 0.10, "#059669"),
        ("Government", 6.0, 0.05, "#dc2626"),
    ]
    segment_map = {}
    for name, growth, weight, color in segments_data:
        segment = db.query(CustomerSegment).filter(CustomerSegment.name == name).first()
        if not segment:
            segment = CustomerSegment(
                name=name, growth_pct=growth, market_weight=weight, color_hex=color
            )
            db.add(segment)
            db.flush()
            print(f"  [+] Customer segment: {name}")
        segment_map[name] = segment.id

    machines_data = [
        ("AXS15", "AXS15 Washer Extractor", "Washer Extractors", "15 kg", 285000, 198000, 21, "#0F4C81"),
        ("AXE20", "AXE20 Washer Extractor", "Washer Extractors", "20 kg", 345000, 241500, 25, "#1a6bb5"),
        ("D50", "Industrial Dryer D50", "Dryers", "50 kg", 195000, 136500, 18, "#14B8A6"),
        ("D80", "Industrial Dryer D80", "Dryers", "80 kg", 265000, 185500, 22, "#0d9488"),
        ("FI120", "Flatwork Ironer FI120", "Ironers", "120 cm", 425000, 297500, 30, "#7c3aed"),
        ("FI180", "Flatwork Ironer FI180", "Ironers", "180 cm", 585000, 409500, 35, "#5b21b6"),
        ("TW300", "Tunnel Washer TW300", "Tunnel Washers", "300 kg/hr", 1850000, 1295000, 60, "#ea580c"),
        ("DC50", "Dry Cleaning Machine DC50", "Dry Cleaning", "12 kg", 475000, 332500, 28, "#b45309"),
        ("HX25", "Hydro Extractor HX25", "Hydro Extractors", "25 kg", 165000, 115500, 15, "#059669"),
        ("FP10", "Finishing Press FP10", "Finishing", "10 kg/hr", 125000, 87500, 12, "#dc2626"),
    ]
    machine_map = {}
    for code, name, cat_name, capacity, price, cost, lead, color in machines_data:
        machine = db.query(Machine).filter(Machine.model_code == code).first()
        if not machine:
            machine = Machine(
                model_code=code,
                name=name,
                category_id=cat_map[cat_name],
                capacity=capacity,
                unit_price=price,
                production_cost=cost,
                lead_time_days=lead,
                color_hex=color,
                is_active=True,
            )
            db.add(machine)
            db.flush()
            print(f"  [+] Machine model: {code} ({name})")
        machine_map[code] = machine.id

    components_data = [
        ("Electric Motors", "units", "Bharat Bijlee Ltd", 18500, 14, 2.5),
        ("Stainless Steel Sheets (304)", "kg", "Jindal Stainless", 320, 7, 25.0),
        ("Heavy-duty Bearings", "sets", "SKF India", 4200, 21, 1.8),
        ("Electrical Control Panels", "units", "Schneider Electric", 24500, 28, 1.2),
        ("Variable Frequency Drives (VFD)", "units", "ABB India", 15500, 14, 1.5),
        ("Perforated Wash Drums", "units", "In-house Fabrication", 35000, 10, 1.0),
        ("Solenoid Water Valves", "units", "Danfoss", 2800, 14, 3.0),
        ("High-temp Oil Seals", "units", "Freudenberg", 950, 7, 4.0),
    ]
    component_map = {}
    for name, unit, supplier, cost, lead, usage in components_data:
        component = db.query(Component).filter(Component.name == name).first()
        if not component:
            component = Component(
                name=name,
                unit=unit,
                supplier=supplier,
                unit_cost=cost,
                lead_time_days=lead,
                avg_daily_usage=usage,
            )
            db.add(component)
            db.flush()
            print(f"  [+] Component: {name}")
        component_map[name] = component.id

    bom_components = [
        "Electric Motors",
        "Stainless Steel Sheets (304)",
        "Heavy-duty Bearings",
        "Electrical Control Panels",
    ]
    for machine_id in machine_map.values():
        for component_name in bom_components:
            component_id = component_map[component_name]
            existing = (
                db.query(BOMItem)
                .filter(
                    BOMItem.machine_id == machine_id,
                    BOMItem.component_id == component_id,
                )
                .first()
            )
            if not existing:
                db.add(
                    BOMItem(machine_id=machine_id, component_id=component_id, qty_per_unit=1)
                )

    return {
        "categories": cat_map,
        "regions": region_map,
        "segments": segment_map,
        "machines": machine_map,
        "components": component_map,
    }


def _seed_demo_data(db, reference: dict, branch_id=None) -> None:
    """Explicitly requested sample operational data (never in production)."""
    component_stock = {
        "Electric Motors": 45,
        "Stainless Steel Sheets (304)": 1200,
        "Heavy-duty Bearings": 12,
        "Electrical Control Panels": 8,
        "Variable Frequency Drives (VFD)": 18,
        "Perforated Wash Drums": 15,
        "Solenoid Water Valves": 35,
        "High-temp Oil Seals": 60,
    }
    today = business_today()
    for name, stock in component_stock.items():
        component_id = reference["components"][name]
        q = db.query(ComponentStock).filter(ComponentStock.component_id == component_id)
        if hasattr(ComponentStock, "branch_id") and branch_id is not None:
            q = q.filter(ComponentStock.branch_id == branch_id)
        exists = q.first()
        if not exists:
            cs = ComponentStock(component_id=component_id, current_stock=stock, as_of_date=today)
            if hasattr(cs, "branch_id"):
                cs.branch_id = branch_id
            db.add(cs)

    inventory = {
        "AXS15": (12, 15, 8),
        "AXE20": (6, 10, 7),
        "D50": (18, 20, 10),
        "D80": (5, 8, 8),
        "FI120": (4, 6, 5),
        "FI180": (2, 4, 3),
        "TW300": (1, 2, 1),
        "DC50": (5, 6, 4),
        "HX25": (8, 12, 6),
        "FP10": (7, 8, 5),
    }
    for code, (stock, wip, safety) in inventory.items():
        machine_id = reference["machines"][code]
        q = db.query(InventoryLevel).filter(InventoryLevel.machine_id == machine_id)
        if hasattr(InventoryLevel, "branch_id") and branch_id is not None:
            q = q.filter(InventoryLevel.branch_id == branch_id)
        exists = q.first()
        if not exists:
            inv = InventoryLevel(
                machine_id=machine_id,
                current_stock=stock,
                in_production=wip,
                safety_stock=safety,
                as_of_date=today,
            )
            if hasattr(inv, "branch_id"):
                inv.branch_id = branch_id
            db.add(inv)

    orders_q = db.query(Order)
    if hasattr(Order, "branch_id") and branch_id is not None:
        orders_q = orders_q.filter(Order.branch_id == branch_id)
    if orders_q.count() > 0:
        print("  [=] Orders already exist for scope; demo orders skipped.")
        return

    random.seed(42)
    base_demands = {
        "AXS15": 18, "AXE20": 14, "D50": 22, "D80": 16, "FI120": 8,
        "FI180": 5, "TW300": 3, "DC50": 7, "HX25": 12, "FP10": 10,
    }
    growth_rates = {
        "AXS15": 0.018, "AXE20": 0.022, "D50": 0.015, "D80": 0.017, "FI120": 0.020,
        "FI180": 0.019, "TW300": 0.025, "DC50": 0.016, "HX25": 0.012, "FP10": 0.010,
    }
    seasonal = [0.92, 0.95, 1.08, 1.15, 1.12, 0.88, 0.82, 0.90, 1.05, 1.18, 1.20, 1.10]
    machine_prices = {
        "AXS15": 285000, "AXE20": 345000, "D50": 195000, "D80": 265000,
        "FI120": 425000, "FI180": 585000, "TW300": 1850000, "DC50": 475000,
        "HX25": 165000, "FP10": 125000,
    }
    region_ids = list(reference["regions"].values())
    segment_ids = list(reference["segments"].values())
    orders = []

    for month_idx in range(24, 0, -1):
        order_month = today - timedelta(days=month_idx * 30)
        for code, machine_id in reference["machines"].items():
            base = base_demands.get(code, 10)
            growth = (1 + growth_rates.get(code, 0.015)) ** (24 - month_idx)
            season = seasonal[order_month.month % 12]
            monthly_units = max(1, int(round(base * growth * season)))

            remaining = monthly_units
            for t in range(random.randint(2, 4)):
                if remaining <= 0:
                    break
                qty = max(
                    1,
                    remaining
                    if t == 3
                    else random.randint(1, max(1, remaining // 2)),
                )
                remaining -= qty
                order = Order(
                    machine_id=machine_id,
                    region_id=random.choice(region_ids),
                    segment_id=random.choice(segment_ids),
                    order_date=order_month.replace(day=random.randint(1, 26)),
                    quantity=qty,
                    unit_price_at_sale=machine_prices[code],
                    status="delivered" if month_idx > 1 else "confirmed",
                )
                if hasattr(order, "branch_id"):
                    order.branch_id = branch_id
                orders.append(order)

    db.bulk_save_objects(orders)
    print(f"  [+] Demo orders: {len(orders)} (branch_id={branch_id})")


def seed_database(demo_data: bool = False, branch: str | None = None) -> None:
    print("=" * 64)
    print("STEFAB DATABASE SEED (reference data)")
    print(f"Target: {settings.DATABASE_URL.split('@')[-1] if '@' in settings.DATABASE_URL else 'PostgreSQL'}")
    print("=" * 64)

    _assert_schema_is_current()

    db = SessionLocal()
    try:
        admin_email = settings.SEED_ADMIN_EMAIL
        production_email = settings.SEED_PRODUCTION_MANAGER_EMAIL
        branch_id = _resolve_branch_id(db, branch)

        print("Users:")
        _ensure_user(
            db,
            admin_email,
            settings.SEED_ADMIN_NAME,
            settings.SEED_ADMIN_PASSWORD,
            UserRole.ADMIN,
            branch_id=branch_id,
        )
        _ensure_user(
            db,
            production_email,
            settings.SEED_PRODUCTION_MANAGER_NAME,
            settings.SEED_PRODUCTION_MANAGER_PASSWORD,
            UserRole.PRODUCTION_MANAGER,
            branch_id=branch_id,
        )

        print("Reference data:")
        reference = _ensure_reference_data(db)

        # Ensure the single-row version counter (normally created by migration 002).
        db.execute(
            text(
                "INSERT INTO data_version (id, version) VALUES (1, 1) "
                "ON CONFLICT (id) DO NOTHING"
            )
        )

        if demo_data:
            print("Demo operational data (--demo-data):")
            _seed_demo_data(db, reference, branch_id=branch_id)

        db.commit()

        print("=" * 64)
        print("SEED COMPLETE")
        print(f"  Admin:             {admin_email}")
        print(f"  Production mgr:    {production_email}")
        if branch:
            print(f"  Branch arg:        {branch.strip().upper()} (resolved branch_id={branch_id})")
        print("  Passwords are read from SEED_* environment variables; they are not printed.")
        print("  Schema changes: alembic upgrade head (never create_all).")
        print("=" * 64)

    except Exception as exc:
        db.rollback()
        print(f"Seeding failed: {exc}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed Stefab reference data.")
    parser.add_argument(
        "--demo-data",
        action="store_true",
        help="Also insert sample inventory and 24 months of demo orders.",
    )
    parser.add_argument(
        "--branch",
        type=str,
        default=os.getenv("DEFAULT_BRANCH_CODE", "DEL"),
        help="Branch code to assign seeded non-admin users/demo data to (e.g. MUM/DEL/PUN).",
    )
    args = parser.parse_args()
    seed_database(demo_data=args.demo_data, branch=args.branch)
