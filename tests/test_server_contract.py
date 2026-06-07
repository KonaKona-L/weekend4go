import unittest


try:
    from fastapi.testclient import TestClient

    from app.server import app
except ImportError:
    TestClient = None
    app = None


@unittest.skipIf(TestClient is None, "FastAPI is not installed")
class FastAPIContractTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_plan_endpoint_returns_itinerary(self):
        response = self.client.post(
            "/api/plan",
            json={"message": "今天下午想和老婆孩子出去玩几个小时，别离家太远，孩子5岁，老婆最近在减肥。"},
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["scenario"], "family")
        self.assertGreaterEqual(len(data["steps"]), 3)
        self.assertTrue(any(call["tool"] == "check_availability" for call in data["tool_trace"]))

    def test_execute_endpoint_returns_actions(self):
        response = self.client.post(
            "/api/execute",
            json={"message": "今天下午4个人，2个男生2个女生，想轻松一点，有吃有玩，离家别太远。"},
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["plan"]["scenario"], "friends")
        self.assertTrue(any(action["tool"] == "send_plan_message" for action in data["execution"]["actions"]))

