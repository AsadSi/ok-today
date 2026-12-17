from datetime import timedelta

from django.core import mail
from django.test import TestCase

from core.models import Account, Alert, CheckIn, Contact, EncryptedNote, Outbox, PushToken, Schedule

from .helpers import Clock


class ApiTests(Clock, TestCase):
    def setUp(self):
        super().setUp()
        self.me, self.my_push, self.key = self.register()
        self.schedule(self.me)

    def test_health(self):
        self.assertEqual(self.call("get", "/health", expect=200).json(), {"ok": True})

    def test_requires_a_token(self):
        self.call("get", "/me", expect=401)
        self.call("post", "/me/checkin", {}, "wrong", 401)

    def test_validation(self):
        self.call("post", "/accounts", {"public_key": "short", "timezone": "UTC"}, expect=400)
        self.call("put", "/me/schedule", {"rhythm": "daily", "due_time": "10:00", "timezone": "Mars/Base"}, self.me, 400)
        self.call("put", "/me/schedule", {"rhythm": "hourly", "due_time": "10:00"}, self.me, 422)
        self.call("post", "/me/pause", {"until": "2020-01-01T00:00:00Z"}, self.me, 400)
        self.call("post", "/me/recovery-email", {"email": "nope"}, self.me, 400)

    def test_same_key_twice(self):
        self.call("post", "/accounts", {"public_key": self.key, "timezone": "UTC"}, expect=409)

    def test_city_is_rounded(self):
        r = self.call("put", "/me/schedule", {"rhythm": "daily", "due_time": "10:00", "city": {"lat": 55.73456, "lon": 12.51234}}, self.me, 200)
        self.assertEqual(r.json()["schedule"]["city"], {"lat": 55.73, "lon": 12.51})

    def test_checkin_rate_limit_but_never_during_an_alert(self):
        for _ in range(30):
            self.call("post", "/me/checkin", {}, self.me, 200)
        self.call("post", "/me/checkin", {}, self.me, 429)
        Alert.objects.create(checker=Account.objects.get(), deadline=self.now)
        self.call("post", "/me/checkin", {}, self.me, 200)

    def test_invite_is_single_use(self):
        token = self.invite(self.me)
        a, _, _ = self.register()
        b, _, _ = self.register()
        self.call("post", f"/contacts/invites/{token}/accept", {}, a, 200)
        self.call("post", f"/contacts/invites/{token}/accept", {}, b, 404)

    def test_invite_expires(self):
        token = self.invite(self.me)
        a, _, _ = self.register()
        self.now += timedelta(days=8)
        self.call("post", f"/contacts/invites/{token}/accept", {}, a, 404)

    def test_cannot_accept_own_invite(self):
        self.call("post", f"/contacts/invites/{self.invite(self.me)}/accept", {}, self.me, 400)

    def test_max_5_contacts(self):
        for _ in range(5):
            self.invite(self.me)
        self.call("post", "/contacts/invites", {"display_name": "six"}, self.me, 409)

    def test_invite_rate_limit(self):
        for _ in range(10):
            self.invite(self.me)
            Contact.objects.update(status="removed")
        self.call("post", "/contacts/invites", {"display_name": "x"}, self.me, 429)

    def test_recovery_email_rate_limit(self):
        for _ in range(5):
            self.call("post", "/me/recovery-email", {"email": "a@example.com"}, self.me, 204)
        self.call("post", "/me/recovery-email", {"email": "a@example.com"}, self.me, 429)

    def test_recovery_email_needs_the_button_not_just_the_link(self):
        self.call("post", "/me/recovery-email", {"email": "me@example.com"}, self.me, 204)
        path = Outbox.objects.get(template="verify_recovery").payload["url"].split("/api/v1", 1)[1]
        self.call("get", path, expect=200)
        self.assertFalse(Account.objects.get().recovery_email_verified)
        self.call("post", path, expect=200)
        self.assertTrue(Account.objects.get().recovery_email_verified)

    def test_email_contact_is_inactive_until_confirmed(self):
        self.call("post", f"/contacts/invites/{self.invite(self.me)}/accept", {"email": "mum@example.com"}, expect=200)
        self.assertEqual(Contact.objects.get().status, "invited")
        path = Outbox.objects.get(template="invite").payload["url"].split("/api/v1", 1)[1]
        self.call("get", path, expect=200)
        self.assertEqual(Contact.objects.get().status, "invited")
        self.call("post", path, expect=200)
        self.assertEqual(Contact.objects.get().status, "active")

    def test_invite_by_email_sends_the_confirm_link(self):
        self.call("post", "/contacts/invites", {"display_name": "Dad", "email": "dad@example.com"}, self.me, 201)
        self.run_job()
        self.assertEqual(mail.outbox[0].to, ["dad@example.com"])
        self.assertIn("/api/v1/email/verify/", mail.outbox[0].body)

    def test_stop_link(self):
        self.email_contact(self.me)
        contact = Contact.objects.get()
        from core.service import link

        path = link("stop", "stop", {"c": str(contact.id)}).split("/api/v1", 1)[1]
        self.call("get", path, expect=200)
        contact.refresh_from_db()
        self.assertEqual(contact.status, "active")
        self.call("post", path, expect=200)
        contact.refresh_from_db()
        self.assertEqual((contact.status, contact.email), ("removed", None))
        self.run_job()
        self.assertIn("A contact left", [p[1] for p in self.pushes])

    def test_tampered_links(self):
        self.call("post", "/email/stop/nonsense", expect=404)
        self.call("post", "/email/verify/nonsense", expect=404)

    def test_remove_contact(self):
        friend, _ = self.app_contact(self.me)
        contact = Contact.objects.get()
        stranger, _, _ = self.register()
        self.call("delete", f"/contacts/{contact.id}", token=stranger, expect=404)
        self.call("delete", f"/contacts/{contact.id}", token=self.me, expect=204)
        self.assertEqual(self.call("get", "/looking-after", token=friend).json(), {"people": []})

    def test_notes_only_reach_their_contact(self):
        friend, _ = self.app_contact(self.me)
        other, _ = self.app_contact(self.me)
        contact = Contact.objects.order_by("created_at", "id").filter(contact_account__push_tokens__isnull=False)
        first = Account.objects.get(token_hash=__import__("core.models").models.hash_token(friend)).contact_of.get()
        note = {"kind": "note", "ciphertext": "c2VjcmV0", "nonce": "A" * 32, "sender_pubkey": self.key}
        self.call("put", f"/contacts/{first.id}/notes", note, self.me, 204)
        self.call("put", f"/contacts/{first.id}/notes", note, friend, 400)
        mine = self.call("get", "/looking-after", token=friend).json()["people"][0]["notes"]
        self.assertEqual([n["ciphertext"] for n in mine], ["c2VjcmV0"])
        self.assertEqual(self.call("get", "/looking-after", token=other).json()["people"][0]["notes"], [])
        self.assertEqual(contact.count(), 2)

    def test_no_notes_for_email_only_contacts(self):
        self.email_contact(self.me)
        note = {"kind": "note", "ciphertext": "c2VjcmV0", "nonce": "A" * 32, "sender_pubkey": self.key}
        self.call("put", f"/contacts/{Contact.objects.get().id}/notes", note, self.me, 404)

    def test_delete_account_removes_everything(self):
        self.email_contact(self.me)
        friend, _ = self.app_contact(self.me)
        self.call("post", "/me/recovery-email", {"email": "me@example.com"}, self.me, 204)
        self.call("post", "/me/checkin", {}, self.me, 200)
        app_contact = Contact.objects.get(contact_account__isnull=False)
        EncryptedNote.objects.create(checker=app_contact.checker, contact=app_contact, kind="note", ciphertext=b"x", nonce=b"n" * 24, sender_pubkey=b"k" * 32)
        Alert.objects.create(checker=app_contact.checker, deadline=self.now)
        my_id = app_contact.checker_id
        self.run_job()
        mail.outbox.clear()
        self.call("delete", "/accounts/me", token=self.me, expect=204)
        self.assertFalse(Account.objects.filter(id=my_id).exists())
        for model in (Schedule, CheckIn, Contact, EncryptedNote, Alert):
            self.assertFalse(model.objects.exists(), model.__name__)
        self.assertFalse(PushToken.objects.filter(expo_token=self.my_push).exists())
        self.assertFalse(Outbox.objects.filter(to__in=[self.my_push, "me@example.com"]).exists())
        self.run_job()
        self.assertEqual([m.to for m in mail.outbox], [["mum@example.com"]])
        self.assertIn("deleted their account", mail.outbox[0].body)

    def test_contact_deleting_their_account_tells_the_checker(self):
        friend, _ = self.app_contact(self.me)
        self.call("delete", "/accounts/me", token=friend, expect=204)
        self.run_job()
        self.assertIn("A contact left", [p[1] for p in self.pushes])
        self.assertEqual(self.call("get", "/me", token=self.me).json()["contacts"], [])
