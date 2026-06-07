from __future__ import annotations

import hashlib
import re
from typing import List, Optional, Tuple

from app.tools.mock_meituan_api import MockMeituanAPI
from app.tools.schemas import (
    Availability,
    ExecutionAction,
    ExecutionResult,
    Itinerary,
    PlanConstraints,
    PlanStep,
    POI,
    Restaurant,
    RouteEstimate,
    UserContext,
)


def _minutes(value: str) -> int:
    hour, minute = value.split(":")
    return int(hour) * 60 + int(minute)


def _clock(minutes: int) -> str:
    minutes = minutes % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _add_minutes(value: str, minutes: int) -> str:
    return _clock(_minutes(value) + minutes)


def _round_up_to_half_hour(value: str) -> str:
    minutes = _minutes(value)
    remainder = minutes % 30
    if remainder:
        minutes += 30 - remainder
    return _clock(minutes)


class LocalActivityAgent:
    """Deterministic graph-style agent for short local activity planning."""

    def __init__(self, api: Optional[MockMeituanAPI] = None) -> None:
        self.api = api or MockMeituanAPI()

    def plan(self, message: str, user_id: str = "user_ming") -> Itinerary:
        self.api.reset_trace()
        context = self.api.get_user_context(user_id)
        constraints = self._extract_constraints(message, context)
        primary, extra, restaurant, availability, routes = self._select_candidates(context, constraints)
        itinerary = self._build_itinerary(context, constraints, primary, extra, restaurant, availability, routes)
        validated = self._validate_and_repair(context, itinerary, restaurant, availability)
        validated.tool_trace = list(self.api.tool_trace)
        return validated

    def execute(self, itinerary: Itinerary, recipient: Optional[str] = None) -> ExecutionResult:
        idempotency_key = hashlib.sha1(
            f"{itinerary.plan_id}:{itinerary.share_message}".encode("utf-8")
        ).hexdigest()[:16]
        actions: List[ExecutionAction] = []

        activity_steps = [step for step in itinerary.steps if step.kind in {"activity", "extra"} and "下单门票" in step.actions]
        for step in activity_steps:
            quantity = itinerary.constraints.participants
            order = self.api.create_order(step.place_name, quantity, step.cost, idempotency_key)
            actions.append(
                ExecutionAction(
                    tool="create_order",
                    status=order["status"],
                    reference_id=order["order_id"],
                    summary=f"已为{step.place_name}购买 {quantity} 张 mock 门票",
                )
            )

        dinner_step = next((step for step in itinerary.steps if step.kind == "dinner"), None)
        restaurant = self._restaurant_by_id(dinner_step.place_id) if dinner_step else None
        if dinner_step and restaurant:
            needs_queue = any(action == "取号" for action in dinner_step.actions)
            if needs_queue:
                ticket = self.api.queue_ticket(restaurant, itinerary.constraints.participants, idempotency_key)
                actions.append(
                    ExecutionAction(
                        tool="queue_ticket",
                        status=ticket["status"],
                        reference_id=ticket["queue_no"],
                        summary=f"已为{restaurant.name}取号，预计等待 {ticket['estimated_wait_minutes']} 分钟",
                    )
                )
            else:
                reservation = self.api.create_reservation(
                    restaurant,
                    dinner_step.start_time,
                    itinerary.constraints.participants,
                    idempotency_key,
                )
                actions.append(
                    ExecutionAction(
                        tool="create_reservation",
                        status=reservation["status"],
                        reference_id=reservation["reservation_id"],
                        summary=f"已预订{restaurant.name} {dinner_step.start_time}，{itinerary.constraints.participants} 人",
                    )
                )

            add_on = "低糖水果盒" if itinerary.scenario == "family" else "四人饮品券"
            delivery = self.api.order_delivery_to_place(
                add_on,
                restaurant.location,
                _add_minutes(dinner_step.start_time, 20),
                idempotency_key,
            )
            actions.append(
                ExecutionAction(
                    tool="order_delivery_to_place",
                    status=delivery["status"],
                    reference_id=delivery["delivery_id"],
                    summary=f"已安排{add_on}在{delivery['arrive_time']}送到{restaurant.name}",
                )
            )

        recipient_name = recipient or ("老婆" if itinerary.scenario == "family" else "小张")
        message = self.api.send_plan_message(recipient_name, itinerary.share_message, idempotency_key)
        actions.append(
            ExecutionAction(
                tool="send_plan_message",
                status=message["status"],
                reference_id=message["message_id"],
                summary=f"已把计划发送给{recipient_name}",
            )
        )

        return ExecutionResult(
            plan_id=itinerary.plan_id,
            idempotency_key=idempotency_key,
            actions=actions,
            share_message=itinerary.share_message,
            tool_trace=list(self.api.tool_trace),
        )

    def _extract_constraints(self, message: str, context: UserContext) -> PlanConstraints:
        scenario = "family" if any(word in message for word in ["老婆", "孩子", "娃", "亲子", "家庭"]) else "friends"
        has_weight_loss = any(word in message for word in ["减肥", "低脂", "轻食", "少油", "控卡"])
        if scenario == "family":
            child_age = self._extract_child_age(message, context)
            participants = 1 + len(context.family_members)
            activity_tags = ["亲子", "儿童", "室内", "科普"]
            restaurant_tags = ["低脂", "少油", "儿童友好", "亲子"]
        else:
            child_age = None
            participants = self._extract_people_count(message) or len(context.friend_group) or 4
            activity_tags = ["朋友", "展览", "桌游", "citywalk", "拍照", "社交"]
            restaurant_tags = ["朋友", "聚会", "多人", "拍照"]

        max_distance = float(context.preferences.get("max_distance_km", 8))
        if any(word in message for word in ["别太远", "附近", "近一点"]):
            max_distance = min(max_distance, 7.0)
        budget = int(context.preferences.get("budget_per_person", 220))
        start_time = self._extract_start_time(message) or str(context.preferences.get("default_start_time", "14:00"))

        return PlanConstraints(
            scenario=scenario,
            participants=participants,
            start_time=start_time,
            duration_hours=5,
            max_distance_km=max_distance,
            budget_per_person=budget,
            child_age=child_age,
            has_weight_loss=has_weight_loss,
            activity_tags=activity_tags,
            restaurant_tags=restaurant_tags,
        )

    @staticmethod
    def _extract_people_count(message: str) -> Optional[int]:
        match = re.search(r"(\d+)\s*个?人", message)
        if match:
            return int(match.group(1))
        if "4人" in message or "四个人" in message:
            return 4
        return None

    @staticmethod
    def _extract_child_age(message: str, context: UserContext) -> Optional[int]:
        match = re.search(r"孩子\s*(\d+)\s*岁", message)
        if match:
            return int(match.group(1))
        for member in context.family_members:
            if member.get("relation") == "child":
                return int(member.get("age", 0))
        return None

    @staticmethod
    def _extract_start_time(message: str) -> Optional[str]:
        match = re.search(r"(下午|中午|晚上)?\s*(\d{1,2})\s*[点:：]\s*(\d{1,2})?", message)
        if not match:
            return None
        period, hour_text, minute_text = match.groups()
        hour = int(hour_text)
        minute = int(minute_text or 0)
        if period == "下午" and hour < 12:
            hour += 12
        if period == "晚上" and hour < 12:
            hour += 12
        return f"{hour:02d}:{minute:02d}"

    def _select_candidates(
        self,
        context: UserContext,
        constraints: PlanConstraints,
    ) -> Tuple[POI, POI, Restaurant, Availability, List[RouteEstimate]]:
        primary_candidates = self.api.search_pois(
            center=context.home,
            tags=constraints.activity_tags,
            radius_km=constraints.max_distance_km,
            scenario=constraints.scenario,
            start_time=constraints.start_time,
            limit=5,
        )
        if not primary_candidates:
            raise RuntimeError("没有找到符合条件的活动候选")

        extra_tags = ["轻松", "休息", "citywalk", "小吃街", "拍照"]
        extra_candidates = self.api.search_pois(
            center=context.home,
            tags=extra_tags,
            radius_km=constraints.max_distance_km,
            scenario=constraints.scenario,
            start_time=_add_minutes(constraints.start_time, 150),
            limit=5,
        )

        best_tuple = None
        best_score = -999.0
        for primary in primary_candidates:
            route_home_primary = self.api.estimate_route(context.home, primary.location)
            if route_home_primary.distance_km > constraints.max_distance_km:
                continue
            extra = self._choose_extra(primary, extra_candidates)
            route_primary_extra = self.api.estimate_route(primary.location, extra.location)
            dinner_center = extra.location
            restaurant_candidates = self.api.search_restaurants(
                center=dinner_center,
                tags=constraints.restaurant_tags,
                radius_km=4.5,
                participants=constraints.participants,
                scenario=constraints.scenario,
                limit=5,
            )
            for restaurant in restaurant_candidates:
                route_extra_restaurant = self.api.estimate_route(extra.location, restaurant.location)
                arrival = _add_minutes(
                    constraints.start_time,
                    route_home_primary.duration_minutes
                    + primary.duration_minutes
                    + route_primary_extra.duration_minutes
                    + extra.duration_minutes
                    + route_extra_restaurant.duration_minutes,
                )
                dinner_time = max(_round_up_to_half_hour(arrival), "17:30")
                availability = self.api.check_availability(restaurant, constraints.participants, dinner_time)
                dinner_start = availability.visit_time if availability.has_table else dinner_time
                if _minutes(dinner_start) < _minutes(arrival):
                    dinner_start = _round_up_to_half_hour(arrival)
                dinner_end = _add_minutes(dinner_start, 80 if constraints.scenario == "family" else 95)
                total_minutes = _minutes(dinner_end) - _minutes(constraints.start_time)
                wait_penalty = 0 if availability.has_table else availability.wait_minutes / 10
                duration_penalty = 0.0
                if total_minutes > 6 * 60:
                    duration_penalty = (total_minutes - 6 * 60) / 8
                if total_minutes < 4 * 60:
                    duration_penalty = (4 * 60 - total_minutes) / 12
                budget_penalty = max(
                    0,
                    (
                        primary.price_per_person
                        + extra.price_per_person
                        + restaurant.avg_price
                        - constraints.budget_per_person
                    )
                    / 20,
                )
                scenario_score = (
                    primary.family_score + extra.family_score + restaurant.low_fat_score + restaurant.kid_friendly_score
                    if constraints.scenario == "family"
                    else primary.friend_score + extra.friend_score + restaurant.social_score
                )
                score = (
                    scenario_score
                    - route_home_primary.distance_km
                    - route_extra_restaurant.distance_km
                    - wait_penalty
                    - duration_penalty
                    - budget_penalty
                )
                if score > best_score:
                    best_score = score
                    best_tuple = (
                        primary,
                        extra,
                        restaurant,
                        availability,
                        [route_home_primary, route_primary_extra, route_extra_restaurant],
                    )

        if best_tuple is None:
            raise RuntimeError("候选活动存在，但没有拼出满足距离和餐厅可用性的方案")
        return best_tuple

    @staticmethod
    def _choose_extra(primary: POI, candidates: List[POI]) -> POI:
        short_candidates = [
            candidate
            for candidate in candidates
            if candidate.id != primary.id and candidate.duration_minutes <= 75
        ]
        if short_candidates:
            return short_candidates[0]
        for candidate in candidates:
            if candidate.id != primary.id:
                return candidate
        return primary

    def _build_itinerary(
        self,
        context: UserContext,
        constraints: PlanConstraints,
        primary: POI,
        extra: POI,
        restaurant: Restaurant,
        availability: Availability,
        routes: List[RouteEstimate],
    ) -> Itinerary:
        route_home_primary, route_primary_extra, route_extra_restaurant = routes
        cursor = _add_minutes(constraints.start_time, route_home_primary.duration_minutes)
        activity_start = cursor
        activity_end = _add_minutes(activity_start, primary.duration_minutes)

        extra_start = _add_minutes(activity_end, route_primary_extra.duration_minutes)
        extra_end = _add_minutes(extra_start, extra.duration_minutes)

        dinner_arrival = _add_minutes(extra_end, route_extra_restaurant.duration_minutes)
        dinner_start = availability.visit_time if availability.has_table else _round_up_to_half_hour(dinner_arrival)
        if _minutes(dinner_start) < _minutes(dinner_arrival):
            dinner_start = _round_up_to_half_hour(dinner_arrival)
        dinner_end = _add_minutes(dinner_start, 80 if constraints.scenario == "family" else 95)
        end_time = dinner_end

        activity_cost = primary.price_per_person * constraints.participants
        extra_cost = extra.price_per_person * constraints.participants
        dinner_cost = restaurant.avg_price * constraints.participants
        total_cost = activity_cost + extra_cost + dinner_cost
        budget_total = constraints.budget_per_person * constraints.participants
        warnings: List[str] = []
        if total_cost > budget_total:
            warnings.append(f"预计总价 {total_cost} 元，略高于预算 {budget_total} 元")
        if availability.wait_minutes > 20 and not availability.has_table:
            warnings.append(f"{restaurant.name} 可能排队 {availability.wait_minutes} 分钟，已准备取号降级")
        if constraints.has_weight_loss and restaurant.low_fat_score < 7.5:
            warnings.append("餐厅低脂匹配度偏低，建议点少油菜品")

        title = "亲子轻松半日计划" if constraints.scenario == "family" else "朋友轻松吃玩半日计划"
        plan_id = hashlib.sha1(
            f"{constraints.scenario}:{primary.id}:{extra.id}:{restaurant.id}:{constraints.start_time}".encode("utf-8")
        ).hexdigest()[:12]

        steps = [
            PlanStep(
                kind="activity",
                title="先玩",
                place_id=primary.id,
                place_name=primary.name,
                start_time=activity_start,
                end_time=activity_end,
                cost=activity_cost,
                description=primary.description,
                route_from_previous=route_home_primary,
                actions=["下单门票"] if primary.price_per_person > 0 else [],
            ),
            PlanStep(
                kind="extra",
                title="饭前缓冲",
                place_id=extra.id,
                place_name=extra.name,
                start_time=extra_start,
                end_time=extra_end,
                cost=extra_cost,
                description=extra.description,
                route_from_previous=route_primary_extra,
                actions=["下单门票"] if extra.price_per_person >= 60 else [],
            ),
            PlanStep(
                kind="dinner",
                title="晚餐",
                place_id=restaurant.id,
                place_name=restaurant.name,
                start_time=dinner_start,
                end_time=dinner_end,
                cost=dinner_cost,
                description=f"{restaurant.description}；{availability.message}",
                route_from_previous=route_extra_restaurant,
                actions=["订位"] if availability.has_table else ["取号"],
            ),
        ]

        backup = self._backup_summary(primary, restaurant, constraints)
        share_message = self._share_message(context, constraints, steps, total_cost)
        return Itinerary(
            plan_id=plan_id,
            scenario=constraints.scenario,
            title=title,
            start_time=constraints.start_time,
            end_time=end_time,
            total_cost=total_cost,
            budget_note=f"预计合计 {total_cost} 元，人均约 {round(total_cost / constraints.participants)} 元",
            constraints=constraints,
            steps=steps,
            warnings=warnings,
            backup_plan=backup,
            share_message=share_message,
            tool_trace=[],
        )

    def _validate_and_repair(
        self,
        context: UserContext,
        itinerary: Itinerary,
        restaurant: Restaurant,
        availability: Availability,
    ) -> Itinerary:
        total_minutes = _minutes(itinerary.end_time) - _minutes(itinerary.start_time)
        if total_minutes < 4 * 60:
            itinerary.warnings.append("总时长不足 4 小时，可在饭前多留 30 分钟休息或加购饮品")
        if total_minutes > 6 * 60:
            itinerary.warnings.append("总时长超过 6 小时，建议缩短饭前缓冲活动")
        first_route = itinerary.steps[0].route_from_previous
        if first_route and first_route.distance_km > itinerary.constraints.max_distance_km:
            itinerary.warnings.append("首段距离超过用户设定，建议切换到备选方案")
        if itinerary.constraints.has_weight_loss and restaurant.low_fat_score >= 8:
            itinerary.warnings.append("已优先选择低脂少油餐厅，适合减脂诉求")
        if availability.has_table:
            itinerary.warnings.append("餐厅已有可预订时段，确认后可直接订位")
        return itinerary

    @staticmethod
    def _backup_summary(primary: POI, restaurant: Restaurant, constraints: PlanConstraints) -> str:
        if constraints.scenario == "family":
            return f"备选：如果{primary.name}临时满员，切到未来光影科学馆；如果{restaurant.name}无位，换云朵菌菇汽锅鸡。"
        backup_activity = "798周末新展路线" if primary.id == "poi_boardgame" else "不鸽桌游社"
        return f"备选：如果{primary.name}闭展或满员，切到{backup_activity}；如果{restaurant.name}无位，先取号再去方恒小吃街。"

    @staticmethod
    def _share_message(context: UserContext, constraints: PlanConstraints, steps: List[PlanStep], total_cost: int) -> str:
        first = steps[0]
        dinner = steps[-1]
        target = "老婆" if constraints.scenario == "family" else "小张"
        return (
            f"搞定了，下午 {constraints.start_time} 从{context.home.name}出发，先去{first.place_name}"
            f"（{first.start_time}-{first.end_time}），再去{steps[1].place_name}缓冲，"
            f"{dinner.start_time} 到{dinner.place_name}吃饭。预计合计 {total_cost} 元，"
            f"确认后我会把门票、订位和附加配送一起安排好。发给{target}看一下。"
        )

    def _restaurant_by_id(self, restaurant_id: str) -> Optional[Restaurant]:
        for data in self.api.restaurants:
            if data["id"] == restaurant_id:
                from app.tools.mock_meituan_api import _restaurant_from_dict

                return _restaurant_from_dict(data)
        return None
