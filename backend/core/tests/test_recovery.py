import base64
import os
from datetime import UTC, datetime
from unittest import mock

from django.test import TestCase

from core.models import Account, Contact, EncryptedNote, Outbox

from .helpers import Clock


def new_key():
    return base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")


class RecoveryTests(Clock, TestCase):
    def setUp(self):
        super().setUp()
        self.me, _, self.key = self.register()
        self.schedule(self.me)
        self.friend, self.friend_push = self.app_contact(self.me)
        self.contact = Contact.objects.get()
        note = {"kind": "note", "ciphertext": "c2VjcmV0", "nonce": "A" * 32, "sender_pubkey": self.key}
        self.call("put", f"/contacts/{self.contact.id}/notes", note, self.me, 204)
        Account.objects.filter(id=self.contact.checker_id).update(recovery_email="me@example.com", recovery_email_verified=True, recovery_email_verified_at=self.now)

    def link_token(self):
        self.call("post", "/recovery/start", {"email": "ME@example.com"}, expect=204)
        return Outbox.objects.filter(template="recover").latest("id").payload["url"].rsplit("/", 1)[1]

    def finish(self, token, expect=200):
        return self.call("post", "/recovery/finish", {"token": token, "public_key": new_key()}, expect=expect)

    def test_new_phone_takes_over(self):
        new = self.finish(self.link_token()).json()["token"]
        self.call("get", "/me", token=self.me, expect=401)
        me = self.call("get", "/me", token=new, expect=200).json()
        self.assertIsNotNone(me["schedule"])
        self.assertEqual(len(me["contacts"]), 1)

    def test_link_works_once(self):
        token = self.link_token()
        self.finish(token)
        self.finish(token, expect=404)

    def test_link_expires(self):
        token = self.link_token()
        with mock.patch("django.core.signing.time.time", return_value=datetime.now(UTC).timestamp() + 3700):
            self.finish(token, expect=404)

    def test_made_up_token(self):
        self.finish("nonsense", expect=404)

    def test_unknown_or_unverified_email_gets_the_same_answer_and_no_mail(self):
        self.call("post", "/recovery/start", {"email": "nobody@example.com"}, expect=204)
        Account.objects.update(recovery_email_verified=False)
        self.call("post", "/recovery/start", {"email": "me@example.com"}, expect=204)
        self.assertFalse(Outbox.objects.filter(template="recover").exists())

    def test_at_most_3_mails_an_hour(self):
        for _ in range(6):
            self.call("post", "/recovery/start", {"email": "me@example.com"}, expect=204)
        self.assertEqual(Outbox.objects.filter(template="recover").count(), 3)

    def test_notes_are_dropped_and_contacts_told(self):
        self.finish(self.link_token())
        self.assertFalse(EncryptedNote.objects.exists())
        self.assertTrue(Outbox.objects.filter(template="new_phone", to=self.friend_push).exists())
        self.assertEqual(Contact.objects.get().status, "active")

    def test_page_changes_nothing(self):
        token = self.link_token()
        self.assertContains(self.client.get(f"/recover/{token}"), "Open in the OK Today app")
        self.finish(token)
