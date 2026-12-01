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
    ("Phones and electronics", "smartphone"), ("ID cards and documents", "id-card"),
    ("Bags and wallets", "backpack"), ("Keys", "key-round"), ("Books and stationery", "book-open"),
    ("Clothing and accessories", "shirt"), ("Flash drives and storage", "usb"),
    ("Chargers and cables", "plug"), ("Jewellery and watches", "watch"), ("Other", "package"),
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
        for name, icon in CATEGORIES:
            Category.objects.update_or_create(name=name, defaults={"icon": icon})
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
        cat = {c.name: c for c in Category.objects.all()}
        loc = {l.name: l for l in Location.objects.all()}
        if not Item.objects.exists():
            Item.objects.create(
                kind=Item.Kind.LOST, title="Black Tecno Spark phone", category=cat["Phones and electronics"],
                location=loc["Main library"], reported_by=student, event_date=today - timedelta(days=2),
                description="Black Tecno Spark 10 with a cracked screen protector and a blue case.",
            )
            found = [
                ("Dark Tecno phone", "Phones and electronics", "Main library", 1,
                 "Tecno smartphone in a blue cover, screen protector cracked.", "Wallpaper is a photo of a brown dog."),
                ("Student ID card", "ID cards and documents", "Cafeteria", 1,
                 "Laminated student ID card on a green lanyard.", "Surname starts with O; 200 level."),
                ("32GB flash drive", "Flash drives and storage", "Computer Science lab", 2,
                 "Silver SanDisk flash drive with a red keyring.", "Has a folder called FYP_final_v3."),
                ("Navy blue backpack", "Bags and wallets", "Lecture Theatre 1", 3,
                 "Navy backpack, two zip pockets, slightly worn straps.", "Contains a CSC 301 textbook and a calculator."),
                ("Bunch of keys", "Keys", "Male hostel", 4,
                 "Three keys on a ring with a small torch.", "One key is painted red."),
                ("Casio scientific calculator", "Books and stationery", "Lecture Theatre 2", 5,
                 "Casio fx-991ES Plus calculator with a cover.", "Initials A.O. scratched on the back."),
                ("Laptop charger", "Chargers and cables", "Main library", 6,
                 "HP laptop charger, blue tip.", "Cable is taped with black tape near the plug."),
                ("Silver wristwatch", "Jewellery and watches", "Sports complex", 7,
                 "Silver analogue watch with a metal strap.", "Engraved 'Happy 21st' on the back."),
            ]
            for title, c, l, days, desc, secret in found:
                Item.objects.create(
                    kind=Item.Kind.FOUND, title=title, category=cat[c], location=loc[l],
                    event_date=today - timedelta(days=days), description=desc,
                    hidden_detail=secret, reported_by=finder,
                )
        self.stdout.write(self.style.SUCCESS(
            f"Demo users ready (password {PASSWORD}): admin, security, student, finder"
        ))
