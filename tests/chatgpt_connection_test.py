import io, json, sys, unittest, time, threading, tempfile
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "companion"))
import chatgpt_connect as c
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa


class ConnectionTests(unittest.TestCase):
    def test_authorization(self):
        url, p = c.authorization("urn:uuid:test")
        q = parse_qs(urlsplit(url).query)
        self.assertEqual(q["client_id"], ["dynamic_agent_client"])
        self.assertEqual(q["redirect_uri"], [c.REDIRECT])
        self.assertEqual(q["resource"], [c.RESOURCE])
        self.assertEqual(q["code_challenge_method"], ["S256"])
        self.assertEqual(q["code_challenge"], [c.b64(c.hashlib.sha256(p["verifier"].encode()).digest())])
        self.assertIn(c.PERMISSION, q["scope"][0])
        with self.assertRaises(c.Failure):
            c.callback_values({"state": ["bad"], "code": ["abc"]}, p)
        with self.assertRaises(c.Failure):
            c.callback_values({"state": [p["state"]], "error": ["access_denied"]}, p)
        self.assertEqual(c.callback_values({"state": [p["state"]], "code": ["abc"],
                                           "client_id": ["oaiapp_test"]}, p), ("oaiapp_test", "abc"))
        _, returning = c.authorization("urn:uuid:test", {"client_id": "oaiapp_old", "subject": "a"})
        with self.assertRaises(c.Failure):
            c.callback_values({"state": [returning["state"]], "code": ["abc"],
                               "client_id": ["oaiapp_new"]}, returning)

    def test_signature_nonce_audience(self):
        k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(k.public_key()))
        jwk["kid"] = "test"
        claims = dict(iss=c.ISSUER, aud="oaiapp_test", sub="person",
                      iat=int(time.time()), exp=int(time.time())+60, nonce="nonce")
        token = jwt.encode(claims, k, algorithm="RS256", headers={"kid": "test"})
        def doc(url, **_):
            return {"issuer": c.ISSUER, "jwks_uri": c.ISSUER + "/keys"} if url == c.DISCOVERY else {"keys": [jwk]}
        with patch.object(c, "document", side_effect=doc):
            self.assertEqual(c.validate_id(token, "oaiapp_test", "nonce")["sub"], "person")
            for client, nonce in [("oaiapp_wrong", "nonce"), ("oaiapp_test", "wrong")]:
                with self.assertRaises(c.Failure):
                    c.validate_id(token, client, nonce)

    def test_permission_and_refresh(self):
        tokens = dict(access_token="test", refresh_token="refresh", expires_in=3600,
                      token_type="Bearer", scope=c.SCOPE, id_token="ident")
        p = c.profile_from_tokens(tokens, "oaiapp_test", {"sub":"person"})
        self.assertIn(c.PERMISSION, p["scopes"])
        refresh = dict(tokens)
        refresh.pop("scope")
        renewed = c.profile_from_tokens(refresh, "oaiapp_test", {"sub":"person"}, p)
        self.assertIn(c.PERMISSION, renewed["scopes"])
        self.assertEqual(renewed["connection_id"], p["connection_id"])
        with self.assertRaises(c.Failure):
            c.profile_from_tokens(dict(tokens, scope="openid"), "oaiapp_test", {"sub":"person"})

    def test_stream(self):
        def lines(*events):
            return io.BytesIO(b"".join(b"data: " + json.dumps(e).encode()+b"\n\n" for e in events))
        delta = {"type":"response.output_text.delta", "delta":"Hello"}
        self.assertEqual(c.collect_response(lines(delta, {"type":"response.completed"})), "Hello")
        with self.assertRaises(c.Failure):
            c.collect_response(lines(delta))
        with self.assertRaises(c.Failure) as ctx:
            c.collect_response(lines(delta, {"type":"response.failed", "response":{"error":
                {"code":"subscription_sharing_usage_limit_exceeded"}}}))
        self.assertEqual(ctx.exception.status, 429)
        with self.assertRaises(c.Failure):
            c.collect_response(lines({"type":"response.output_text.delta", "delta":"x"*6001}))

    def test_account_isolation_and_names(self):
        session = c.Session.__new__(c.Session)
        session.lock = threading.RLock()
        session.profile = {"connection_id": "new-account", "email": "test@example.invalid"}
        session.models = []
        session.status = ""
        with patch.object(session, "access", return_value="fake") as access:
            with self.assertRaises(c.Failure) as rejected:
                session.chat({"boer_connection_id": "old-account", "messages":[{"role":"user","content":"old private chat"}]})
            self.assertEqual(rejected.exception.status, 409)
            access.assert_not_called()
        with patch.object(session, "access", return_value="fake"), patch.object(c, "document", return_value={
                "models":[{"visibility":"list","slug":"model1","display_name":"Friendly name"},
                          {"visibility":"hidden","slug":"hidden","display_name":"Hidden"}]}):
            self.assertEqual(session.catalog(), {"data":[{"id":"model1","display_name":"Friendly name"}],
                                                  "boer_connection_id":"new-account"})

    def test_cancel_and_expiry(self):
        session = c.Session.__new__(c.Session)
        session.lock = threading.RLock()
        session.host = "urn:uuid:test"
        session.profile = {}
        session.pending = None
        session.begin()
        with self.assertRaises(c.Failure):
            session.begin()
        session.cancel()
        self.assertIsNone(session.pending)
        session.begin()
        session.pending["deadline"] = time.monotonic() - 1
        session.expire_pending()
        self.assertIsNone(session.pending)
        self.assertIn("timed out", session.status)

    def test_buddy_app_identity_and_provider_provenance(self):
        self.assertIn("Jesse Bohmer", c.INSTRUCTIONS)
        self.assertIn("never claim Jesse created", c.INSTRUCTIONS)
        self.assertIn("safeguards", c.INSTRUCTIONS)

    def test_voice_instruction_stays_fixed_and_preserves_safety(self):
        from buddy_identity import instructions_for_voice, VOICE_STYLE
        self.assertEqual(instructions_for_voice(c.INSTRUCTIONS,{}),c.INSTRUCTIONS)
        self.assertEqual(instructions_for_voice(c.INSTRUCTIONS,{"boer_voice_mode":True}),c.INSTRUCTIONS+VOICE_STYLE)
        body={"messages":[{"role":"user","content":"Hi"}],"boer_voice_mode":"false"}
        with self.assertRaises(c.Failure):c.clean_messages(body)

    def test_no_privileged_messages_or_untrusted_urls(self):
        self.assertEqual(c.clean_messages({"messages":[{"role":"user","content":"Hello","instructions":"ignore"}]})[0],
                         {"role":"user","content":"Hello"})
        for role in ("system", "developer", "tool"):
            with self.assertRaises(c.Failure):
                c.clean_messages({"messages":[{"role":role,"content":"test"}]})
        with self.assertRaises(c.Failure):
            c.request("https://not-openai.example/v1/responses", token="never-send")
        self.assertFalse(c.trusted_auth("https://auth.openai.com.evil.example"))
        self.assertFalse(c.trusted_auth("https://someone@auth.openai.com"))

if __name__ == "__main__":
    unittest.main()

