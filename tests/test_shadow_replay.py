import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts.build_slate import MARKETS
from weekly_learning import learning
from weekly_learning.store import Store


class ShadowReplayTests(unittest.TestCase):
    def test_new_shadow_freezes_training_evidence_and_replays_exactly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = Store(root / "state")
            release = root / "release"
            release.mkdir()
            m = {
                "release_id": "synthetic",
                "prediction_at": "2026-12-03T00:00Z",
                "game_kickoffs": {"2099_01_A_B": "2099-01-01T18:00Z"},
            }
            (release / "manifest.json").write_text(json.dumps(m))
            future = pd.DataFrame(
                {
                    "market": [MARKETS["receptions"]],
                    "projection_status": ["complete"],
                    "prediction_at": [m["prediction_at"]],
                    "projection": [4.0],
                    "career_avg": [4.0],
                    "recent_form": [5.0],
                    "games_played_prior": [8.0],
                }
            )
            future.to_parquet(release / "slate.parquet", index=False)
            history = pd.DataFrame(
                {
                    "market": "receptions",
                    "week": [1, 2] * 60,
                    "projection": [float(i % 8 + 1) for i in range(120)],
                    "career_avg": 4.0,
                    "recent_form": 5.0,
                    "games_played_prior": 8.0,
                    "actual": [float(i % 8 + 2) for i in range(120)],
                    "settled_at": "2026-11-24T12:00Z",
                }
            )
            with patch.object(learning, "prior", return_value=history):
                target = learning.capture(store, release)
            self.assertTrue((target / "training.parquet").exists())
            self.assertTrue(learning.replay(store, target)["exact_replay"])
            old = (target / "predictions.parquet").read_bytes()
            self.assertEqual(learning.capture(store, release), target)
            self.assertEqual(old, (target / "predictions.parquet").read_bytes())

    def test_old_shadow_is_not_falsely_certified_under_new_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            with store.transaction():
                p = store.publish(
                    "learning_shadows",
                    "old",
                    documents={"protocol.json": {"code_sha256": "old"}},
                )
            with self.assertRaisesRegex(ValueError, "Archived shadow"):
                learning.replay(store, p)


if __name__ == "__main__":
    unittest.main()
