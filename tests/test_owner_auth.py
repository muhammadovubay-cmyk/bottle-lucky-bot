"""EGA kabineti uchun doimiy SQLite autentifikatsiya sinovlari."""
import hashlib
import time
import unittest

import db


class OwnerAuthPersistenceTests(unittest.TestCase):
    def setUp(self):
        db.OWNER_IDS.add(900)
        db._db.execute("DELETE FROM owner_login_tokens")
        db._db.execute("DELETE FROM owner_sessions")
        db._db.commit()

    def tearDown(self):
        db._db.execute("DELETE FROM owner_login_tokens")
        db._db.execute("DELETE FROM owner_sessions")
        db._db.commit()
        db.OWNER_IDS.discard(900)

    def test_login_token_is_one_time_and_persisted(self):
        token_hash = hashlib.sha256(b"test-login-token").hexdigest()
        db.create_owner_login_token(token_hash, 900, int(time.time()) + 120)
        self.assertEqual(db.consume_owner_login_token(token_hash), 900)
        self.assertIsNone(db.consume_owner_login_token(token_hash))

    def test_expired_login_token_is_rejected(self):
        token_hash = hashlib.sha256(b"expired-login-token").hexdigest()
        db.create_owner_login_token(token_hash, 900, int(time.time()) - 1)
        self.assertIsNone(db.consume_owner_login_token(token_hash))

    def test_session_survives_lookup_and_can_be_revoked(self):
        session_hash = hashlib.sha256(b"test-session").hexdigest()
        db.create_owner_session(session_hash, 900, int(time.time()) + 3600)
        self.assertEqual(db.owner_session_owner(session_hash), 900)
        db.revoke_owner_session(session_hash)
        self.assertIsNone(db.owner_session_owner(session_hash))

    def test_expired_session_is_rejected(self):
        session_hash = hashlib.sha256(b"expired-session").hexdigest()
        db.create_owner_session(session_hash, 900, int(time.time()) - 1)
        self.assertIsNone(db.owner_session_owner(session_hash))

    def test_session_is_invalidated_when_owner_access_is_revoked(self):
        session_hash = hashlib.sha256(b"revoked-owner-session").hexdigest()
        db.create_owner_session(session_hash, 900, int(time.time()) + 3600)
        self.assertEqual(db.owner_session_owner(session_hash), 900)

        db.OWNER_IDS.discard(900)
        try:
            self.assertIsNone(db.owner_session_owner(session_hash))
            row = db._db.execute(
                "SELECT 1 FROM owner_sessions WHERE session_hash=?",
                (session_hash,),
            ).fetchone()
            self.assertIsNone(row)
        finally:
            db.OWNER_IDS.add(900)


if __name__ == "__main__":
    unittest.main()
