from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from typing import Any, Dict, List, Optional


@dataclass
class Location:
    name: str
    lat: float
    lng: float
    address: str = ""


@dataclass
class UserContext:
    user_id: str
    name: str
    home: Location
    family_members: List[Dict[str, Any]]
    friend_group: List[Dict[str, Any]]
    preferences: Dict[str, Any]


@dataclass
class POI:
    id: str
    name: str
    category: str
    location: Location
    tags: List[str]
    open_time: str
    close_time: str
    duration_minutes: int
    price_per_person: int
    rating: float
    stock: int
    indoor: bool
    family_score: float
    friend_score: float
    description: str
    distance_km: float = 0.0


@dataclass
class Restaurant:
    id: str
    name: str
    cuisine: str
    location: Location
    tags: List[str]
    open_time: str
    close_time: str
    avg_price: int
    rating: float
    available_slots: List[str]
    queue_minutes_by_slot: Dict[str, int]
    low_fat_score: float
    kid_friendly_score: float
    social_score: float
    description: str
    distance_km: float = 0.0


@dataclass
class RouteEstimate:
    origin: str
    destination: str
    distance_km: float
    duration_minutes: int
    mode: str
    summary: str


@dataclass
class Availability:
    merchant_id: str
    merchant_name: str
    visit_time: str
    has_table: bool
    wait_minutes: int
    reservation_required: bool
    message: str


@dataclass
class PlanConstraints:
    scenario: str
    participants: int
    start_time: str
    duration_hours: int
    max_distance_km: float
    budget_per_person: int
    child_age: Optional[int]
    has_weight_loss: bool
    activity_tags: List[str]
    restaurant_tags: List[str]


@dataclass
class PlanStep:
    kind: str
    title: str
    place_id: str
    place_name: str
    start_time: str
    end_time: str
    cost: int
    description: str
    route_from_previous: Optional[RouteEstimate] = None
    actions: List[str] = field(default_factory=list)


@dataclass
class Itinerary:
    plan_id: str
    scenario: str
    title: str
    start_time: str
    end_time: str
    total_cost: int
    budget_note: str
    constraints: PlanConstraints
    steps: List[PlanStep]
    warnings: List[str]
    backup_plan: str
    share_message: str
    tool_trace: List[Dict[str, Any]]


@dataclass
class ExecutionAction:
    tool: str
    status: str
    reference_id: str
    summary: str


@dataclass
class ExecutionResult:
    plan_id: str
    idempotency_key: str
    actions: List[ExecutionAction]
    share_message: str
    tool_trace: List[Dict[str, Any]]


def to_dict(value: Any) -> Any:
    if is_dataclass(value):
        return {key: to_dict(item) for key, item in asdict(value).items()}
    if isinstance(value, list):
        return [to_dict(item) for item in value]
    if isinstance(value, dict):
        return {key: to_dict(item) for key, item in value.items()}
    return value

