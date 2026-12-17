from datetime import timedelta

from django.test import TestCase

from core.models import Contact, Outbox

from .helpers import Clock


class InvitePageTests(Clock, TestCase):
    def setUp(self):
        super().setUp()
        self.me, _, self.key = self.register()
        self.url = f"/invite/{self.invite(self.me)}"

    def test_opening_the_page_changes_nothing(self):
        r = self.client.get(self.url)
        self.assertContains(r, "Will you look after someone?")
        self.assertContains(r, "does not contact emergency services")
        self.assertIsNotNone(Contact.objects.get().invite_token)

    def test_accept_by_email(self):
        r = self.client.post(self.url, {"email": "Mum@Example.com"})
        self.assertContains(r, "Check your inbox")
        contact = Contact.objects.get()
        self.assertEqual((contact.email, contact.status, contact.invite_token), ("mum@example.com", "invited", None))
        self.assertTrue(Outbox.objects.filter(template="invite", to="mum@example.com").exists())

    def test_bad_email_keeps_the_invite(self):
        r = self.client.post(self.url, {"email": "nope"})
        self.assertEqual(r.status_code, 400)
        self.assertIsNotNone(Contact.objects.get().invite_token)

    def test_single_use(self):
        self.client.post(self.url, {"email": "mum@example.com"})
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_expired(self):
        self.now += timedelta(days=8)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_checker_gets_their_own_notes_back(self):
        friend, _ = self.app_contact(self.me)
        contact = Contact.objects.get(status="active")
        note = {"kind": "note", "ciphertext": "c2VjcmV0", "nonce": "A" * 32, "sender_pubkey": self.key}
        self.call("put", f"/contacts/{contact.id}/notes", note, self.me, 204)
        contacts = self.call("get", "/me", token=self.me).json()["contacts"]
        mine = next(c for c in contacts if c["id"] == str(contact.id))
        self.assertEqual([n["ciphertext"] for n in mine["notes"]], ["c2VjcmV0"])
