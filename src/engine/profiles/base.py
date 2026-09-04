from abc import ABC, abstractmethod
from typing import Dict, Any
from src.engine.contracts.valuation_inputs import ValuationInput
from src.engine.contracts.valuation_results import ValuationResultUnion

class BaseValuationProfile(ABC):
    @abstractmethod
    def execute(self, val_input: ValuationInput, rules: Dict[str, Any]) -> ValuationResultUnion:
        """Executes deterministic valuation for the profile."""
        pass
