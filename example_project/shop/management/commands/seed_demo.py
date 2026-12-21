"""Fill the demo shop with a large, deterministic data set (no third-party faker).

The same ``--seed`` gives the same rows, with dates relative to the day of the run.
Primary keys are assigned here (MySQL does not return them from ``bulk_create``),
then the database sequences are reset so that the admin can add rows afterwards.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from typing import TYPE_CHECKING, Any

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import connection, transaction
from django.utils import timezone
from django.utils.text import slugify
from PIL import Image, ImageDraw, ImageFont

from shop.models import Category, Customer, Order, OrderLine, Product

if TYPE_CHECKING:
    from argparse import ArgumentParser
    from datetime import datetime

BATCH = 5_000
DAYS = 365
CENTS = Decimal("0.01")
VIP_SHARE = 0.06

FIRST_NAMES = [
    "Ada",
    "Aïcha",
    "Alan",
    "Amara",
    "Ana",
    "Awa",
    "Bintou",
    "Carlos",
    "Chen",
    "Chloé",
    "Daniel",
    "Eitan",
    "Emma",
    "Fatou",
    "Grace",
    "Hana",
    "Ibrahim",
    "Inès",
    "Jonas",
    "Kofi",
    "Koffi",
    "Léa",
    "Linus",
    "Lucía",
    "Mamadou",
    "Margaret",
    "Mariam",
    "Mateo",
    "Mei",
    "Moussa",
    "Nadia",
    "Noah",
    "Nour",
    "Olivia",
    "Omar",
    "Ousmane",
    "Priya",
    "Rachel",
    "Salif",
    "Sofia",
    "Tariq",
    "Yaw",
    "Yuki",
    "Zara",
]
LAST_NAMES = [
    "Adjoua",
    "Bamba",
    "Brou",
    "Coulibaly",
    "Diallo",
    "Diop",
    "Doumbia",
    "Fofana",
    "Garcia",
    "Hopper",
    "Johnson",
    "Kamara",
    "Keita",
    "Koné",
    "Kouadio",
    "Kouassi",
    "Lovelace",
    "Martin",
    "Mensah",
    "Müller",
    "N'Guessan",
    "Nakamura",
    "Ndiaye",
    "Okafor",
    "Ouattara",
    "Rossi",
    "Sangaré",
    "Silva",
    "Smith",
    "Touré",
    "Traoré",
    "Turing",
    "Yao",
    "Yeo",
    "Zhang",
]
CITIES = (
    "Abidjan",
    "Accra",
    "Bamako",
    "Berlin",
    "Bouaké",
    "Dakar",
    "Lagos",
    "Lisbon",
    "Lyon",
    "Montréal",
    "Nairobi",
    "Paris",
    "Tokyo",
    "Yamoussoukro",
)
CATEGORIES = (
    "Books",
    "Clothing",
    "Electronics",
    "Garden",
    "Groceries",
    "Health",
    "Home",
    "Music",
    "Office",
    "Sports",
    "Toys",
    "Travel",
)
ADJECTIVES = [
    "Classic",
    "Compact",
    "Deluxe",
    "Eco",
    "Essential",
    "Mini",
    "Modern",
    "Pro",
    "Smart",
    "Solar",
    "Ultra",
    "Vintage",
]
NOUNS = [
    "Bag",
    "Bottle",
    "Cable",
    "Chair",
    "Desk",
    "Headset",
    "Kettle",
    "Lamp",
    "Mug",
    "Notebook",
    "Speaker",
    "Watch",
]
CATEGORY_COLOURS = (
    "#2f5bea",
    "#0f766e",
    "#b45309",
    "#15803d",
    "#be123c",
    "#7c3aed",
    "#0369a1",
    "#a16207",
    "#4d7c0f",
    "#c2410c",
    "#9d174d",
    "#334155",
)
"""One flat colour per category, in the order of ``CATEGORIES``."""
IMAGE_SIZE = 160
NO_IMAGE_EVERY = 20
"""One product in 20 has no image, to show the empty cell."""
ORDER_STATUSES = (("pending", 8), ("paid", 32), ("shipped", 52), ("cancelled", 8))
PRODUCT_STATUSES = (("published", 80), ("draft", 12), ("archived", 8))


@dataclass
class _Rows:
    """Rows waiting for ``bulk_create``, with the next primary key."""

    model: type[Any]
    next_pk: int = 1
    pending: list[Any] = field(default_factory=list)


class Command(BaseCommand):
    """``python manage.py seed_demo [--orders N] [--seed S] [--reset]``."""

    help = "Fill the demo shop with deterministic data (100,000 orders by default)."

    def add_arguments(self, parser: ArgumentParser) -> None:
        """Declare the options."""
        parser.add_argument("--orders", type=int, default=100_000)
        parser.add_argument("--customers", type=int, default=20_000)
        parser.add_argument("--products", type=int, default=2_000)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--reset", action="store_true", help="Delete the shop's rows first.")

    def handle(self, *args: str, **options: Any) -> None:  # noqa: ANN401 - Django's options
        """Create the rows."""
        if min(options["orders"], options["customers"], options["products"]) < 1:
            message = "--orders, --customers and --products must be positive."
            raise CommandError(message)
        if Order.objects.exists() and not options["reset"]:
            message = "The shop already has data: pass --reset to replace it."
            raise CommandError(message)
        rng = random.Random(options["seed"])  # noqa: S311 - demo data, not cryptography
        now = timezone.now().replace(microsecond=0)
        with transaction.atomic():
            if options["reset"]:
                self._reset()
            categories = self._categories()
            images = _draw_images(categories)
            products = self._products(rng, categories, images, options["products"], now)
            customers = self._customers(rng, options["customers"], now)
            self._orders(rng, customers, products, options["orders"], now)
            self._reset_sequences()
        self.stdout.write(self.style.SUCCESS(f"Created {options['orders']:,} orders."))

    @staticmethod
    def _reset() -> None:
        for model in (OrderLine, Order, Product, Customer, Category):
            model.objects.all().delete()

    @staticmethod
    def _categories() -> list[Category]:
        rows = [
            Category(pk=index, name=name, slug=slugify(name))
            for index, name in enumerate(CATEGORIES, start=1)
        ]
        return Category.objects.bulk_create(rows)

    @staticmethod
    def _products(
        rng: random.Random,
        categories: list[Category],
        images: dict[tuple[int, str], str],
        count: int,
        now: datetime,
    ) -> list[tuple[int, Decimal]]:
        rows = []
        for pk in range(1, count + 1):
            price = Decimal(rng.randint(199, 49_900)) / 100
            # Same draws, in the same order, as before images: the data set is unchanged.
            adjective, noun = rng.choice(ADJECTIVES), rng.choice(NOUNS)
            category = rng.choice(categories)
            rows.append(
                Product(
                    pk=pk,
                    name=f"{adjective} {noun} {pk}",
                    sku=f"SKU-{pk:06d}",
                    category=category,
                    image="" if pk % NO_IMAGE_EVERY == 0 else images[category.pk, noun],
                    price=price,
                    stock=rng.randint(0, 500),
                    status=_weighted(rng, PRODUCT_STATUSES),
                    released_on=(now - timedelta(days=rng.randint(0, 3 * DAYS))).date(),
                )
            )
        Product.objects.bulk_create(rows, batch_size=BATCH)
        return [(row.pk, row.price) for row in rows]

    def _customers(self, rng: random.Random, count: int, now: datetime) -> list[int]:
        rows = []
        for pk in range(1, count + 1):
            first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
            rows.append(
                Customer(
                    pk=pk,
                    first_name=first,
                    last_name=last,
                    email=f"{slugify(first)}.{slugify(last)}.{pk}@example.com",
                    city=rng.choice(CITIES),
                    is_vip=rng.random() < VIP_SHARE,
                    created_at=_past(rng, now, 2 * DAYS),
                )
            )
        Customer.objects.bulk_create(rows, batch_size=BATCH)
        self.stdout.write(f"Created {count:,} customers.")
        return [row.pk for row in rows]

    def _orders(
        self,
        rng: random.Random,
        customers: list[int],
        products: list[tuple[int, Decimal]],
        count: int,
        now: datetime,
    ) -> None:
        orders, lines = _Rows(Order), _Rows(OrderLine)
        for pk in range(1, count + 1):
            order_lines = [
                _line(rng, pk, products, lines) for _ in range(rng.choice((1, 1, 2, 2, 3, 4)))
            ]
            total = sum((line.quantity * line.unit_price for line in order_lines), Decimal(0))
            orders.pending.append(
                Order(
                    pk=pk,
                    customer_id=rng.choice(customers),
                    placed_at=_past(rng, now, DAYS, growth=True),
                    status=_weighted(rng, ORDER_STATUSES),
                    total=total.quantize(CENTS),
                )
            )
            lines.pending += order_lines
            if len(orders.pending) >= BATCH or pk == count:
                self._flush(orders, lines, pk, count)

    def _flush(self, orders: _Rows, lines: _Rows, done: int, count: int) -> None:
        Order.objects.bulk_create(orders.pending, batch_size=BATCH)
        OrderLine.objects.bulk_create(lines.pending, batch_size=BATCH)
        orders.pending.clear()
        lines.pending.clear()
        self.stdout.write(f"  {done:,} / {count:,} orders")

    @staticmethod
    def _reset_sequences() -> None:
        models = [Category, Customer, Product, Order, OrderLine]
        with connection.cursor() as cursor:
            for statement in connection.ops.sequence_reset_sql(no_style(), models):
                cursor.execute(statement)


def _draw_images(categories: list[Category]) -> dict[tuple[int, str], str]:
    """Write one flat PNG per category and noun (its initial), and return their names."""
    font = ImageFont.load_default(size=IMAGE_SIZE // 2)
    names = {}
    for category, colour in zip(categories, CATEGORY_COLOURS, strict=True):
        for noun in NOUNS:
            image = Image.new("RGB", (IMAGE_SIZE, IMAGE_SIZE), colour)
            centre = IMAGE_SIZE / 2
            ImageDraw.Draw(image).text((centre, centre), noun[0], "#ffffff", font, anchor="mm")
            buffer = BytesIO()
            image.save(buffer, "PNG", optimize=True)
            name = f"products/{category.slug}-{noun.lower()}.png"
            default_storage.delete(name)
            names[category.pk, noun] = default_storage.save(name, ContentFile(buffer.getvalue()))
    return names


def _weighted(rng: random.Random, choices: tuple[tuple[str, int], ...]) -> str:
    values, weights = zip(*choices, strict=True)
    return rng.choices(values, weights=weights)[0]


def _past(rng: random.Random, now: datetime, days: int, *, growth: bool = False) -> datetime:
    """Pick a moment in the last ``days`` days; with ``growth``, recent days are busier."""
    # 1 - sqrt(u) has a linear density: twice the average today, none a year ago.
    fraction = 1 - math.sqrt(rng.random()) if growth else rng.random()
    return now - timedelta(seconds=int(fraction * days * 86_400))


def _line(
    rng: random.Random, order_pk: int, products: list[tuple[int, Decimal]], lines: _Rows
) -> OrderLine:
    product_pk, price = rng.choice(products)
    line = OrderLine(
        pk=lines.next_pk,
        order_id=order_pk,
        product_id=product_pk,
        quantity=rng.randint(1, 4),
        unit_price=price,
    )
    lines.next_pk += 1
    return line
