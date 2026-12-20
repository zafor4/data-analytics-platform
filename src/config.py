"""Application configuration, constants, dataset metadata, and visual theme settings.

Centralizes file paths, environment-driven LLM settings, dataset column semantics,
and the unified Plotly color palette used across all dashboard visualizations.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

from dotenv import load_dotenv

# Resolve project root reliably regardless of working directory
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DATA_DIR: Path = DATA_DIR / "raw"
PROCESSED_DATA_DIR: Path = DATA_DIR / "processed"
EXPORTS_DIR: Path = PROJECT_ROOT / "exports"

RAW_CSV_PATH: Path = RAW_DATA_DIR / "global_ecommerce_sales.csv"
PROCESSED_PARQUET_PATH: Path = PROCESSED_DATA_DIR / "global_ecommerce_sales.parquet"

# Load environment variables from .env if present
load_dotenv(PROJECT_ROOT / ".env")

# Lazy-loading threshold defined by Task A4
LAZY_LOADING_ROW_THRESHOLD: int = 1_000_000

# Unified editorial visual design system (Task C2: consistent colour scheme across all charts)
THEME_COLORS: Dict[str, str] = {
    "primary": "#18181B",       # Rich Charcoal Ink
    "secondary": "#0F766E",     # Deep Teal
    "accent": "#15803D",        # Editorial Pine Green
    "warning": "#B45309",       # Warm Ochre
    "danger": "#B91C1C",        # Muted Crimson
    "purple": "#4338CA",        # Deep Indigo
    "neutral": "#71717A",       # Warm Zinc
    "bg_card": "#FBFBF9",       # Alabaster Surface
    "text_dark": "#18181B",     # Primary Ink
}

CHART_PALETTE: List[str] = [
    "#0F766E",  # Deep Teal
    "#18181B",  # Charcoal Ink
    "#C2410C",  # Terracotta
    "#4338CA",  # Slate Indigo
    "#B45309",  # Warm Ochre
    "#15803D",  # Pine Green
    "#6D28D9",  # Muted Plum
    "#64748B",  # Cool Slate
]

# Business context & semantic descriptions injected into LLM system prompts (Task B1)
DATASET_NAME: str = "Global E-Commerce Sales — Kaggle Global Superstore (D1)"
DATASET_BUSINESS_CONTEXT: str = (
    "Real-world Kaggle Global Superstore transactional e-commerce dataset (51,290 orders, "
    "2011–2014) spanning 147 countries, 7 global markets, 13 regions, 3 product categories, "
    "17 sub-categories, 3 customer segments, and 4 shipping modes. Financial metrics include "
    "Sales (gross revenue in USD), Quantity (units ordered), Discount (fractional rate 0.0–0.85), "
    "Profit (net profit/loss in USD), Shipping Cost (USD), and derived Profit Margin (%)."
)

COLUMN_DESCRIPTIONS: Dict[str, str] = {
    "order_id": "Unique transaction order identifier (string).",
    "order_date": "Date the customer placed the order (datetime, YYYY-MM-DD).",
    "ship_date": "Date the order was shipped (datetime, YYYY-MM-DD).",
    "ship_mode": "Shipping tier: Standard Class, Second Class, First Class, or Same Day.",
    "customer_id": "Anonymized unique customer identifier (PII customer names removed).",
    "customer_segment": "Customer segment: Consumer, Corporate, or Home Office.",
    "country": "Country where the order was delivered (147 countries for choropleth mapping).",
    "market": "Top-level global market (US, APAC, EU, LATAM, Africa, EMEA, Canada).",
    "region": "Geographic sales region (13 regions such as Central, South, Oceania, EMEA, Africa, North Asia).",
    "product_category": "Top-level product category: Technology, Furniture, or Office Supplies.",
    "sub_category": "Granular product sub-category (17 sub-categories: Phones, Chairs, Binders, Storage, Tables, etc.).",
    "sales": "Gross order line revenue in USD (float).",
    "quantity": "Number of product units purchased in the order line (integer).",
    "discount": "Fractional discount applied to the order line, from 0.0 (0%) to 0.85 (85%).",
    "profit": "Net profit or loss in USD for the order line (can be negative on heavily discounted items).",
    "shipping_cost": "Logistics and shipping cost in USD (float).",
    "order_priority": "Fulfillment priority tier: Low, Medium, High, or Critical.",
    "postal_code": "Postal/ZIP code (imputed with 'Not Provided' for international addresses lacking ZIP codes).",
    "order_year": "Calendar year extracted from order_date (integer, 2011–2014).",
    "order_month": "Year-Month string extracted from order_date (YYYY-MM).",
    "profit_margin_pct": "Computed percentage (profit / sales * 100), clipped safely when sales == 0.",
    "delivery_days": "Number of days elapsed between order_date and ship_date (integer).",
    "is_outlier": "Boolean flag marking rows with IQR outliers in sales, profit, or discount.",
}

# Synonym map used in Task B1 prompt engineering to resolve informal user vocabulary
SYNONYM_MAPPING: Dict[str, str] = {
    "revenue": "sales",
    "turnover": "sales",
    "income": "sales",
    "gross sales": "sales",
    "top line": "sales",
    "earnings": "profit",
    "net income": "profit",
    "bottom line": "profit",
    "loss": "profit",
    "margin": "profit_margin_pct",
    "profitability": "profit_margin_pct",
    "units": "quantity",
    "volume": "quantity",
    "items sold": "quantity",
    "promo": "discount",
    "markdown": "discount",
    "rebate": "discount",
    "nation": "country",
    "location": "country",
    "territory": "region",
    "market": "region",
    "area": "region",
    "category": "product_category",
    "categories": "product_category",
    "department": "product_category",
    "departments": "product_category",
    "product line": "product_category",
    "product lines": "product_category",
    "product type": "sub_category",
    "product types": "sub_category",
    "subcategory": "sub_category",
    "subcategories": "sub_category",
    "segment": "customer_segment",
    "segments": "customer_segment",
    "client type": "customer_segment",
    "client types": "customer_segment",
    "buyer type": "customer_segment",
    "delivery mode": "ship_mode",
    "shipping method": "ship_mode",
    "shipping methods": "ship_mode",
    "shipping speed": "ship_mode",
    "freight": "shipping_cost",
    "date": "order_date",
    "year": "order_year",
    "yearly": "order_year",
    "annual": "order_year",
    "month": "order_month",
    "monthly": "order_month",
    "lead time": "delivery_days",
    "countries": "country",
    "nations": "country",
    "territories": "region",
    "markets": "region",
    "areas": "region",
}


@dataclass
class LLMConfig:
    """Runtime configuration for the provider-agnostic LLM client."""

    provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "openai").strip().lower())
    api_key: str = ""
    model: str = ""
    base_url: str = ""
    timeout_seconds: float = field(default_factory=lambda: float(os.getenv("LLM_TIMEOUT_SECONDS", "45")))
    max_tokens: int = field(default_factory=lambda: int(os.getenv("LLM_MAX_TOKENS", "1400")))
    temperature: float = field(default_factory=lambda: float(os.getenv("LLM_TEMPERATURE", "0.1")))

    def __post_init__(self) -> None:
        """Populate provider-specific defaults from environment variables when omitted."""
        if self.provider == "openai":
            self.api_key = self.api_key or os.getenv("OPENAI_API_KEY", "")
            self.model = self.model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
            self.base_url = self.base_url or "https://api.openai.com/v1"
        elif self.provider == "anthropic":
            self.api_key = self.api_key or os.getenv("ANTHROPIC_API_KEY", "")
            self.model = self.model or os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest")
            self.base_url = self.base_url or "https://api.anthropic.com/v1"
        elif self.provider == "openai_compatible":
            self.api_key = self.api_key or os.getenv("OPENAI_COMPAT_API_KEY", "")
            self.model = self.model or os.getenv("OPENAI_COMPAT_MODEL", "llama-3.3-70b-versatile")
            self.base_url = self.base_url or os.getenv(
                "OPENAI_COMPAT_BASE_URL", "https://api.groq.com/openai/v1"
            )
        elif self.provider == "ollama":
            self.api_key = self.api_key or "ollama"
            self.model = self.model or os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
            self.base_url = self.base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

    @property
    def is_configured(self) -> bool:
        """Return True if the selected provider has enough credentials to make live calls."""
        if self.provider == "ollama":
            return bool(self.base_url and self.model)
        return bool(
            self.api_key
            and not self.api_key.startswith("your-")
            and self.model
            and self.base_url
        )
