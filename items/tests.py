from datetime import timedelta

from django.core import mail
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .matching import score, similarity
from .models import AuditLog, Category, Claim, Item, Location


class Base(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.phones = Category.objects.create(name="Phones")
        self.bags = Category.objects.create(name="Bags")
        self.lib = Location.objects.create(name="Library")
        self.caf = Location.objects.create(name="Cafeteria")
        self.owner = self.user("owner")
        self.finder = self.user("finder")
        self.thief = self.user("thief")
        self.security = self.user("security", role=User.Role.SECURITY)
        self.admin = self.user("boss", role=User.Role.ADMIN)

    def user(self, name, role=User.Role.MEMBER):
        return User.objects.create_user(name, f"{name}@example.edu", "Str0ngPass!word", role=role, first_name=name.title())

    def item(self, kind, title, desc, reporter, cat=None, loc=None, days_ago=1, **kw):
        return Item.objects.create(
            kind=kind, title=title, description=desc, reported_by=reporter,
            category=cat or self.phones, location=loc or self.lib,
            event_date=self.today - timedelta(days=days_ago),
            hidden_detail=kw.pop("hidden", "wallpaper is a brown dog" if kind == "found" else ""), **kw,
        )

    def login(self, user):
        self.client.force_login(user)


class MatchingTests(Base):
    def test_similar_wording_scores_high(self):
        self.assertGreater(similarity("black tecno spark phone", "dark tecno spark"), 0.3)

    def test_matching_pairs_differently_worded_reports(self):
        lost = self.item("lost", "Black Tecno Spark phone", "blue case, cracked screen protector", self.owner, days_ago=2)
        found = self.item("found", "Dark Tecno phone", "Tecno in blue cover, protector cracked", self.finder)
        self.assertGreaterEqual(score(lost, found), 50)

    def test_unrelated_items_score_low(self):
        lost = self.item("lost", "Black Tecno phone", "blue case", self.owner, days_ago=2)
        found = self.item("found", "Red backpack", "contains maths textbooks", self.finder, cat=self.bags, loc=self.caf, days_ago=0)
        self.assertLess(score(lost, found), 50)

    def test_found_before_loss_gets_no_date_points(self):
        lost = self.item("lost", "Keys", "two keys", self.owner, days_ago=1)
        early = self.item("found", "Keys", "two keys", self.finder, days_ago=10)
        same_day = self.item("found", "Keys", "two keys", self.finder, days_ago=1)
        self.assertGreater(score(lost, same_day), score(lost, early))


class ReportingTests(Base):
    def test_found_report_notifies_matching_owner_without_leaking_secret(self):
        self.item("lost", "Black Tecno Spark phone", "blue case cracked protector", self.owner, days_ago=2)
        self.login(self.finder)
        resp = self.client.post(reverse("items:report", args=["found"]), {
            "title": "Dark Tecno Spark", "category": self.phones.pk, "location": self.lib.pk,
            "event_date": self.today.isoformat(), "description": "Tecno phone blue cover cracked protector",
            "hidden_detail": "wallpaper is a brown dog",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("owner@example.edu", mail.outbox[0].to)
        self.assertNotIn("brown dog", mail.outbox[0].body)
        self.assertTrue(AuditLog.objects.filter(action="item.reported_found").exists())

    def test_found_item_requires_hidden_detail(self):
        self.login(self.finder)
        resp = self.client.post(reverse("items:report", args=["found"]), {
            "title": "Wallet", "category": self.bags.pk, "location": self.lib.pk,
            "event_date": self.today.isoformat(), "description": "brown wallet",
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Item.objects.exists())

    def test_future_date_rejected(self):
        self.login(self.owner)
        resp = self.client.post(reverse("items:report", args=["lost"]), {
            "title": "Wallet", "category": self.bags.pk, "location": self.lib.pk,
            "event_date": (self.today + timedelta(days=3)).isoformat(), "description": "brown wallet",
        })
        self.assertContains(resp, "cannot be in the future")

    def test_hidden_detail_not_shown_to_ordinary_users(self):
        found = self.item("found", "Tecno phone", "blue cover", self.finder)
        self.login(self.thief)
        self.assertNotContains(self.client.get(reverse("items:detail", args=[found.pk])), "brown dog")
        self.login(self.security)
        self.assertContains(self.client.get(reverse("items:detail", args=[found.pk])), "brown dog")

    def test_lost_reports_private_to_owner_and_staff(self):
        lost = self.item("lost", "Tecno phone", "blue case", self.owner)
        self.login(self.thief)
        self.assertEqual(self.client.get(reverse("items:detail", args=[lost.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("items:lost_list")).status_code, 403)

    def test_pages_need_login(self):
        resp = self.client.get(reverse("items:found_list"))
        self.assertEqual(resp.status_code, 302)


class ClaimFlowTests(Base):
    def setUp(self):
        super().setUp()
        self.found = self.item("found", "Tecno phone", "blue cover", self.finder)

    def claim(self, user):
        self.login(user)
        self.client.post(reverse("items:claim", args=[self.found.pk]), {
            "identifying_details": "wallpaper of my dog", "where_when_lost": "library, Monday",
        })
        return Claim.objects.filter(claimant=user).latest("created_at")

    def review(self, claim, decision, note=""):
        self.login(self.security)
        return self.client.post(reverse("items:claim_review", args=[claim.pk]), {"decision": decision, "note": note})

    def test_full_happy_path(self):
        c = self.claim(self.owner)
        self.found.refresh_from_db()
        self.assertEqual(self.found.status, Item.Status.CLAIM_PENDING)

        mail.outbox.clear()
        self.review(c, "approve")
        c.refresh_from_db()
        self.assertEqual(c.status, Claim.Status.APPROVED)
        code = mail.outbox[0].body.split("Collection code: ")[1][:6]

        self.login(self.security)
        self.client.post(reverse("items:collect", args=[c.pk]), {"code": code})
        c.refresh_from_db(); self.found.refresh_from_db()
        self.assertEqual(c.status, Claim.Status.COLLECTED)
        self.assertEqual(c.released_by, self.security)
        self.assertEqual(self.found.status, Item.Status.RETURNED)
        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertTrue({"claim.submitted", "claim.approved", "claim.collected"} <= actions)

    def test_code_is_not_stored_in_plain_text(self):
        c = self.claim(self.owner)
        self.review(c, "approve")
        code = mail.outbox[-1].body.split("Collection code: ")[1][:6]
        c.refresh_from_db()
        self.assertNotIn(code, c.code_hash)
        self.assertEqual(len(c.code_hash), 64)

    def test_wrong_codes_lock_the_claim(self):
        c = self.claim(self.owner)
        self.review(c, "approve")
        code = mail.outbox[-1].body.split("Collection code: ")[1][:6]
        self.login(self.security)
        for _ in range(5):
            self.client.post(reverse("items:collect", args=[c.pk]), {"code": "AAAAAA"})
        self.client.post(reverse("items:collect", args=[c.pk]), {"code": code})
        c.refresh_from_db()
        self.assertEqual(c.status, Claim.Status.APPROVED)  # correct code refused once locked
        self.assertTrue(AuditLog.objects.filter(action="claim.code_failed").count() >= 5)

    def test_reissued_code_invalidates_old_one(self):
        c = self.claim(self.owner)
        self.review(c, "approve")
        old = mail.outbox[-1].body.split("Collection code: ")[1][:6]
        self.login(self.owner)
        resp = self.client.post(reverse("items:reveal_code", args=[c.pk]))
        new = resp.context["new_code"]
        c.refresh_from_db()
        self.assertFalse(c.check_code(old) and old != new)
        self.assertTrue(c.check_code(new))

    def test_approval_rejects_competing_claims(self):
        genuine = self.claim(self.owner)
        fake = self.claim(self.thief)
        self.review(genuine, "approve")
        fake.refresh_from_db()
        self.assertEqual(fake.status, Claim.Status.REJECTED)

    def test_reject_requires_reason_and_reopens_item(self):
        c = self.claim(self.thief)
        resp = self.review(c, "reject")
        self.assertContains(resp, "give a reason")
        self.review(c, "reject", "Details did not match")
        self.found.refresh_from_db()
        self.assertEqual(self.found.status, Item.Status.OPEN)

    def test_finder_cannot_claim_own_item(self):
        self.login(self.finder)
        self.assertEqual(self.client.get(reverse("items:claim", args=[self.found.pk])).status_code, 403)

    def test_members_cannot_review_or_release(self):
        c = self.claim(self.owner)
        self.login(self.thief)
        self.assertEqual(self.client.get(reverse("items:claim_review", args=[c.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("items:collect", args=[c.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("items:claim_detail", args=[c.pk])).status_code, 403)

    def test_staff_cannot_review_own_claim(self):
        own = self.item("found", "Umbrella", "black", self.finder)
        self.login(self.security)
        self.client.post(reverse("items:claim", args=[own.pk]), {"identifying_details": "x", "where_when_lost": "y"})
        c = Claim.objects.get(claimant=self.security)
        self.assertEqual(self.client.get(reverse("items:claim_review", args=[c.pk])).status_code, 403)


class HoldingAndAuditTests(Base):
    def test_holding_period_expiry_and_disposal(self):
        old = self.item("found", "Water bottle", "green", self.finder, days_ago=90)
        old.holding_until = self.today - timedelta(days=1)
        old.save()
        call_command("process_holding", stdout=open("/dev/null", "w"))
        old.refresh_from_db()
        self.assertEqual(old.status, Item.Status.EXPIRED)
        self.login(self.admin)
        self.client.post(reverse("items:dispose", args=[old.pk]), {"outcome": "donated"})
        old.refresh_from_db()
        self.assertEqual(old.status, Item.Status.DONATED)

    def test_audit_log_is_append_only(self):
        entry = AuditLog.objects.create(action="test")
        entry.detail = "tampered"
        with self.assertRaises(PermissionDenied):
            entry.save()
        with self.assertRaises(PermissionDenied):
            entry.delete()

    def test_audit_log_admin_only(self):
        self.login(self.security)
        self.assertEqual(self.client.get(reverse("items:audit_log")).status_code, 403)
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("items:audit_log")).status_code, 200)


class StudentGuideTests(Base):
    def test_journey_moves_with_the_claim(self):
        lost = self.item("lost", "Tecno phone", "blue case cracked protector", self.owner, days_ago=2)
        found = self.item("found", "Tecno phone", "blue cover cracked protector", self.finder)
        self.login(self.owner)
        resp = self.client.get(reverse("items:detail", args=[lost.pk]))
        self.assertEqual(resp.context["journey"]["current"]["key"], "matched")
        # Claim form pre-selects the matching lost report
        resp = self.client.get(reverse("items:claim", args=[found.pk]))
        self.assertEqual(resp.context["form"].initial["lost_report"], lost.pk)
        self.client.post(reverse("items:claim", args=[found.pk]), {
            "identifying_details": "dog wallpaper", "where_when_lost": "library", "lost_report": lost.pk})
        resp = self.client.get(reverse("items:detail", args=[lost.pk]))
        self.assertEqual(resp.context["journey"]["current"]["key"], "claimed")

    def test_first_visit_shows_tour(self):
        self.login(self.owner)
        self.assertContains(self.client.get(reverse("items:dashboard")), "data-auto")
        self.item("lost", "Keys", "two keys", self.owner)
        self.assertNotContains(self.client.get(reverse("items:dashboard")), "data-auto")

    def test_staff_pages_need_security_role(self):
        self.login(self.owner)
        for name in ["staff_home", "shelf", "review_queue", "reports"]:
            self.assertEqual(self.client.get(reverse(f"items:{name}")).status_code, 403, name)

    def test_review_page_shows_private_detail_and_signals(self):
        lost = self.item("lost", "Tecno phone", "blue case", self.owner, days_ago=2)
        found = self.item("found", "Tecno phone", "blue cover", self.finder)
        claim = Claim.objects.create(found_item=found, lost_report=lost, claimant=self.owner,
                                     identifying_details="dog wallpaper", where_when_lost="library")
        self.login(self.security)
        resp = self.client.get(reverse("items:claim_review", args=[claim.pk]))
        self.assertContains(resp, "brown dog")
        self.assertIsNotNone(resp.context["match_score"])

    def test_guide_page_is_public(self):
        self.assertContains(self.client.get(reverse("items:how")), "How lost and found works")


class SmokeTests(Base):
    def test_every_page_renders(self):
        found = self.item("found", "Phone", "blue", self.finder)
        lost = self.item("lost", "Phone", "blue", self.owner)
        self.login(self.admin)
        for name, args in [("home", []), ("dashboard", []), ("found_list", []), ("lost_list", []),
                           ("detail", [found.pk]), ("detail", [lost.pk]), ("review_queue", []),
                           ("expired", []), ("audit_log", []), ("reports", []),
                           ("report", ["lost"]), ("report", ["found"]), ("how", []), ("staff_home", []), ("shelf", [])]:
            self.assertEqual(self.client.get(reverse(f"items:{name}", args=args)).status_code, 200, name)
        self.client.logout()
        for name in ["accounts:login", "accounts:register", "items:home"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_registration(self):
        resp = self.client.post(reverse("accounts:register"), {
            "username": "newstudent", "first_name": "New", "last_name": "Student",
            "email": "new@example.edu", "phone": "", "password1": "Campus#Secure2026", "password2": "Campus#Secure2026",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(User.objects.filter(username="newstudent", role=User.Role.MEMBER).exists())
