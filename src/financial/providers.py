from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any
import hashlib, json
import yaml

from src.schemas.financial import CostAssumptions, MarketAssumptions


class MarketDataProvider(ABC):
    @abstractmethod
    def get_assumptions(self, payload=None) -> MarketAssumptions: ...


class CostDataProvider(ABC):
    @abstractmethod
    def get_assumptions(self, payload=None) -> CostAssumptions: ...


def _hash(model):
    return hashlib.sha256(json.dumps(model.model_dump(mode="json", exclude={"content_hash"}), sort_keys=True).encode()).hexdigest()


class ManualAdminMarketProvider(MarketDataProvider):
    def __init__(self, path="config/financial_assumptions.yaml", assumption_set_id="jersey_city_residential_planning_default"):
        self.path, self.identifier = Path(path), assumption_set_id
    def get_assumptions(self, payload=None):
        data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        item = next(x for x in data.get("market_assumption_sets", []) if x["assumption_set_id"] == self.identifier)
        model = MarketAssumptions.model_validate(item)
        return model.model_copy(update={"content_hash": _hash(model)})


class UserProvidedMarketProvider(MarketDataProvider):
    def get_assumptions(self, payload=None):
        data = dict(payload or {}); data["source_type"] = "User-Provided Assumption"
        model = MarketAssumptions.model_validate(data)
        return model.model_copy(update={"content_hash": _hash(model)})


class HUDPublicDataProvider(MarketDataProvider):
    def get_assumptions(self, payload=None):
        raise RuntimeError("Public benchmark provider requires a registered-source response")


class CensusACSProvider(HUDPublicDataProvider): pass
class OptionalLicensedMarketProvider(HUDPublicDataProvider): pass


class InternalPlanningCostProvider(CostDataProvider):
    def __init__(self, path="config/financial_assumptions.yaml", assumption_set_id="jersey_city_multifamily_planning_default"):
        self.path, self.identifier = Path(path), assumption_set_id
    def get_assumptions(self, payload=None):
        data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        item = next(x for x in data.get("cost_assumption_sets", []) if x["assumption_set_id"] == self.identifier)
        model = CostAssumptions.model_validate(item)
        return model.model_copy(update={"content_hash": _hash(model)})


class UserProvidedCostProvider(CostDataProvider):
    def get_assumptions(self, payload=None):
        data = dict(payload or {}); data["source_type"] = "User-Provided Assumption"
        model = CostAssumptions.model_validate(data)
        return model.model_copy(update={"content_hash": _hash(model)})


class OptionalLicensedCostProvider(CostDataProvider):
    def get_assumptions(self, payload=None): raise RuntimeError("Licensed provider not configured")
class ContractorEstimateProvider(UserProvidedCostProvider): pass
