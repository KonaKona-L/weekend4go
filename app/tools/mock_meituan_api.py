from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from app.tools.schemas import (
    Availability,
    Location,
    POI,
    Restaurant,
    RouteEstimate,
    UserContext,
    to_dict,
)


DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _load_json(filename: str) -> List[Dict[str, Any]]:
    with (DATA_DIR / filename).open("r", encoding="utf-8") as file:
        return json.load(file)


def _minutes(value: str) -> int:
    hour, minute = value.split(":")
    return int(hour) * 60 + int(minute)


def _time_distance_minutes(left: str, right: str) -> int:
    return abs(_minutes(left) - _minutes(right))


def _location_from_dict(data: Dict[str, Any]) -> Location:
    return Location(
        name=data["name"],
        lat=float(data["lat"]),
        lng=float(data["lng"]),
        address=data.get("address", ""),
    )


def _poi_from_dict(data: Dict[str, Any], distance_km: float = 0.0) -> POI:
    return POI(
        id=data["id"],
        name=data["name"],
        category=data["category"],
        location=_location_from_dict(data["location"]),
        tags=list(data["tags"]),
        open_time=data["open_time"],
        close_time=data["close_time"],
        duration_minutes=int(data["duration_minutes"]),
        price_per_person=int(data["price_per_person"]),
        rating=float(data["rating"]),
        stock=int(data["stock"]),
        indoor=bool(data["indoor"]),
        family_score=float(data["family_score"]),
        friend_score=float(data["friend_score"]),
        description=data["description"],
        distance_km=round(distance_km, 2),
    )


def _restaurant_from_dict(data: Dict[str, Any], distance_km: float = 0.0) -> Restaurant:
    return Restaurant(
        id=data["id"],
        name=data["name"],
        cuisine=data["cuisine"],
        location=_location_from_dict(data["location"]),
        tags=list(data["tags"]),
        open_time=data["open_time"],
        close_time=data["close_time"],
        avg_price=int(data["avg_price"]),
        rating=float(data["rating"]),
        available_slots=list(data["available_slots"]),
        queue_minutes_by_slot=dict(data["queue_minutes_by_slot"]),
        low_fat_score=float(data["low_fat_score"]),
        kid_friendly_score=float(data["kid_friendly_score"]),
        social_score=float(data["social_score"]),
        description=data["description"],
        distance_km=round(distance_km, 2),
    )


class MockMeituanAPI:
    """Mock local-life API surface with auditable tool calls."""

    def __init__(self) -> None:
        self.users = _load_json("mock_users.json")
        self.pois = _load_json("mock_pois.json")
        self.restaurants = _load_json("mock_restaurants.json")
        self.tool_trace: List[Dict[str, Any]] = []
        self._idempotent_results: Dict[str, Dict[str, Any]] = {}

    def reset_trace(self) -> None:
        self.tool_trace = []

    def _record(self, tool: str, payload: Dict[str, Any], output: Any, status: str = "ok") -> None:
        self.tool_trace.append(
            {
                "tool": tool,
                "input": payload,
                "output": to_dict(output),
                "status": status,
            }
        )

    @staticmethod
    def distance_km(left: Location, right: Location) -> float:
        radius = 6371.0
        lat1 = math.radians(left.lat)
        lat2 = math.radians(right.lat)
        dlat = math.radians(right.lat - left.lat)
        dlng = math.radians(right.lng - left.lng)
        value = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
        return radius * 2 * math.atan2(math.sqrt(value), math.sqrt(1 - value))

    def get_user_context(self, user_id: str = "user_ming") -> UserContext:
        for user in self.users:
            if user["user_id"] == user_id:
                context = UserContext(
                    user_id=user["user_id"],
                    name=user["name"],
                    home=_location_from_dict(user["home"]),
                    family_members=list(user["family_members"]),
                    friend_group=list(user["friend_group"]),
                    preferences=dict(user["preferences"]),
                )
                self._record("get_user_context", {"user_id": user_id}, context)
                return context
        raise ValueError(f"Unknown user_id: {user_id}")

    def search_pois(
        self,
        center: Location,
        tags: Iterable[str],
        radius_km: float,
        scenario: str,
        start_time: str,
        limit: int = 5,
    ) -> List[POI]:
        tag_set = set(tags)
        matches: List[POI] = []
        for data in self.pois:
            poi_location = _location_from_dict(data["location"])
            distance = self.distance_km(center, poi_location)
            if distance > radius_km:
                continue
            if not tag_set.intersection(data["tags"]):
                continue
            if data["stock"] <= 0:
                continue
            if not (_minutes(data["open_time"]) <= _minutes(start_time) <= _minutes(data["close_time"])):
                continue
            matches.append(_poi_from_dict(data, distance))

        score_name = "family_score" if scenario == "family" else "friend_score"
        matches.sort(
            key=lambda poi: (
                getattr(poi, score_name) * 1.4
                + poi.rating
                - poi.distance_km * 0.35
                + (0.6 if poi.indoor else 0)
            ),
            reverse=True,
        )
        result = matches[:limit]
        self._record(
            "search_pois",
            {
                "center": center.name,
                "tags": list(tags),
                "radius_km": radius_km,
                "scenario": scenario,
                "start_time": start_time,
                "limit": limit,
            },
            result,
        )
        return result

    def search_restaurants(
        self,
        center: Location,
        tags: Iterable[str],
        radius_km: float,
        participants: int,
        scenario: str,
        limit: int = 5,
    ) -> List[Restaurant]:
        tag_set = set(tags)
        matches: List[Restaurant] = []
        for data in self.restaurants:
            restaurant_location = _location_from_dict(data["location"])
            distance = self.distance_km(center, restaurant_location)
            if distance > radius_km:
                continue
            if not tag_set.intersection(data["tags"]):
                continue
            matches.append(_restaurant_from_dict(data, distance))

        def score(restaurant: Restaurant) -> float:
            scenario_score = (
                restaurant.low_fat_score + restaurant.kid_friendly_score
                if scenario == "family"
                else restaurant.social_score * 1.5
            )
            return restaurant.rating + scenario_score - restaurant.distance_km * 0.3

        matches.sort(key=score, reverse=True)
        result = matches[:limit]
        self._record(
            "search_restaurants",
            {
                "center": center.name,
                "tags": list(tags),
                "radius_km": radius_km,
                "participants": participants,
                "scenario": scenario,
                "limit": limit,
            },
            result,
        )
        return result

    def check_availability(self, restaurant: Restaurant, participants: int, visit_time: str) -> Availability:
        nearest_slot: Optional[str] = None
        if restaurant.available_slots:
            desired_minutes = _minutes(visit_time)
            future_slots = [slot for slot in restaurant.available_slots if _minutes(slot) >= desired_minutes]
            slot_pool = future_slots or restaurant.available_slots
            nearest_slot = min(slot_pool, key=lambda slot: _time_distance_minutes(slot, visit_time))

        has_table = (
            nearest_slot is not None
            and _minutes(nearest_slot) >= _minutes(visit_time)
            and _time_distance_minutes(nearest_slot, visit_time) <= 30
        )
        wait_slot = nearest_slot if has_table and nearest_slot is not None else visit_time
        wait_minutes = restaurant.queue_minutes_by_slot.get(wait_slot)
        if wait_minutes is None:
            wait_minutes = 45

        message = (
            f"{restaurant.name} {nearest_slot} 可订，预计等位 {wait_minutes} 分钟"
            if has_table
            else f"{restaurant.name} 暂无接近 {visit_time} 的空位，预计排队 {wait_minutes} 分钟"
        )
        result = Availability(
            merchant_id=restaurant.id,
            merchant_name=restaurant.name,
            visit_time=nearest_slot if has_table and nearest_slot is not None else visit_time,
            has_table=has_table,
            wait_minutes=wait_minutes,
            reservation_required=has_table,
            message=message,
        )
        self._record(
            "check_availability",
            {
                "restaurant_id": restaurant.id,
                "participants": participants,
                "visit_time": visit_time,
            },
            result,
        )
        return result

    def estimate_route(self, origin: Location, destination: Location, mode: str = "taxi") -> RouteEstimate:
        distance = self.distance_km(origin, destination)
        speed_kmh = 22 if mode == "taxi" else 5
        duration = max(5, int(math.ceil(distance / speed_kmh * 60 + 4)))
        result = RouteEstimate(
            origin=origin.name,
            destination=destination.name,
            distance_km=round(distance, 2),
            duration_minutes=duration,
            mode=mode,
            summary=f"{origin.name}到{destination.name}约{distance:.1f}公里，{mode}约{duration}分钟",
        )
        self._record(
            "estimate_route",
            {"origin": origin.name, "destination": destination.name, "mode": mode},
            result,
        )
        return result

    def create_reservation(
        self,
        restaurant: Restaurant,
        visit_time: str,
        participants: int,
        idempotency_key: str,
    ) -> Dict[str, Any]:
        key = f"reservation:{idempotency_key}:{restaurant.id}:{visit_time}"
        if key not in self._idempotent_results:
            reference = hashlib.sha1(key.encode("utf-8")).hexdigest()[:10].upper()
            self._idempotent_results[key] = {
                "reservation_id": f"RSV-{reference}",
                "status": "confirmed",
                "merchant": restaurant.name,
                "visit_time": visit_time,
                "participants": participants,
            }
        result = self._idempotent_results[key]
        self._record("create_reservation", {"restaurant_id": restaurant.id, "visit_time": visit_time}, result)
        return result

    def create_order(
        self,
        item_name: str,
        quantity: int,
        total_amount: int,
        idempotency_key: str,
    ) -> Dict[str, Any]:
        key = f"order:{idempotency_key}:{item_name}:{quantity}:{total_amount}"
        if key not in self._idempotent_results:
            reference = hashlib.sha1(key.encode("utf-8")).hexdigest()[:10].upper()
            self._idempotent_results[key] = {
                "order_id": f"ORD-{reference}",
                "status": "paid_mock",
                "item_name": item_name,
                "quantity": quantity,
                "total_amount": total_amount,
            }
        result = self._idempotent_results[key]
        self._record("create_order", {"item_name": item_name, "quantity": quantity}, result)
        return result

    def queue_ticket(self, restaurant: Restaurant, participants: int, idempotency_key: str) -> Dict[str, Any]:
        key = f"queue:{idempotency_key}:{restaurant.id}:{participants}"
        if key not in self._idempotent_results:
            reference = hashlib.sha1(key.encode("utf-8")).hexdigest()[:6].upper()
            self._idempotent_results[key] = {
                "queue_no": f"A{reference}",
                "status": "queued",
                "merchant": restaurant.name,
                "estimated_wait_minutes": min(45, max(10, restaurant.queue_minutes_by_slot.get("18:00", 25))),
            }
        result = self._idempotent_results[key]
        self._record("queue_ticket", {"restaurant_id": restaurant.id, "participants": participants}, result)
        return result

    def order_delivery_to_place(
        self,
        item_name: str,
        destination: Location,
        arrive_time: str,
        idempotency_key: str,
    ) -> Dict[str, Any]:
        key = f"delivery:{idempotency_key}:{item_name}:{destination.name}:{arrive_time}"
        if key not in self._idempotent_results:
            reference = hashlib.sha1(key.encode("utf-8")).hexdigest()[:10].upper()
            self._idempotent_results[key] = {
                "delivery_id": f"DLV-{reference}",
                "status": "scheduled_mock",
                "item_name": item_name,
                "destination": destination.name,
                "arrive_time": arrive_time,
            }
        result = self._idempotent_results[key]
        self._record(
            "order_delivery_to_place",
            {"item_name": item_name, "destination": destination.name, "arrive_time": arrive_time},
            result,
        )
        return result

    def send_plan_message(self, recipient: str, content: str, idempotency_key: str) -> Dict[str, Any]:
        key = f"message:{idempotency_key}:{recipient}"
        if key not in self._idempotent_results:
            reference = hashlib.sha1(key.encode("utf-8")).hexdigest()[:10].upper()
            self._idempotent_results[key] = {
                "message_id": f"MSG-{reference}",
                "status": "sent_mock",
                "recipient": recipient,
                "preview": content[:80],
            }
        result = self._idempotent_results[key]
        self._record("send_plan_message", {"recipient": recipient, "content": content}, result)
        return result
