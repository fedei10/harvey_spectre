import unittest
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.main import app
from tests.test_agent_tools import signed_in


class ProfileRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)  # no context manager: the real lifespan stays off
        self.store = app.state.profiles = AsyncMock()
        self.addCleanup(setattr, app.state, "profiles", None)

    def put(self, **body):
        return self.client.put("/v1/profile", json=body).status_code

    def test_visitors_are_refused(self):
        self.assertEqual(self.put(profile="citizen"), 401)
        self.store.save.assert_not_awaited()

    def test_saves_under_the_signed_in_user(self):
        signed_in(self)
        self.assertEqual(self.put(profile="law_student", study_level="master", goals=["study", "study"], user_id="eve"), 204)
        self.store.save.assert_awaited_once_with(
            user_id="alice", profile="law_student", study_level="master", goals=["study"])

    def test_only_students_keep_a_level(self):
        signed_in(self)
        self.assertEqual(self.put(profile="citizen", study_level="master"), 204)
        self.assertIsNone(self.store.save.await_args.kwargs["study_level"])

    def test_unknown_answers_and_missing_storage(self):
        signed_in(self)
        self.assertEqual(self.put(profile="admin"), 422)
        self.assertEqual(self.put(profile="citizen", goals=["x"]), 422)
        self.assertEqual(self.put(study_level="master"), 422)
        self.store.save.assert_not_awaited()
        app.state.profiles = None
        self.assertEqual(self.put(profile="citizen"), 503)
