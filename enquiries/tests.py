"""Tests for Send Your List, upload hardening, honeypot, rate limits, and private photo auth."""
import shutil
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import CustomerProfile, User
from enquiries.models import Enquiry


def _make_png_bytes(width=80, height=60) -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", (width, height), (20, 60, 100))
    img.save(buf, format="PNG")
    return buf.getvalue()


class EnquiryAndUploadSecurityTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tmp_private = tempfile.mkdtemp(prefix="sk_private_")
        cls.tmp_media = tempfile.mkdtemp(prefix="sk_media_")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp_private, ignore_errors=True)
        shutil.rmtree(cls.tmp_media, ignore_errors=True)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        call_command("seed_shop")
        cls.staff = User.objects.create_user(
            username="adminstaff",
            password="StaffPassword!123",
            is_staff=True,
            is_customer=False,
        )

    def _create_customer(self, name, mobile, password="CustPassword!123"):
        user = User.objects.create_user(
            username=f"cust_{mobile}",
            password=password,
            is_customer=True,
            is_staff=False,
            is_superuser=False,
        )
        CustomerProfile.objects.create(
            user=user,
            full_name=name,
            mobile_normalized=mobile,
        )
        return user

    def test_private_photo_conversion_storage_and_access_control(self):
        with override_settings(
            PRIVATE_UPLOADS_ROOT=self.tmp_private,
            MEDIA_ROOT=self.tmp_media,
        ):
            cust_a = self._create_customer("Cust A", "9840100001")
            cust_b = self._create_customer("Cust B", "9840100002")

            self.client.force_login(cust_a)
            upload = SimpleUploadedFile(
                "handwritten.png", _make_png_bytes(), content_type="image/png"
            )
            resp = self.client.post(
                reverse("enquiries:send_list"),
                {"name": "Cust A", "phone": "9840100001", "items_text": "", "photo": upload},
            )
            self.assertRedirects(resp, reverse("enquiries:done"))
            enquiry = Enquiry.objects.get()
            self.assertEqual(enquiry.customer, cust_a)
            self.assertTrue(enquiry.photo.name.endswith(".webp"))
            self.assertTrue(enquiry.photo.path.startswith(self.tmp_private))
            self.assertFalse(enquiry.photo.path.startswith(self.tmp_media))

            photo_url = reverse("enquiries:photo", args=[enquiry.pk])

            # Owner can view
            ok_a = self.client.get(photo_url)
            self.assertEqual(ok_a.status_code, 200)
            self.assertEqual(ok_a["Content-Type"], "image/webp")
            self.assertEqual(ok_a["X-Content-Type-Options"], "nosniff")
            self.assertIn("private", ok_a["Cache-Control"])
            ok_a.close()

            # Other customer blocked (404)
            self.client.force_login(cust_b)
            denied_b = self.client.get(photo_url)
            self.assertEqual(denied_b.status_code, 404)

            # Anonymous visitor blocked (404)
            self.client.logout()
            denied_anon = self.client.get(photo_url)
            self.assertEqual(denied_anon.status_code, 404)

            # Public /media/ path never exposes private upload
            media_probe = self.client.get(f"/media/{enquiry.photo.name}")
            self.assertEqual(media_probe.status_code, 404)

            # Staff can view
            self.client.force_login(self.staff)
            ok_staff = self.client.get(photo_url)
            self.assertEqual(ok_staff.status_code, 200)
            ok_staff.close()

    def test_upload_rejects_non_image_and_oversized_file(self):
        fake = SimpleUploadedFile("bad.jpg", b"not actually an image", content_type="image/jpeg")
        resp = self.client.post(
            reverse("enquiries:send_list"),
            {"name": "Test User", "phone": "9840100009", "items_text": "Fan", "photo": fake},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "not a valid image")
        self.assertEqual(Enquiry.objects.count(), 0)

        huge = SimpleUploadedFile(
            "huge.png", b"\x00" * (5 * 1024 * 1024 + 10), content_type="image/png"
        )
        resp2 = self.client.post(
            reverse("enquiries:send_list"),
            {"name": "Test User", "phone": "9840100009", "items_text": "Fan", "photo": huge},
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, "5 MB or smaller")
        self.assertEqual(Enquiry.objects.count(), 0)

    def test_honeypot_silently_drops_spam_and_rate_limit_applies(self):
        hp = self.client.post(
            reverse("enquiries:send_list"),
            {
                "name": "Spam Bot",
                "phone": "9840100008",
                "items_text": "Buy links",
                "company_website": "http://spam.example",
            },
        )
        self.assertRedirects(hp, reverse("enquiries:done"))
        self.assertEqual(Enquiry.objects.count(), 0)

        for i in range(6):
            r = self.client.post(
                reverse("enquiries:send_list"),
                {"name": "Buyer", "phone": "9840100007", "items_text": f"Item {i}"},
            )
            self.assertRedirects(r, reverse("enquiries:done"))

        blocked = self.client.post(
            reverse("enquiries:send_list"),
            {"name": "Buyer", "phone": "9840100007", "items_text": "Item extra"},
        )
        self.assertEqual(blocked.status_code, 429)
