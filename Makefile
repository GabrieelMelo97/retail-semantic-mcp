.PHONY: setup data dbt run test lint infra-validate serve clean

setup:
	uv sync --python 3.11 --extra dev

data:
	mkdir -p data/warehouse
	uv run retail-mcp generate-data --seed 42 --days 180

dbt:
	cd dbt_project && uv run dbt build --profiles-dir .

run: data dbt
	uv run retail-mcp report --output docs/assets/executive_summary.md

test:
	uv run pytest

lint:
	uv run ruff check src tests
	uv run sqlfluff lint dbt_project/models/staging dbt_project/models/intermediate dbt_project/models/marts

infra-validate:
	terraform fmt -check -recursive infra/terraform
	cd infra/terraform/environments/dev && terraform init -backend=false && terraform validate

serve:
	uv run retail-mcp serve --transport stdio

clean:
	rm -rf data/raw/*.parquet data/warehouse/*.duckdb dbt_project/target dbt_project/logs .pytest_cache .ruff_cache
