"""Dataset acquisition, normalization, and reproducible Global E-Commerce Sales builder.

Supports two modes:
1. Importing an external Kaggle/UCI Global Superstore CSV (--input path/to/file.csv)
   and normalizing its columns to the platform's canonical schema.
2. Generating a realistic, reproducible 15,000-row Global E-Commerce Sales dataset
   (2020-2024, 30 countries, 5 regions, 3 categories, 15 sub-categories) modeled
   directly on Kaggle's Global Superstore schema — complete with realistic
   seasonality, discount-driven margin erosion, and controlled data-quality issues
   (missing values, duplicate rows, and extreme anomalies) so Task A3 (Data Quality)
   and Task D3 (Anomaly Detection) can be meaningfully demonstrated offline.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import RAW_CSV_PATH, RAW_DATA_DIR

# Canonical column rename map for common Kaggle Global Superstore / Superstore CSVs
KAGGLE_COLUMN_ALIASES: Dict[str, str] = {
    "Order ID": "order_id",
    "Order Date": "order_date",
    "Ship Date": "ship_date",
    "Ship Mode": "ship_mode",
    "Customer ID": "customer_id",
    "Segment": "customer_segment",
    "Customer Segment": "customer_segment",
    "Country": "country",
    "Postal Code": "postal_code",
    "Market": "market",
    "Region": "region",
    "Category": "product_category",
    "Product Category": "product_category",
    "Sub-Category": "sub_category",
    "Sub-category": "sub_category",
    "Sales": "sales",
    "Quantity": "quantity",
    "Discount": "discount",
    "Profit": "profit",
    "Shipping Cost": "shipping_cost",
    "Order Priority": "order_priority",
}

PUBLIC_GLOBAL_SUPERSTORE_URLS: List[str] = [
    "https://raw.githubusercontent.com/sa-diq/Global_superstore_analytics/main/Global_Superstore2.csv",
    "https://raw.githubusercontent.com/skyblasy/AWS-Lamda-CSV-Processing/main/Global_Superstore2.csv",
]

REGION_COUNTRIES: Dict[str, List[str]] = {
    "North America": ["United States", "Canada", "Mexico"],
    "Europe": [
        "United Kingdom",
        "Germany",
        "France",
        "Spain",
        "Italy",
        "Netherlands",
        "Sweden",
        "Poland",
    ],
    "Asia Pacific": [
        "Australia",
        "Japan",
        "India",
        "China",
        "Singapore",
        "South Korea",
        "Indonesia",
        "Thailand",
    ],
    "LATAM": ["Brazil", "Argentina", "Colombia", "Chile", "Peru"],
    "EMEA": [
        "South Africa",
        "United Arab Emirates",
        "Saudi Arabia",
        "Turkey",
        "Egypt",
        "Nigeria",
    ],
}

# (product_category, sub_category, base_unit_price, base_margin, typical_max_discount)
PRODUCT_CATALOG: List[Tuple[str, str, float, float, float]] = [
    ("Technology", "Phones", 420.0, 0.24, 0.25),
    ("Technology", "Copiers", 890.0, 0.34, 0.20),
    ("Technology", "Machines", 650.0, 0.16, 0.35),
    ("Technology", "Accessories", 130.0, 0.29, 0.20),
    ("Furniture", "Chairs", 280.0, 0.15, 0.30),
    ("Furniture", "Tables", 460.0, 0.06, 0.50),
    ("Furniture", "Bookcases", 340.0, 0.11, 0.40),
    ("Furniture", "Furnishings", 95.0, 0.21, 0.25),
    ("Office Supplies", "Storage", 145.0, 0.19, 0.25),
    ("Office Supplies", "Appliances", 230.0, 0.26, 0.20),
    ("Office Supplies", "Binders", 42.0, 0.22, 0.45),
    ("Office Supplies", "Paper", 28.0, 0.38, 0.15),
    ("Office Supplies", "Art", 34.0, 0.30, 0.15),
    ("Office Supplies", "Envelopes", 24.0, 0.36, 0.15),
    ("Office Supplies", "Supplies", 68.0, 0.14, 0.25),
]

SHIP_MODES: List[str] = ["Standard Class", "Second Class", "First Class", "Same Day"]
SHIP_MODE_WEIGHTS: List[float] = [0.58, 0.20, 0.15, 0.07]
SHIP_MODE_DAYS: Dict[str, Tuple[int, int]] = {
    "Standard Class": (4, 7),
    "Second Class": (2, 4),
    "First Class": (1, 3),
    "Same Day": (0, 1),
}

SEGMENTS: List[str] = ["Consumer", "Corporate", "Home Office"]
SEGMENT_WEIGHTS: List[float] = [0.52, 0.30, 0.18]


def generate_global_ecommerce_dataset(
    n_rows: int = 15_000,
    seed: int = 42,
) -> pd.DataFrame:
    """Create a realistic, deterministic Global E-Commerce Sales DataFrame.

    Includes seasonality (Q4 holiday surge), YoY growth from 2020–2024, realistic
    discount-to-profit erosion, and deliberate mild data-quality imperfections
    (missing values, whitespace/case drift, duplicates, and extreme anomalies)
    that are cleanly profiled and handled in Task A3.
    """
    rng = np.random.default_rng(seed)

    # Order dates spanning 2020-01-01 to 2024-12-31 with Q4 seasonal weight + YoY growth
    all_dates = pd.date_range("2020-01-01", "2024-12-31", freq="D")
    year_weights = np.where(
        all_dates.year == 2020,
        0.78,
        np.where(
            all_dates.year == 2021,
            0.90,
            np.where(
                all_dates.year == 2022,
                1.00,
                np.where(all_dates.year == 2023, 1.12, 1.24),
            ),
        ),
    )
    month_weights = np.where(
        all_dates.month.isin([11, 12]),
        1.45,
        np.where(all_dates.month.isin([1, 2]), 0.78, 1.0),
    )
    date_probs = (year_weights * month_weights)
    date_probs /= date_probs.sum()
    order_dates = pd.to_datetime(rng.choice(all_dates, size=n_rows, p=date_probs))

    # Shipping mode and ship_date
    ship_modes = rng.choice(SHIP_MODES, size=n_rows, p=SHIP_MODE_WEIGHTS)
    lead_days = np.array(
        [rng.integers(SHIP_MODE_DAYS[m][0], SHIP_MODE_DAYS[m][1] + 1) for m in ship_modes]
    )
    ship_dates = order_dates + pd.to_timedelta(lead_days, unit="D")

    # Geography
    regions_list = list(REGION_COUNTRIES.keys())
    region_probs = [0.30, 0.26, 0.22, 0.12, 0.10]
    regions = rng.choice(regions_list, size=n_rows, p=region_probs)
    countries = np.array([rng.choice(REGION_COUNTRIES[r]) for r in regions])

    # Customer segment & IDs
    segments = rng.choice(SEGMENTS, size=n_rows, p=SEGMENT_WEIGHTS)
    customer_nums = rng.integers(1000, 4200, size=n_rows)
    customer_ids = np.array([f"CUST-{num:04d}" for num in customer_nums])

    # Products
    prod_indices = rng.integers(0, len(PRODUCT_CATALOG), size=n_rows)
    categories = np.array([PRODUCT_CATALOG[i][0] for i in prod_indices])
    sub_categories = np.array([PRODUCT_CATALOG[i][1] for i in prod_indices])
    base_prices = np.array([PRODUCT_CATALOG[i][2] for i in prod_indices], dtype=float)
    base_margins = np.array([PRODUCT_CATALOG[i][3] for i in prod_indices], dtype=float)
    max_discounts = np.array([PRODUCT_CATALOG[i][4] for i in prod_indices], dtype=float)

    # Quantity (skewed small integers 1..14)
    quantities = np.clip(rng.geometric(p=0.33, size=n_rows), 1, 14)

    # Discounts (zero-inflated realistic tiers)
    has_discount = rng.random(n_rows) < 0.48
    raw_discounts = np.where(
        has_discount,
        np.round(rng.uniform(0.05, 1.0, size=n_rows) * max_discounts, 2),
        0.0,
    )
    # Regional discount behavior (LATAM & EMEA run slightly deeper promos)
    raw_discounts = np.where(
        np.isin(regions, ["LATAM", "EMEA"]) & has_discount,
        np.clip(np.round(raw_discounts + 0.08, 2), 0.0, 0.70),
        raw_discounts,
    )

    # Gross sales with log-normal product price variation and YoY inflation/mix shift
    price_noise = rng.lognormal(mean=0.0, sigma=0.28, size=n_rows)
    region_price_factor = np.where(
        regions == "North America",
        1.12,
        np.where(regions == "Europe", 1.06, np.where(regions == "Asia Pacific", 1.00, 0.86)),
    )
    unit_prices = base_prices * price_noise * region_price_factor
    sales = np.round(unit_prices * quantities * (1.0 - raw_discounts), 2)

    # Shipping cost based on mode + sales/quantity
    mode_cost_mult = np.where(
        ship_modes == "Same Day",
        0.16,
        np.where(ship_modes == "First Class", 0.12, np.where(ship_modes == "Second Class", 0.08, 0.05)),
    )
    shipping_cost = np.round(
        np.maximum(2.5, sales * mode_cost_mult + quantities * rng.uniform(0.8, 2.2, size=n_rows)),
        2,
    )

    # Profit modeled with realistic discount erosion (steep discounts destroy margin)
    margin_noise = rng.normal(0.0, 0.055, size=n_rows)
    effective_margin = base_margins - 0.88 * raw_discounts + margin_noise
    profit = np.round(sales * effective_margin - 0.18 * shipping_cost, 2)

    # Inject ~65 realistic business anomalies (flash extreme discounts / bulk B2B orders / pricing errors)
    anomaly_idx = rng.choice(n_rows, size=min(n_rows, 65), replace=False)
    for idx in anomaly_idx[:35]:
        raw_discounts[idx] = float(rng.choice([0.65, 0.70, 0.75, 0.80]))
        sales[idx] = round(float(sales[idx] * rng.uniform(1.8, 3.2)), 2)
        profit[idx] = round(float(-abs(sales[idx]) * rng.uniform(0.45, 0.85)), 2)
    for idx in anomaly_idx[35:]:
        quantities[idx] = int(rng.integers(18, 35))
        sales[idx] = round(float(sales[idx] * rng.uniform(3.5, 6.5)), 2)
        profit[idx] = round(float(sales[idx] * rng.uniform(0.28, 0.44)), 2)

    # Order IDs
    order_ids = [
        f"ORD-{dt.year}-{i + 100001:06d}" for i, dt in enumerate(order_dates)
    ]

    df = pd.DataFrame(
        {
            "order_id": order_ids,
            "order_date": order_dates.strftime("%Y-%m-%d"),
            "ship_date": ship_dates.strftime("%Y-%m-%d"),
            "ship_mode": ship_modes,
            "customer_id": customer_ids,
            "customer_segment": segments,
            "country": countries,
            "region": regions,
            "product_category": categories,
            "sub_category": sub_categories,
            "sales": sales,
            "quantity": quantities,
            "discount": raw_discounts,
            "profit": profit,
            "shipping_cost": shipping_cost,
        }
    )

    # Inject controlled raw data-quality imperfections for Task A3 profiling & cleaning
    # 1. Missing values (~1.2% shipping_cost, ~0.6% customer_segment, ~0.4% discount)
    miss_ship = rng.choice(n_rows, size=int(n_rows * 0.012), replace=False)
    miss_seg = rng.choice(n_rows, size=int(n_rows * 0.006), replace=False)
    miss_disc = rng.choice(n_rows, size=int(n_rows * 0.004), replace=False)
    df.loc[miss_ship, "shipping_cost"] = np.nan
    df.loc[miss_seg, "customer_segment"] = np.nan
    df.loc[miss_disc, "discount"] = np.nan

    # 2. Minor whitespace / casing inconsistencies in categoricals (~1.5% of rows)
    messy_cat = rng.choice(n_rows, size=int(n_rows * 0.015), replace=False)
    df.loc[messy_cat[: len(messy_cat) // 2], "ship_mode"] = (
        " " + df.loc[messy_cat[: len(messy_cat) // 2], "ship_mode"].str.lower() + " "
    )
    df.loc[messy_cat[len(messy_cat) // 2 :], "product_category"] = (
        df.loc[messy_cat[len(messy_cat) // 2 :], "product_category"].str.upper() + " "
    )

    # 3. Exact duplicate rows (45 rows)
    dup_rows = df.sample(n=min(45, len(df)), random_state=seed)
    df = pd.concat([df, dup_rows], ignore_index=True)

    return df


def normalize_external_csv(input_path: Path) -> pd.DataFrame:
    """Load an external Kaggle/UCI Global Superstore CSV, drop PII, and normalize column names."""
    try:
        df = pd.read_csv(input_path, encoding="utf-8", low_memory=False)
    except UnicodeDecodeError:
        df = pd.read_csv(input_path, encoding="latin-1", low_memory=False)

    # Explicitly drop PII column (`Customer Name`) per Academic & Dataset Privacy Policy
    rename_map = {}
    seen_targets = set()
    for col in df.columns:
        if col in KAGGLE_COLUMN_ALIASES:
            target = KAGGLE_COLUMN_ALIASES[col]
            if target not in seen_targets:
                rename_map[col] = target
                seen_targets.add(target)
    df = df.rename(columns=rename_map)

    if "region" not in df.columns and "market" in df.columns:
        df["region"] = df["market"]

    required_cols = [
        "order_id",
        "order_date",
        "ship_mode",
        "customer_segment",
        "country",
        "region",
        "product_category",
        "sub_category",
        "sales",
        "quantity",
        "discount",
        "profit",
    ]
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"External CSV is missing required canonical columns: {missing}")

    if "ship_date" not in df.columns:
        parsed_order = pd.to_datetime(df["order_date"], format="mixed", dayfirst=True, errors="coerce")
        df["ship_date"] = (parsed_order + pd.to_timedelta(3, unit="D")).dt.strftime("%Y-%m-%d")
    if "customer_id" not in df.columns:
        df["customer_id"] = [f"CUST-{i % 3000 + 1000:04d}" for i in range(len(df))]
    if "shipping_cost" not in df.columns:
        df["shipping_cost"] = np.round(np.maximum(2.0, df["sales"].astype(float) * 0.08), 2)

    # Retain grouping relationships, never the original customer/order identifiers.
    for column, prefix in (("customer_id", "C"), ("order_id", "O")):
        codes, _ = pd.factorize(df[column], sort=False)
        df[column] = [f"{prefix}{code + 1:06d}" if code >= 0 else None for code in codes]

    base_cols = [
        "order_id",
        "order_date",
        "ship_date",
        "ship_mode",
        "customer_id",
        "customer_segment",
        "country",
        "region",
        "product_category",
        "sub_category",
        "sales",
        "quantity",
        "discount",
        "profit",
        "shipping_cost",
    ]
    optional_cols = [c for c in ["market", "order_priority"] if c in df.columns]
    return df[base_cols + optional_cols]


def download_public_global_superstore(dest_path: Path) -> Path:
    """Download the authentic public Kaggle Global Superstore CSV from verified raw mirrors."""
    import httpx

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    last_err: Optional[Exception] = None
    for url in PUBLIC_GLOBAL_SUPERSTORE_URLS:
        try:
            resp = httpx.get(url, follow_redirects=True, timeout=45.0)
            if resp.status_code == 200 and len(resp.content) > 1_000_000:
                dest_path.write_bytes(resp.content)
                return dest_path
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Could not download Global Superstore CSV from mirrors: {last_err}")


def ensure_raw_dataset(
    output_path: Path = RAW_CSV_PATH,
    external_csv: Optional[Path] = None,
    n_rows: int = 15_000,
    force: bool = False,
) -> Path:
    """Ensure the raw Global E-Commerce Sales CSV exists at output_path."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists() and not force and external_csv is None:
        return output_path

    if external_csv is not None:
        df = normalize_external_csv(external_csv)
    else:
        df = generate_global_ecommerce_dataset(n_rows=n_rows)

    df.to_csv(output_path, index=False)
    # Keep provenance separate from the analytical columns and detect manual CSV replacements.
    with output_path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    origin = "sample" if external_csv is None else "import"
    output_path.with_suffix(".source").write_text(f"{origin} {digest}", encoding="ascii")
    return output_path


def main() -> None:
    """CLI entry point to prepare, download, or import the Global E-Commerce Sales dataset."""
    parser = argparse.ArgumentParser(description="Prepare Global E-Commerce Sales dataset (D1).")
    parser.add_argument("--input", type=Path, default=None, help="Optional Kaggle Superstore CSV path.")
    parser.add_argument(
        "--download-real",
        action="store_true",
        help="Download the authentic 51,290-row Kaggle Global Superstore CSV from public mirrors.",
    )
    parser.add_argument("--rows", type=int, default=15_000, help="Row count when generating fallback dataset.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing raw CSV.")
    args = parser.parse_args()

    if args.input and args.download_real:
        parser.error("Choose either --input or --download-real.")
    if RAW_CSV_PATH.exists() and not args.force and (args.input or args.download_real):
        with RAW_CSV_PATH.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        source = RAW_CSV_PATH.with_suffix(".source")
        if not source.exists() or source.read_text().strip() != f"sample {digest}":
            parser.error("A local dataset already exists. Use --force to intentionally replace it.")
    with TemporaryDirectory() as tmp:
        external = args.input
        if args.download_real:
            external = download_public_global_superstore(Path(tmp) / "superstore.csv")
        out = ensure_raw_dataset(external_csv=external, n_rows=args.rows, force=args.force)
    df = pd.read_csv(out, low_memory=False)
    print(f"Prepared raw dataset at {out} ({len(df):,} rows x {len(df.columns)} columns).")


if __name__ == "__main__":
    main()
