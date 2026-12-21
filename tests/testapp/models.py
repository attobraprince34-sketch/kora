"""Models covering the cases Kora's introspection and features must handle."""

from django.db import models


class Category(models.Model):
    """Small lookup table, registered with ``search_fields``."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True)

    class Meta:
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class Customer(models.Model):
    """Has an ``auto_now_add`` date and searchable text fields."""

    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    is_vip = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.first_name} {self.last_name}"


class Product(models.Model):
    """Choices, boolean, numeric fields, a FK and a date-only field."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    name = models.CharField(max_length=200)
    sku = models.CharField(max_length=32, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    price = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    released_on = models.DateField(null=True, blank=True)

    def __str__(self) -> str:
        return self.name


class Order(models.Model):
    """Date field without a well-known name; customised admin."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        SHIPPED = "shipped", "Shipped"
        CANCELLED = "cancelled", "Cancelled"

    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="orders")
    placed_at = models.DateTimeField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Order #{self.pk}"


class OrderLine(models.Model):
    """Two FKs, only edited inline in real projects."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="+")
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self) -> str:
        return f"{self.quantity} x {self.product_id}"


class Supplier(models.Model):
    """Never registered in the admin."""

    name = models.CharField(max_length=100)

    def __str__(self) -> str:
        return self.name


class Shipment(models.Model):
    """FK to an unregistered model, and a FK restricted by ``limit_choices_to``."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="shipments",
        limit_choices_to=~models.Q(status="pending"),
    )
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, null=True, blank=True)
    shipped_on = models.DateField()

    def __str__(self) -> str:
        return f"Shipment #{self.pk}"


class Brand(models.Model):
    """Two image fields: Kora shows the first one by default."""

    name = models.CharField(max_length=100)
    logo = models.ImageField(upload_to="brands/", blank=True)
    banner = models.ImageField(upload_to="banners/", blank=True)

    def __str__(self) -> str:
        return self.name


class BrandPhoto(models.Model):
    """A gallery edited inline on the brand: an image in an inline form."""

    brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="photos/")
    caption = models.CharField(max_length=100, blank=True)

    def __str__(self) -> str:
        return self.caption or self.image.name


class Tag(models.Model):
    """No date field at all."""

    label = models.CharField(max_length=50, unique=True)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self) -> str:
        return self.label
