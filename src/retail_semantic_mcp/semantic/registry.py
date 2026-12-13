"""Parses dbt Semantic Layer YAML specs and dbt manifest.json for governed metric metadata."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

REF_PATTERN = re.compile(r"ref\(['\"]([^'\"]+)['\"]\)")


@dataclass(frozen=True)
class MeasureDefinition:
    name: str
    agg: str
    expr: str


@dataclass(frozen=True)
class DimensionDefinition:
    name: str
    dim_type: str
    time_granularity: str | None = None


@dataclass(frozen=True)
class SemanticModelDefinition:
    name: str
    description: str
    dbt_model: str
    agg_time_dimension: str
    dimensions: dict[str, DimensionDefinition] = field(default_factory=dict)
    measures: dict[str, MeasureDefinition] = field(default_factory=dict)


@dataclass(frozen=True)
class MetricDefinition:
    name: str
    label: str
    description: str
    metric_type: str  # "simple" | "ratio"
    semantic_model: str
    measure: str | None = None
    numerator: str | None = None
    denominator: str | None = None
    owner: str = "Analytics Engineering"
    unit: str = "number"
    caveat: str | None = None
    semi_additive: bool = False

    def to_public_dict(self, allowed_dimensions: list[str]) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "description": self.description,
            "type": self.metric_type,
            "semantic_model": self.semantic_model,
            "owner": self.owner,
            "unit": self.unit,
            "semi_additive": self.semi_additive,
            "caveat": self.caveat,
            "allowed_dimensions": allowed_dimensions,
        }


class SemanticRegistry:
    """In-memory catalog loaded from dbt semantic YAML files and dbt manifest.json."""

    def __init__(self, dbt_project_dir: Path) -> None:
        self.dbt_project_dir = dbt_project_dir
        self.semantic_models: dict[str, SemanticModelDefinition] = {}
        self.metrics: dict[str, MetricDefinition] = {}
        self._manifest: dict[str, Any] | None = None
        self.reload()

    def reload(self) -> None:
        """Load semantic models, metrics, and optional dbt manifest.json."""
        self.semantic_models.clear()
        self.metrics.clear()
        semantic_dir = self.dbt_project_dir / "models" / "semantic"

        models_file = semantic_dir / "_semantic_models.yml"
        if models_file.exists():
            raw = yaml.safe_load(models_file.read_text(encoding="utf-8")) or {}
            for sm in raw.get("semantic_models", []):
                model_ref = str(sm.get("model", ""))
                match = REF_PATTERN.search(model_ref)
                dbt_model = match.group(1) if match else model_ref
                dims: dict[str, DimensionDefinition] = {}
                for d in sm.get("dimensions", []):
                    gran = (d.get("type_params") or {}).get("time_granularity")
                    dims[d["name"]] = DimensionDefinition(
                        name=d["name"],
                        dim_type=d.get("type", "categorical"),
                        time_granularity=gran,
                    )
                measures: dict[str, MeasureDefinition] = {}
                for m in sm.get("measures", []):
                    measures[m["name"]] = MeasureDefinition(
                        name=m["name"],
                        agg=m["agg"],
                        expr=str(m.get("expr", m["name"])),
                    )
                self.semantic_models[sm["name"]] = SemanticModelDefinition(
                    name=sm["name"],
                    description=sm.get("description", "").strip(),
                    dbt_model=dbt_model,
                    agg_time_dimension=(sm.get("defaults") or {}).get(
                        "agg_time_dimension", "order_date"
                    ),
                    dimensions=dims,
                    measures=measures,
                )

        metrics_file = semantic_dir / "_metrics.yml"
        if metrics_file.exists():
            raw = yaml.safe_load(metrics_file.read_text(encoding="utf-8")) or {}
            for m in raw.get("metrics", []):
                tp = m.get("type_params") or {}
                meta = m.get("meta") or {}
                self.metrics[m["name"]] = MetricDefinition(
                    name=m["name"],
                    label=m.get("label", m["name"]),
                    description=m.get("description", "").strip(),
                    metric_type=m.get("type", "simple"),
                    semantic_model=meta.get("semantic_model", "order_items_economics"),
                    measure=tp.get("measure"),
                    numerator=tp.get("numerator"),
                    denominator=tp.get("denominator"),
                    owner=meta.get("owner", "Analytics Engineering"),
                    unit=meta.get("unit", "number"),
                    caveat=meta.get("caveat"),
                    semi_additive=bool(meta.get("semi_additive", False)),
                )

        manifest_path = self.dbt_project_dir / "target" / "manifest.json"
        if manifest_path.exists():
            self._manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        else:
            self._manifest = None

    def get_metric(self, metric_name: str) -> MetricDefinition:
        if metric_name not in self.metrics:
            available = ", ".join(sorted(self.metrics))
            raise KeyError(f"Unknown metric '{metric_name}'. Available metrics: {available}")
        return self.metrics[metric_name]

    def get_semantic_model(self, model_name: str) -> SemanticModelDefinition:
        if model_name not in self.semantic_models:
            raise KeyError(f"Unknown semantic model '{model_name}'.")
        return self.semantic_models[model_name]

    def list_metrics(self) -> list[dict[str, Any]]:
        result = []
        for metric in self.metrics.values():
            sm = self.semantic_models[metric.semantic_model]
            result.append(metric.to_public_dict(sorted(sm.dimensions.keys())))
        return result

    def get_lineage(self, metric_name: str) -> dict[str, Any]:
        """Trace upstream dbt DAG lineage for a metric using dbt manifest.json."""
        metric = self.get_metric(metric_name)
        sm = self.get_semantic_model(metric.semantic_model)
        backing_model = sm.dbt_model

        if self._manifest is None:
            return {
                "metric": metric.name,
                "semantic_model": sm.name,
                "backing_dbt_model": backing_model,
                "manifest_loaded": False,
                "upstream_nodes": [],
            }

        nodes = self._manifest.get("nodes", {})
        target_uid = None
        for uid, node in nodes.items():
            if node.get("resource_type") == "model" and node.get("name") == backing_model:
                target_uid = uid
                break

        if not target_uid:
            return {
                "metric": metric.name,
                "semantic_model": sm.name,
                "backing_dbt_model": backing_model,
                "manifest_loaded": True,
                "upstream_nodes": [],
            }

        visited: list[dict[str, Any]] = []
        seen: set[str] = set()

        def walk(uid: str, depth: int) -> None:
            if uid in seen:
                return
            seen.add(uid)
            node = nodes.get(uid) or self._manifest.get("sources", {}).get(uid)
            if not node:
                return
            visited.append(
                {
                    "unique_id": uid,
                    "name": node.get("name"),
                    "resource_type": node.get("resource_type"),
                    "schema": node.get("schema"),
                    "materialized": (node.get("config") or {}).get("materialized"),
                    "contract_enforced": bool(
                        ((node.get("config") or {}).get("contract") or {}).get("enforced", False)
                    ),
                    "depth": depth,
                }
            )
            for parent_uid in (node.get("depends_on") or {}).get("nodes", []):
                walk(parent_uid, depth + 1)

        walk(target_uid, 0)
        return {
            "metric": metric.name,
            "label": metric.label,
            "owner": metric.owner,
            "semantic_model": sm.name,
            "backing_dbt_model": backing_model,
            "manifest_loaded": True,
            "upstream_nodes": visited,
        }

    def get_governance_health(self) -> dict[str, Any]:
        """Return dbt manifest & run_results governance summary."""
        run_results_path = self.dbt_project_dir / "target" / "run_results.json"
        run_summary: dict[str, Any] = {"run_results_available": False}
        if run_results_path.exists():
            data = json.loads(run_results_path.read_text(encoding="utf-8"))
            results = data.get("results", [])
            statuses: dict[str, int] = {}
            for r in results:
                st = r.get("status", "unknown")
                statuses[st] = statuses.get(st, 0) + 1
            run_summary = {
                "run_results_available": True,
                "generated_at": (data.get("metadata") or {}).get("generated_at"),
                "dbt_version": (data.get("metadata") or {}).get("dbt_version"),
                "total_nodes_executed": len(results),
                "status_counts": statuses,
            }

        return {
            "semantic_models_count": len(self.semantic_models),
            "governed_metrics_count": len(self.metrics),
            "manifest_loaded": self._manifest is not None,
            "dbt_last_run": run_summary,
        }
