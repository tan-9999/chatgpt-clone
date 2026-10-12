from django.core.cache import cache
from rest_framework.test import APITestCase

REGISTER = "/api/v1/auth/register/"
LOGIN = "/api/v1/auth/login/"
REFRESH = "/api/v1/auth/refresh/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/auth/me/"

PAYLOAD = {"email": "Alice@Example.com", "password": "S3cure-pass-phrase!", "first_name": "Alice"}


class AuthTests(APITestCase):
    def setUp(self):
        cache.clear()  # reset throttle counters in Redis

    def test_register_returns_tokens_and_lowercases_email(self):
        r = self.client.post(REGISTER, PAYLOAD, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["user"]["email"], "alice@example.com")
        self.assertIn("access", r.data)
        self.assertIn("refresh", r.data)

    def test_duplicate_email_is_rejected_case_insensitively(self):
        self.client.post(REGISTER, PAYLOAD, format="json")
        r = self.client.post(REGISTER, {**PAYLOAD, "email": "ALICE@example.com"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_weak_password_rejected(self):
        r = self.client.post(REGISTER, {**PAYLOAD, "password": "12345678"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_login_and_me(self):
        self.client.post(REGISTER, PAYLOAD, format="json")
        r = self.client.post(LOGIN, {"email": "alice@example.com", "password": PAYLOAD["password"]}, format="json")
        self.assertEqual(r.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        me = self.client.get(ME)
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["email"], "alice@example.com")

    def test_me_requires_auth(self):
        self.assertEqual(self.client.get(ME).status_code, 401)

    def test_logout_blacklists_refresh_token(self):
        reg = self.client.post(REGISTER, PAYLOAD, format="json")
        refresh = reg.data["refresh"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {reg.data['access']}")
        self.assertEqual(self.client.post(LOGOUT, {"refresh": refresh}, format="json").status_code, 204)
        self.client.credentials()
        self.assertEqual(self.client.post(REFRESH, {"refresh": refresh}, format="json").status_code, 401)

    def test_auth_endpoints_are_throttled(self):
        codes = [
            self.client.post(LOGIN, {"email": "x@x.com", "password": "nope"}, format="json").status_code
            for _ in range(12)
        ]
        self.assertIn(429, codes)