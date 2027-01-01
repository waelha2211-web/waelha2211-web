import base64, hashlib, hmac, json, unittest
from miniapp_token import make_token, make_miniapp_url

def decode(token):
    body, sig = token.split(".")
    pad = "=" * (-len(body) % 4)
    payload = json.loads(base64.urlsafe_b64decode(body + pad))
    expect = hmac.new(b"s3cret", body.encode(), hashlib.sha256).digest()
    got = base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4))
    assert hmac.compare_digest(expect, got)
    return payload

class MiniappTokenTests(unittest.TestCase):
    def test_parent_token(self):
        p = decode(make_token(123, "parent", "وائل", "s3cret", now=1000))
        assert p == {"uid": 123, "role": "parent", "name": "وائل", "exp": 1000 + 30 * 24 * 3600}

    def test_daughter_url(self):
        url = make_miniapp_url("https://finance.kharbashat.cv/", 9, "daughter", "سالي", "s3cret", now=5)
        assert url.startswith("https://finance.kharbashat.cv/?t=")
        assert decode(url.split("t=")[1])["role"] == "daughter"

    def test_rejects_bad_role_and_empty_secret(self):
        for args in [(1, "admin", "x", "s3cret"), (1, "parent", "x", "")]:
            try:
                make_token(*args)
                raise AssertionError("should have raised")
            except ValueError:
                pass


if __name__ == "__main__":
    unittest.main()
