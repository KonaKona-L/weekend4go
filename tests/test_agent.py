import unittest

from app.agent.graph import LocalActivityAgent


def plan_duration_minutes(plan):
    start_hour, start_minute = [int(part) for part in plan.start_time.split(":")]
    end_hour, end_minute = [int(part) for part in plan.end_time.split(":")]
    return (end_hour * 60 + end_minute) - (start_hour * 60 + start_minute)


class LocalActivityAgentTest(unittest.TestCase):
    def test_family_plan_matches_child_and_weight_loss_constraints(self):
        agent = LocalActivityAgent()
        plan = agent.plan("今天下午想和老婆孩子出去玩几个小时，别离家太远，孩子5岁，老婆最近在减肥。")

        self.assertEqual(plan.scenario, "family")
        self.assertEqual(plan.constraints.participants, 3)
        self.assertEqual(plan.constraints.child_age, 5)
        self.assertTrue(plan.constraints.has_weight_loss)
        self.assertGreaterEqual(len(plan.steps), 3)
        self.assertGreaterEqual(plan_duration_minutes(plan), 4 * 60)
        self.assertLessEqual(plan_duration_minutes(plan), 6 * 60)
        self.assertIn("低脂", " ".join(plan.warnings + [step.description for step in plan.steps]))
        self.assertTrue(any(call["tool"] == "check_availability" for call in plan.tool_trace))

    def test_friend_plan_has_four_people_and_execution_actions(self):
        agent = LocalActivityAgent()
        plan = agent.plan("今天下午4个人，2个男生2个女生，想轻松一点，有吃有玩，离家别太远。")
        execution = agent.execute(plan, recipient="小张")

        self.assertEqual(plan.scenario, "friends")
        self.assertEqual(plan.constraints.participants, 4)
        self.assertIsNone(plan.constraints.child_age)
        self.assertGreaterEqual(plan_duration_minutes(plan), 4 * 60)
        self.assertLessEqual(plan_duration_minutes(plan), 6 * 60)
        self.assertGreaterEqual(plan.total_cost, 1)
        self.assertTrue(any(step.kind == "dinner" for step in plan.steps))
        self.assertTrue(any(action.tool in {"create_reservation", "queue_ticket"} for action in execution.actions))
        self.assertTrue(any(action.tool == "order_delivery_to_place" for action in execution.actions))
        self.assertTrue(any(action.tool == "send_plan_message" for action in execution.actions))

    def test_execution_is_idempotent_for_same_plan(self):
        agent = LocalActivityAgent()
        plan = agent.plan("今天下午想和老婆孩子出去玩几个小时，别离家太远，孩子5岁，老婆最近在减肥。")
        first = agent.execute(plan)
        second = agent.execute(plan)

        self.assertEqual(first.idempotency_key, second.idempotency_key)
        self.assertEqual(
            [action.reference_id for action in first.actions],
            [action.reference_id for action in second.actions],
        )


if __name__ == "__main__":
    unittest.main()
