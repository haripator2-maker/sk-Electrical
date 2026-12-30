"""Tests for customer/staff login separation, rate limiting, and access control."""
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomerProfile, RateLimitEvent, User
from enquiries.models import Enquiry


class AccountsAndAccessControlTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shop")
        cls.staff = User.objects.create_user(
            username="shopowner",
            password="StrongStaffPassword!9",
            is_staff=True,
            is_superuser=True,
            is_customer=False,
        )

    def _register(self, name="Customer One", mobile="9876543210", password="GoodPassword!12", email=""):
        return self.client.post(
            reverse("accounts:register"),
            {
                "full_name": name,
                "mobile": mobile,
                "email": email,
                "password1": password,
                "password2": password,
            },
        )

    def test_customer_registration_normalizes_mobile_and_never_grants_staff(self):
        resp = self._register(mobile="+91 98765 43210")
        self.assertRedirects(resp, reverse("accounts:account"))
        profile = CustomerProfile.objects.get(mobile_normalized="9876543210")
        self.assertTrue(profile.user.is_customer)
        self.assertFalse(profile.user.is_staff)
        self.assertFalse(profile.user.is_superuser)

        # Model invariant blocks setting is_staff=True on customer accounts.
        profile.user.is_staff = True
        with self.assertRaises(ValidationError):
            profile.user.save()

    def test_customer_login_rejects_staff_and_supports_mobile_formats(self):
        self._register(mobile="9876543211", password="GoodPassword!12")
        self.client.post(reverse("accounts:logout"))

        resp = self.client.post(
            reverse("accounts:login"),
            {"mobile": "09876543211", "password": "GoodPassword!12"},
        )
        self.assertRedirects(resp, reverse("accounts:account"))
        self.client.post(reverse("accounts:logout"))

        # Even if a staff user somehow had a profile or tried mobile login, denied.
        bad = self.client.post(
            reverse("accounts:login"),
            {"mobile": "9940268923", "password": "StrongStaffPassword!9"},
        )
        self.assertEqual(bad.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_guest_list_not_auto_linked_on_registration_and_customers_isolated(self):
        # Guest sends list using 9840011223
        Enquiry.objects.create(
            customer=None,
            name="Guest User",
            phone="+91 98400 11223",
            items_text="Guest secret list items",
            status=Enquiry.STATUS_NEW,
        )
        # Customer A registers with the SAME mobile number
        self._register(name="Customer A", mobile="9840011223")
        acc_a = self.client.get(reverse("accounts:account"))
        self.assertNotContains(acc_a, "Guest secret list items")

        # Customer A submits list while logged in
        self.client.post(
            reverse("enquiries:send_list"),
            {"name": "Customer A", "phone": "9840011223", "items_text": "List belonging to A"},
        )
        acc_a2 = self.client.get(reverse("accounts:account"))
        self.assertContains(acc_a2, "List belonging to A")
        self.client.post(reverse("accounts:logout"))

        # Customer B registers and cannot see A's list or guest list
        self._register(name="Customer B", mobile="9840099887")
        acc_b = self.client.get(reverse("accounts:account"))
        self.assertNotContains(acc_b, "List belonging to A")
        self.assertNotContains(acc_b, "Guest secret list items")

    def test_customer_blocked_from_all_shop_admin_pages_and_actions(self):
        e = Enquiry.objects.create(
            name="Private Enquiry",
            phone="+91 98400 00001",
            items_text="Confidential material quote",
            status=Enquiry.STATUS_NEW,
        )
        self._register(name="Regular Customer", mobile="9840011111", password="GoodPassword!12")
        cust_user = User.objects.get(is_customer=True)

        for admin_url in [
            "/shop-admin/",
            "/shop-admin/enquiries/enquiry/",
            "/shop-admin/shop/product/",
            "/shop-admin/accounts/customerprofile/",
            f"/shop-admin/enquiries/enquiry/{e.pk}/change/",
        ]:
            resp = self.client.get(admin_url)
            self.assertEqual(resp.status_code, 302, f"Customer got {resp.status_code} on {admin_url}")
            self.assertIn("/shop-admin/login/", resp["Location"])

        # Direct status update POST blocked
        post_resp = self.client.post(
            f"/shop-admin/enquiry/{e.pk}/status/",
            {"status": Enquiry.STATUS_CLOSED},
        )
        self.assertEqual(post_resp.status_code, 302)
        e.refresh_from_db()
        self.assertEqual(e.status, Enquiry.STATUS_NEW)

        # Customer credentials rejected at /shop-admin/login/
        login_resp = self.client.post(
            "/shop-admin/login/",
            {"username": cust_user.username, "password": "GoodPassword!12"},
        )
        self.assertEqual(login_resp.status_code, 200)
        self.assertContains(login_resp, "Enter a valid staff username and password.")
        dashboard = self.client.get("/shop-admin/")
        self.assertEqual(dashboard.status_code, 302)

    def test_staff_login_dashboard_orders_new_first_and_resets_customer_password(self):
        old_new = Enquiry.objects.create(
            name="Older New Customer",
            phone="+91 90000 00001",
            items_text="Should appear first",
            status=Enquiry.STATUS_NEW,
        )
        newer_closed = Enquiry.objects.create(
            name="Newer Closed Customer",
            phone="+91 90000 00002",
            items_text="Should appear after",
            status=Enquiry.STATUS_CLOSED,
        )
        self._register(name="Reset Me", mobile="9840055555", password="OldPassword!12")
        profile = CustomerProfile.objects.get(mobile_normalized="9840055555")
        self.client.post(reverse("accounts:logout"))

        # Staff login page titled "Shop staff login"
        login_page = self.client.get("/shop-admin/login/")
        self.assertContains(login_page, "Shop staff login")

        resp = self.client.post(
            "/shop-admin/login/",
            {"username": "shopowner", "password": "StrongStaffPassword!9"},
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertLess(html.index("Older New Customer"), html.index("Newer Closed Customer"))
        self.assertIn("+ Add a product", html)
        self.assertIn("Change opening hours", html)
        self.assertIn("Post a holiday notice", html)

        # Reset customer password through admin view
        reset_url = f"/shop-admin/accounts/customerprofile/{profile.pk}/reset-password/"
        r = self.client.post(
            reset_url,
            {"new_password1": "NewResetPass!88", "new_password2": "NewResetPass!88"},
        )
        self.assertEqual(r.status_code, 302)
        profile.user.refresh_from_db()
        self.assertTrue(profile.user.check_password("NewResetPass!88"))
        self.assertFalse(profile.user.is_staff)
        self.assertTrue(profile.user.is_customer)

        # Quick status update from dashboard
        self.client.post(
            f"/shop-admin/enquiry/{old_new.pk}/status/",
            {"status": Enquiry.STATUS_REPLIED},
        )
        old_new.refresh_from_db()
        self.assertEqual(old_new.status, Enquiry.STATUS_REPLIED)
        self.assertEqual(newer_closed.status, Enquiry.STATUS_CLOSED)

    def test_forgot_password_shows_shop_phone(self):
        resp = self.client.get(reverse("accounts:forgot_password"))
        self.assertContains(resp, "+91 99402 68923")
        self.assertContains(resp, "wa.me/919940268923")

    def test_rate_limit_on_customer_and_staff_login(self):
        self._register(mobile="9840033333", password="GoodPassword!12")
        self.client.post(reverse("accounts:logout"))

        for _ in range(5):
            r = self.client.post(
                reverse("accounts:login"),
                {"mobile": "9840033333", "password": "WrongPassword!"},
            )
            self.assertEqual(r.status_code, 200)

        blocked = self.client.post(
            reverse("accounts:login"),
            {"mobile": "9840033333", "password": "GoodPassword!12"},
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertContains(blocked, "Too many wrong attempts", status_code=429)

        RateLimitEvent.objects.all().delete()

        for _ in range(5):
            r = self.client.post(
                "/shop-admin/login/",
                {"username": "shopowner", "password": "WrongPassword!"},
            )
            self.assertEqual(r.status_code, 200)

        staff_blocked = self.client.post(
            "/shop-admin/login/",
            {"username": "shopowner", "password": "StrongStaffPassword!9"},
        )
        self.assertEqual(staff_blocked.status_code, 429)
