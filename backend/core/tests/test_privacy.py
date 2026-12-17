from django.test import SimpleTestCase


class PrivacyPageTest(SimpleTestCase):
    def test_privacy_page(self):
        r = self.client.get("/privacy")
        self.assertContains(r, "What the server stores")
        self.assertContains(r, "Det gemmer serveren")
