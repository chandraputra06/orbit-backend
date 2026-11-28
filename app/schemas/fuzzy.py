from typing import Literal
from pydantic import BaseModel, Field


class FCMOptions(BaseModel):
    c: int = Field(4, ge=2, le=8)
    m: float = Field(2., gt=1, le=10, allow_inf_nan=False)
    seed: int = Field(42, ge=0)


class RunOptions(BaseModel):
    fcm: FCMOptions = Field(default_factory=FCMOptions)
    mf_clusters: Literal[3] = 3


class PredictionInput(BaseModel):
    recency: int = Field(ge=0)
    frequency: int = Field(ge=1)
    monetary: float = Field(ge=0, allow_inf_nan=False)


class ActiveRule(BaseModel):
    id: int
    recency: str
    frequency: str
    monetary: str
    level: str
    activation: float


class Explanation(BaseModel):
    input_memberships: dict[str, dict[str, float]]
    active_rules: list[ActiveRule]
    cluster_memberships: dict[str, float]


class PredictionResult(PredictionInput):
    fcm_label: int
    membership: list[float]
    segment: str
    segment_degree: float
    loyalty_score: float
    level: str
    dominant_rule: int
    activation: float
    recommended_action: str
    explanation: Explanation


class FittedCustomer(PredictionResult):
    customer_id: str


class PendingCustomer(PredictionInput):
    customer_id: str
    segment: None
    note: str


class FittedConfig(RunOptions):
    levels: list[str]
    cutpoints: list[float]


class MembershipFunctions(BaseModel):
    features: list[str]
    terms: list[str]
    peaks: dict[str, list[float]]
    mf_centers: list[list[float]]
    config: FittedConfig
    curves: dict[str, list[dict[str, float]]]
