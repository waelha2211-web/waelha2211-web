import hashlib, hmac, json, unittest
from urllib.parse import urlencode
from miniapp_auth import verify_init_data

TOKEN = "123456:test-bot-token"

def make_init_data(user_id=42, auth_date=1000, token=TOKEN):
    pairs = {"auth_date": str(auth_date), "query_id": "AAE",
             "user": json.dumps({"id": user_id, "first_name": "وائل"})}
    check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)

class MiniappAuthTests(unittest.TestCase):
    def test_valid(self):
        u = verify_init_data(make_init_data(), TOKEN, now=1500)
        self.assertEqual(u["id"], 42)

    def test_tampered_user_rejected(self):
        data = make_init_data().replace("42", "99")
        self.assertIsNone(verify_init_data(data, TOKEN, now=1500))

    def test_wrong_token_rejected(self):
        self.assertIsNone(verify_init_data(make_init_data(), "other", now=1500))

    def test_expired_rejected(self):
        self.assertIsNone(verify_init_data(make_init_data(), TOKEN, now=1000 + 7200))

    def test_garbage_rejected(self):
        self.assertIsNone(verify_init_data("not-a-query", TOKEN, now=1500))
        self.assertIsNone(verify_init_data("", TOKEN, now=1500))

if __name__ == "__main__":
    unittest.main()
