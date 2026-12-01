"""Load categories, locations and demo accounts so the system can be shown straight away.

    python manage.py seed_demo            # categories and locations only
    python manage.py seed_demo --users    # plus demo accounts (password: DemoPass2026!)
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from items.models import Category, Item, Location

CATEGORIES = [
    "Phones and electronics", "ID cards and documents", "Bags and wallets", "Keys",
    "Books and stationery", "Clothing and accessories", "Flash drives and storage",
    "Chargers and cables", "Jewellery and watches", "Other",
]
LOCATIONS = [
    "Main library", "Computer Science lab", "Lecture Theatre 1", "Lecture Theatre 2",
    "Cafeteria", "Male hostel", "Female hostel", "Sports complex", "Admin block",
    "Car park", "Campus shuttle",
]
PASSWORD = "DemoPass2026!"


class Command(BaseCommand):
    help = "Seed categories, locations and (optionally) demo users and items."

    def add_arguments(self, parser):
        parser.add_argument("--users", action="store_true", help="Also create demo users and items")

    def handle(self, *args, users=False, **options):
        for name in CATEGORIES:
            Category.objects.get_or_create(name=name)
        for name in LOCATIONS:
            Location.objects.get_or_create(name=name)
        self.stdout.write(self.style.SUCCESS("Categories and locations ready."))
        if not users:
            return

        def make(username, first, role, **extra):
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"first_name": first, "last_name": "Demo", "email": f"{username}@example.edu", "role": role, **extra},
            )
            if created:
                user.set_password(PASSWORD)
                user.save()
            return user

        admin = make("admin", "Ada", User.Role.ADMIN, is_staff=True, is_superuser=True)
        security = make("security", "Sola", User.Role.SECURITY)
        student = make("student", "Chidi", User.Role.MEMBER)
        finder = make("finder", "Amaka", User.Role.MEMBER)

        today = timezone.localdate()
        phones = Category.objects.get(name="Phones and electronics")
        lib = Location.objects.get(name="Main library")
        if not Item.objects.exists():
            Item.objects.create(
                kind=Item.Kind.LOST, title="Black Tecno Spark phone", category=phones, location=lib,
                description="Black Tecno Spark 10 with a cracked screen protector and a blue case.",
                event_date=today - timedelta(days=2), reported_by=student,
            )
            Item.objects.create(
                kind=Item.Kind.FOUND, title="Dark Tecno phone", category=phones, location=lib,
                description="Tecno smartphone in a blue cover, screen protector cracked.",
                hidden_detail="Wallpaper is a photo of a brown dog.",
                event_date=today - timedelta(days=1), reported_by=finder,
            )
        self.stdout.write(self.style.SUCCESS(
            f"Demo users ready (password {PASSWORD}): admin, security, student, finder"
        ))
