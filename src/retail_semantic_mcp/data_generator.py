"""Deterministic synthetic omnichannel retail dataset generator with Pandera contracts.

Generates realistic retail operations data across 4 channels (Web, Mobile App, Marketplace,
Physical Store) over 180 days, including intentional production-like anomalies:
- Duplicate order records (tested & deduplicated in dbt staging)
- Cancelled orders & partial/full product returns
- Marketplace promotional subsidies & high return rates on Apparel
- Historical COGS/price updates (tracked via dbt SCD Type 2 snapshot)
- High-velocity SKUs approaching stockout (for operational war-room analysis)
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import pandera.pandas as pa
from pandera.typing import Series

from retail_semantic_mcp.logging_utils import get_logger

logger = get_logger(__name__)


class ProductSchema(pa.DataFrameModel):
    product_id: Series[str] = pa.Field(unique=True)
    sku: Series[str] = pa.Field(unique=True)
    product_name: Series[str]
    category: Series[str] = pa.Field(
        isin=["Electronics", "Apparel", "Home & Kitchen", "Beauty", "Sports"]
    )
    brand: Series[str]
    list_price: Series[float] = pa.Field(gt=0)
    unit_cogs: Series[float] = pa.Field(gt=0)
    updated_at: Series[pd.Timestamp]


class ChannelSchema(pa.DataFrameModel):
    channel_id: Series[str] = pa.Field(unique=True)
    channel_name: Series[str] = pa.Field(
        isin=["Web Direct", "Mobile App", "Marketplace", "Physical Store"]
    )
    channel_type: Series[str] = pa.Field(isin=["digital", "partner", "store"])
    region: Series[str] = pa.Field(isin=["Southeast", "South", "Northeast", "Midwest"])
    commission_rate: Series[float] = pa.Field(ge=0.0, le=0.35)


class OrderItemSchema(pa.DataFrameModel):
    order_item_id: Series[str] = pa.Field(unique=True)
    order_id: Series[str]
    product_id: Series[str]
    quantity: Series[int] = pa.Field(gt=0)
    unit_list_price: Series[float] = pa.Field(gt=0)
    discount_amount: Series[float] = pa.Field(ge=0)
    shipping_subsidy: Series[float] = pa.Field(ge=0)
    unit_cogs: Series[float] = pa.Field(gt=0)


class OrderSchema(pa.DataFrameModel):
    order_id: Series[str] = pa.Field(unique=True)
    customer_id: Series[str]
    channel_id: Series[str]
    order_status: Series[str] = pa.Field(isin=["completed", "cancelled"])


class ReturnSchema(pa.DataFrameModel):
    return_id: Series[str] = pa.Field(unique=True)
    order_item_id: Series[str]
    order_id: Series[str]
    returned_quantity: Series[int] = pa.Field(gt=0)
    refund_amount: Series[float] = pa.Field(ge=0)
    return_reason: Series[str]


class DailyInventorySchema(pa.DataFrameModel):
    product_id: Series[str]
    warehouse_region: Series[str] = pa.Field(isin=["Southeast", "South"])
    on_hand_units: Series[int] = pa.Field(ge=0)
    in_transit_units: Series[int] = pa.Field(ge=0)
    reorder_point_units: Series[int] = pa.Field(gt=0)
    supplier_lead_time_days: Series[int] = pa.Field(gt=0)
    unit_cogs: Series[float] = pa.Field(gt=0)


@dataclass(frozen=True)
class GenerationSummary:
    """Row counts and anomaly statistics from synthetic generation."""

    products: int
    channels: int
    orders_raw: int
    duplicate_orders_injected: int
    quarantine_anomalies_injected: int
    order_items: int
    returns: int
    daily_inventory: int
    output_dir: Path

    def to_dict(self) -> dict[str, Any]:
        return {
            "products": self.products,
            "channels": self.channels,
            "orders_raw": self.orders_raw,
            "duplicate_orders_injected": self.duplicate_orders_injected,
            "quarantine_anomalies_injected": self.quarantine_anomalies_injected,
            "order_items": self.order_items,
            "returns": self.returns,
            "daily_inventory": self.daily_inventory,
            "output_dir": str(self.output_dir),
        }


def _build_channels() -> pd.DataFrame:
    rows = [
        ("CH-WEB-SE", "Web Direct", "digital", "Southeast", 0.025),
        ("CH-WEB-SO", "Web Direct", "digital", "South", 0.025),
        ("CH-APP-SE", "Mobile App", "digital", "Southeast", 0.015),
        ("CH-APP-NE", "Mobile App", "digital", "Northeast", 0.015),
        ("CH-MKT-SE", "Marketplace", "partner", "Southeast", 0.165),
        ("CH-MKT-SO", "Marketplace", "partner", "South", 0.165),
        ("CH-MKT-MW", "Marketplace", "partner", "Midwest", 0.165),
        ("CH-STR-SE", "Physical Store", "store", "Southeast", 0.000),
        ("CH-STR-SO", "Physical Store", "store", "South", 0.000),
        ("CH-STR-NE", "Physical Store", "store", "Northeast", 0.000),
    ]
    df = pd.DataFrame(
        rows,
        columns=[
            "channel_id",
            "channel_name",
            "channel_type",
            "region",
            "commission_rate",
        ],
    )
    return ChannelSchema.validate(df)


def _build_products(rng: random.Random, reference_date: date) -> pd.DataFrame:
    catalog_specs = [
        ("Electronics", "NovaTech", 450.0, 1800.0, 0.62, 0.72),
        ("Apparel", "UrbanLoom", 90.0, 380.0, 0.35, 0.48),
        ("Home & Kitchen", "CasaCraft", 120.0, 650.0, 0.44, 0.56),
        ("Beauty", "LumiereLab", 65.0, 290.0, 0.28, 0.38),
        ("Sports", "ApexMotion", 140.0, 720.0, 0.46, 0.58),
    ]
    item_nouns = {
        "Electronics": [
            "ANC Headphones",
            "Smartwatch Pro",
            "4K Webcam",
            "Mechanical Keyboard",
            "USB-C Hub",
            "Bluetooth Speaker",
            "Portable SSD 1TB",
            "Wireless Mouse",
        ],
        "Apparel": [
            "Merino Knit Sweater",
            "Tailored Chino",
            "Waterproof Parka",
            "Linen Overshirt",
            "Running Hoodie",
            "Denim Jacket",
            "Cotton Polo",
            "Athleisure Jogger",
        ],
        "Home & Kitchen": [
            "Espresso Maker",
            "Cast Iron Skillet",
            "Air Purifier",
            "Chef Knife Set",
            "Ceramic Cookware",
            "Smart Kettle",
            "Thermal Carafe",
            "Linen Bedding Set",
        ],
        "Beauty": [
            "Vitamin C Serum",
            "Hydrating Gel Cream",
            "SPF 50 Fluid",
            "Retinol Night Oil",
            "Botanical Cleanser",
            "Peptide Eye Balm",
            "Repair Hair Mask",
            "Mineral Mist",
        ],
        "Sports": [
            "Carbon Running Shoe",
            "Yoga Mat Pro",
            "Adjustable Dumbbell",
            "Cycling Helmet",
            "Hydration Vest",
            "Resistance Band Kit",
            "Trail Backpack",
            "Smart Jump Rope",
        ],
    }

    rows: list[dict[str, Any]] = []
    idx = 1
    for category, brand, min_p, max_p, min_cogs_r, max_cogs_r in catalog_specs:
        for noun in item_nouns[category]:
            list_price = round(rng.uniform(min_p, max_p), 2)
            cogs_ratio = rng.uniform(min_cogs_r, max_cogs_r)
            unit_cogs = round(list_price * cogs_ratio, 2)
            updated_at = pd.Timestamp(reference_date - timedelta(days=rng.randint(1, 45)))
            rows.append(
                {
                    "product_id": f"PRD-{idx:04d}",
                    "sku": f"SKU-{category[:3].upper()}-{idx:04d}",
                    "product_name": f"{brand} {noun}",
                    "category": category,
                    "brand": brand,
                    "list_price": list_price,
                    "unit_cogs": unit_cogs,
                    "updated_at": updated_at,
                }
            )
            idx += 1

    df = pd.DataFrame(rows)
    return ProductSchema.validate(df)


def generate_retail_dataset(
    output_dir: Path,
    seed: int = 42,
    num_days: int = 180,
    reference_date: date | None = None,
) -> GenerationSummary:
    """Generate deterministic omnichannel retail Parquet files into output_dir."""
    rng = random.Random(seed)
    ref_date = reference_date or date(2026, 11, 30)
    start_date = ref_date - timedelta(days=num_days - 1)
    output_dir.mkdir(parents=True, exist_ok=True)

    channels_df = _build_channels()
    products_df = _build_products(rng, ref_date)

    channel_records = channels_df.to_dict("records")
    product_records = products_df.to_dict("records")

    # Channel weights reflect realistic omnichannel distribution
    channel_weights = [
        18 if c["channel_name"] == "Web Direct"
        else 22 if c["channel_name"] == "Mobile App"
        else 28 if c["channel_name"] == "Marketplace"
        else 14
        for c in channel_records
    ]

    # Mark 6 hero SKUs that have high velocity and intentional stockout pressure
    hero_stockout_skus = {
        "PRD-0001",
        "PRD-0002",
        "PRD-0009",
        "PRD-0017",
        "PRD-0025",
        "PRD-0033",
    }

    orders_rows: list[dict[str, Any]] = []
    order_items_rows: list[dict[str, Any]] = []
    returns_rows: list[dict[str, Any]] = []
    daily_demand_counter: dict[tuple[date, str], int] = {}

    order_seq = 1
    item_seq = 1
    return_seq = 1

    for day_offset in range(num_days):
        current_date = start_date + timedelta(days=day_offset)
        # Weekend lift + gentle growth trend + late-period promotional surge
        weekday_mult = 1.25 if current_date.weekday() in (4, 5) else 1.0
        trend_mult = 1.0 + (day_offset / num_days) * 0.22
        promo_period = day_offset >= (num_days - 30)
        promo_mult = 1.18 if promo_period else 1.0
        n_orders = max(14, int(round(22 * weekday_mult * trend_mult * promo_mult)))

        for _ in range(n_orders):
            channel = rng.choices(channel_records, weights=channel_weights, k=1)[0]
            order_id = f"ORD-{order_seq:07d}"
            order_seq += 1

            # Realistic order status distribution
            cancel_prob = 0.08 if channel["channel_name"] == "Marketplace" else 0.04
            status = "cancelled" if rng.random() < cancel_prob else "completed"

            order_ts = datetime(
                current_date.year,
                current_date.month,
                current_date.day,
                rng.randint(8, 22),
                rng.randint(0, 59),
                rng.randint(0, 59),
            )
            customer_id = f"CUST-{rng.randint(1, 1800):05d}"

            orders_rows.append(
                {
                    "order_id": order_id,
                    "customer_id": customer_id,
                    "channel_id": channel["channel_id"],
                    "order_date": current_date,
                    "order_timestamp": pd.Timestamp(order_ts),
                    "order_status": status,
                    "ingested_at": pd.Timestamp(order_ts + timedelta(minutes=rng.randint(2, 45))),
                }
            )

            n_items = rng.choices([1, 2, 3], weights=[62, 28, 10], k=1)[0]
            chosen_products = rng.sample(product_records, k=n_items)

            for prod in chosen_products:
                order_item_id = f"OIT-{item_seq:08d}"
                item_seq += 1

                qty = rng.choices([1, 2, 3], weights=[76, 18, 6], k=1)[0]
                if prod["product_id"] in hero_stockout_skus:
                    qty = min(4, qty + 1)

                unit_price = float(prod["list_price"])
                # Late-period COGS inflation on Electronics (+5%) to create real margin story
                unit_cogs = float(prod["unit_cogs"])
                if promo_period and prod["category"] == "Electronics":
                    unit_cogs = round(unit_cogs * 1.05, 2)

                gross_line = unit_price * qty
                # Aggressive discounting on Marketplace & during last 30 days
                base_disc_pct = (
                    rng.uniform(0.08, 0.22)
                    if channel["channel_name"] == "Marketplace"
                    else rng.uniform(0.00, 0.12)
                )
                if promo_period:
                    base_disc_pct = min(0.30, base_disc_pct + 0.04)
                discount_amount = round(gross_line * base_disc_pct, 2)

                # Shipping subsidy incurred by retailer on digital/partner orders
                shipping_subsidy = (
                    0.0
                    if channel["channel_type"] == "store"
                    else round(rng.uniform(12.0, 28.0), 2)
                    if channel["channel_name"] == "Marketplace"
                    else round(rng.uniform(5.0, 15.0), 2)
                )

                order_items_rows.append(
                    {
                        "order_item_id": order_item_id,
                        "order_id": order_id,
                        "product_id": prod["product_id"],
                        "quantity": qty,
                        "unit_list_price": unit_price,
                        "discount_amount": discount_amount,
                        "shipping_subsidy": shipping_subsidy,
                        "unit_cogs": unit_cogs,
                    }
                )

                if status == "completed":
                    key = (current_date, prod["product_id"])
                    daily_demand_counter[key] = daily_demand_counter.get(key, 0) + qty

                    # Return probability: Apparel + Marketplace has elevated return rate
                    return_prob = 0.045
                    if prod["category"] == "Apparel":
                        return_prob += 0.115
                    if channel["channel_name"] == "Marketplace":
                        return_prob += 0.045
                    if promo_period and prod["category"] == "Apparel":
                        return_prob += 0.03

                    if rng.random() < return_prob:
                        return_qty = rng.randint(1, qty)
                        net_unit_paid = max(0.0, (gross_line - discount_amount) / qty)
                        refund_amount = round(net_unit_paid * return_qty, 2)
                        return_date = current_date + timedelta(days=rng.randint(2, 18))
                        reason = rng.choices(
                            [
                                "Size / Fit Issue",
                                "Damaged in Transit",
                                "Product Not as Described",
                                "Customer Changed Mind",
                            ],
                            weights=[45, 22, 18, 15]
                            if prod["category"] == "Apparel"
                            else [10, 38, 27, 25],
                            k=1,
                        )[0]
                        returns_rows.append(
                            {
                                "return_id": f"RET-{return_seq:07d}",
                                "order_item_id": order_item_id,
                                "order_id": order_id,
                                "return_date": return_date,
                                "returned_quantity": return_qty,
                                "refund_amount": refund_amount,
                                "return_reason": reason,
                            }
                        )
                        return_seq += 1

    # Generate periodic daily inventory snapshots for the last 30 days
    inventory_rows: list[dict[str, Any]] = []
    inv_start = ref_date - timedelta(days=29)
    for prod in product_records:
        pid = prod["product_id"]
        is_hero_low = pid in hero_stockout_skus
        on_hand = rng.randint(25, 45) if is_hero_low else rng.randint(120, 320)
        lead_time_days = rng.randint(10, 16) if is_hero_low else rng.randint(5, 10)
        reorder_point = 55 if is_hero_low else 65

        for d_off in range(30):
            snap_date = inv_start + timedelta(days=d_off)
            sold_today = daily_demand_counter.get((snap_date, pid), 0)
            on_hand = max(0, on_hand - sold_today)
            # Non-hero SKUs replenish normally; hero SKUs suffer delayed replenishment
            if not is_hero_low and on_hand < reorder_point and d_off % 7 == 0:
                on_hand += rng.randint(90, 150)
            elif is_hero_low and on_hand < 8 and d_off < 22:
                on_hand += rng.randint(10, 18)

            in_transit = rng.randint(15, 35) if on_hand < reorder_point else 0
            inventory_rows.append(
                {
                    "snapshot_date": snap_date,
                    "product_id": pid,
                    "warehouse_region": rng.choice(["Southeast", "South"]),
                    "on_hand_units": int(on_hand),
                    "in_transit_units": int(in_transit),
                    "reorder_point_units": int(reorder_point),
                    "supplier_lead_time_days": int(lead_time_days),
                    "unit_cogs": float(prod["unit_cogs"]),
                }
            )

    # Validate clean business data against Pandera Data Contracts before injecting WAP anomalies
    clean_orders_df = OrderSchema.validate(pd.DataFrame(orders_rows))
    order_items_df = OrderItemSchema.validate(pd.DataFrame(order_items_rows))
    clean_returns_df = ReturnSchema.validate(pd.DataFrame(returns_rows))
    clean_inventory_df = DailyInventorySchema.validate(pd.DataFrame(inventory_rows))

    # Inject controlled Write-Audit-Publish (WAP) anomalies routed to mart_quarantine_records
    quarantine_returns = pd.DataFrame(
        [
            {
                "return_id": "RET-BAD-0001",
                "order_item_id": order_items_rows[0]["order_item_id"],
                "order_id": order_items_rows[0]["order_id"],
                "return_date": ref_date - timedelta(days=5),
                "returned_quantity": 1,
                "refund_amount": -45.00,
                "return_reason": "Size / Fit Issue",
            },
            {
                "return_id": "RET-BAD-0002",
                "order_item_id": order_items_rows[1]["order_item_id"],
                "order_id": order_items_rows[1]["order_id"],
                "return_date": ref_date - timedelta(days=3),
                "returned_quantity": 1,
                "refund_amount": -120.50,
                "return_reason": "Damaged in Transit",
            },
            {
                "return_id": "RET-ORPHAN-01",
                "order_item_id": "OIT-99999991",
                "order_id": "ORD-9999991",
                "return_date": ref_date - timedelta(days=2),
                "returned_quantity": 1,
                "refund_amount": 89.90,
                "return_reason": "Customer Changed Mind",
            },
            {
                "return_id": "RET-ORPHAN-02",
                "order_item_id": "OIT-99999992",
                "order_id": "ORD-9999992",
                "return_date": ref_date - timedelta(days=1),
                "returned_quantity": 2,
                "refund_amount": 210.00,
                "return_reason": "Product Not as Described",
            },
        ]
    )
    quarantine_inventory = pd.DataFrame(
        [
            {
                "snapshot_date": ref_date,
                "product_id": "PRD-0001",
                "warehouse_region": "Southeast",
                "on_hand_units": -5,
                "in_transit_units": 0,
                "reorder_point_units": 55,
                "supplier_lead_time_days": 12,
                "unit_cogs": float(product_records[0]["unit_cogs"]),
            },
            {
                "snapshot_date": ref_date,
                "product_id": "PRD-0002",
                "warehouse_region": "South",
                "on_hand_units": -12,
                "in_transit_units": 10,
                "reorder_point_units": 55,
                "supplier_lead_time_days": 14,
                "unit_cogs": float(product_records[1]["unit_cogs"]),
            },
        ]
    )
    quarantine_anomalies_count = len(quarantine_returns) + len(quarantine_inventory)

    # Inject 25 duplicate order rows with later ingested_at timestamps to test dbt deduplication
    duplicate_count = 25
    duplicate_samples = rng.sample(orders_rows, k=duplicate_count)
    dup_rows = []
    for orig in duplicate_samples:
        dup = dict(orig)
        dup["ingested_at"] = orig["ingested_at"] + timedelta(minutes=17)
        dup_rows.append(dup)
    orders_df = pd.concat([clean_orders_df, pd.DataFrame(dup_rows)], ignore_index=True)
    returns_df = pd.concat([clean_returns_df, quarantine_returns], ignore_index=True)
    inventory_df = pd.concat([clean_inventory_df, quarantine_inventory], ignore_index=True)

    # Guard against NaN in numerical outputs
    assert not math.isnan(float(order_items_df["unit_list_price"].sum()))

    products_df.to_parquet(output_dir / "products.parquet", index=False)
    channels_df.to_parquet(output_dir / "channels.parquet", index=False)
    orders_df.to_parquet(output_dir / "orders.parquet", index=False)
    order_items_df.to_parquet(output_dir / "order_items.parquet", index=False)
    returns_df.to_parquet(output_dir / "returns.parquet", index=False)
    inventory_df.to_parquet(output_dir / "daily_inventory.parquet", index=False)

    summary = GenerationSummary(
        products=len(products_df),
        channels=len(channels_df),
        orders_raw=len(orders_df),
        duplicate_orders_injected=duplicate_count,
        quarantine_anomalies_injected=quarantine_anomalies_count,
        order_items=len(order_items_df),
        returns=len(returns_df),
        daily_inventory=len(inventory_df),
        output_dir=output_dir,
    )
    logger.info(
        "Generated deterministic omnichannel retail dataset",
        extra={"extra_fields": summary.to_dict()},
    )
    return summary
