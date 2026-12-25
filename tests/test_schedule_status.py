import base64
import json
import unittest
from datetime import UTC, datetime
from unittest.mock import Mock

from weekly_learning.schedule_status import inspect, next_window


class ScheduleTests(unittest.TestCase):
    def test_next_window_uses_utc_weekdays_and_excludes_past_times(self):
        self.assertEqual(
            next_window(
                ["0 12 * * 2", "0 10 * * 4"], datetime(2026, 12, 3, 11, tzinfo=UTC)
            ),
            "2026-12-08T12:00:00+00:00",
        )

    def response(self, payload, status=200):
        return Mock(
            status_code=status,
            content=json.dumps(payload).encode(),
            json=lambda: payload,
        )

    def test_unregistered_or_disabled_is_never_advertised_as_active(self):
        get = Mock(return_value=self.response({}, 404))
        self.assertEqual(inspect(get=get)["status"], "not_registered_on_main")
        self.assertEqual(get.call_count, 1)
        file = {
            "content": base64.b64encode(
                b'on:\n  schedule:\n    - cron: "0 12 * * 2"\n'
            ).decode()
        }
        get = Mock(
            side_effect=[
                self.response({"state": "disabled_manually"}),
                self.response(file),
            ]
        )
        self.assertIsNone(inspect(get=get)["next_window_utc"])

    def test_active_registration_is_verified_from_both_metadata_and_main_file(self):
        file = {
            "content": base64.b64encode(
                b'on:\n  schedule:\n    - cron: "0 12 * * 2"\n'
            ).decode()
        }
        get = Mock(
            side_effect=[self.response({"state": "active"}), self.response(file)]
        )
        result = inspect(get=get, now=datetime(2026, 12, 3, 11, tzinfo=UTC))
        self.assertEqual(result["status"], "registered_active")
        self.assertEqual(result["next_window_utc"], "2026-12-08T12:00:00+00:00")
        self.assertEqual(get.call_count, 2)

    def test_unknown_cron_does_not_generate_a_fictional_next_run(self):
        with self.assertRaises(ValueError):
            next_window(["@weekly"], datetime.now(UTC))


if __name__ == "__main__":
    unittest.main()
