from django.test import TestCase

from .helpers import Clock


class PairingTests(Clock, TestCase):
    def setUp(self):
        super().setUp()
        self.me, _, self.key = self.register()
        self.friend, _, _ = self.register()
        r = self.call("post", "/contacts/invites", {"display_name": "Jonas"}, self.me, 201).json()
        self.token, self.contact_id = r["token"], r["contact_id"]

    def test_peek_shows_the_checkers_key_and_uses_nothing_up(self):
        r = self.call("get", f"/contacts/invites/{self.token}", token=self.friend, expect=200)
        self.assertEqual(r.json(), {"public_key": self.key})
        self.call("get", f"/contacts/invites/{self.token}", token=self.friend, expect=200)

    def test_peek_needs_an_account(self):
        self.call("get", f"/contacts/invites/{self.token}", expect=401)

    def test_proof_reaches_the_checker(self):
        r = self.call("post", f"/contacts/invites/{self.token}/accept", {"proof": "abc123"}, self.friend, 200)
        self.assertEqual(r.json()["contact_id"], self.contact_id)
        (contact,) = self.call("get", "/me", token=self.me).json()["contacts"]
        self.assertEqual(contact["key_proof"], "abc123")
