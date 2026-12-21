import os
import tempfile
import unittest
from datetime import timedelta

from core import DB, now


class ClaimUpdateTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.db = DB(path=self.path, url="")

    def tearDown(self):
        self.db.conn.close()
        os.unlink(self.path)

    def test_first_claim_wins_and_duplicate_is_rejected(self):
        self.assertTrue(self.db.claim_update(1001))
        self.assertFalse(self.db.claim_update(1001))
        self.assertFalse(self.db.claim_update(1001))

    def test_different_updates_are_each_claimed_once(self):
        self.assertTrue(self.db.claim_update(1001))
        self.assertTrue(self.db.claim_update(1002))
        self.assertFalse(self.db.claim_update(1002))

    def test_old_claims_are_cleaned_up(self):
        old = (now() - timedelta(days=31)).isoformat()
        self.db.execute(
            "INSERT INTO processed_updates(update_id,processed_at) VALUES(?,?)",
            (777, old),
        )
        self.db.conn.commit()
        # حجز جديد بينظّف القديم، فالمعرّف القديم نفسه بينحجز من جديد.
        self.assertTrue(self.db.claim_update(1003))
        self.assertTrue(self.db.claim_update(777))


if __name__ == "__main__":
    unittest.main()
