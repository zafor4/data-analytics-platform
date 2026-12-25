"""Optional integration check against a Superstore CSV without replacing workspace data."""
import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.prepare_dataset import download_public_global_superstore, ensure_raw_dataset
from server import create_app
from src.data.loader import build_data_backend


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path)
    source.add_argument("--download-real", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        csv = download_public_global_superstore(root / "original.csv") if args.download_real else args.input
        raw = ensure_raw_dataset(root / "sales.csv", external_csv=csv)
        backend = build_data_backend(raw, root / "clean.parquet")
        try:
            with create_app(backend).test_client() as client:
                info = client.get("/api/bootstrap").get_json()
                assert "Customer Name" not in backend.df.columns
                overview = client.post("/api/overview", json={}).get_json()
                assert overview["kpis"]["orders"] == backend.df.order_id.nunique()
                assert overview["kpis"]["total_sales"] == round(float(backend.df.sales.sum()), 2)
                print(f"Raw rows {backend.raw_quality.row_count}, cleaned rows {info['total_rows']}, "
                      f"orders {overview['kpis']['orders']}, countries {overview['kpis']['countries']}")
                markets = info["filter_options"]["markets"]
                if markets:
                    response = client.post("/api/overview", json={"filters": {"markets": markets[:1]}})
                    assert response.get_json()["row_count"] == int((backend.df.market == markets[0]).sum())
                for chart in ("dual_axis", "choropleth", "heatmap", "distribution", "hierarchy",
                              "animated", "regression", "bar_drilldown"):
                    response = client.post("/api/charts/" + chart, json={})
                    assert response.status_code == 200 and response.get_json()["figure"]["data"], chart
                print("Overview and all eight chart families passed.")
        finally:
            backend.close()


if __name__ == "__main__":
    main()
