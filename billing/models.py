from decimal import Decimal
from django.db import models
from django.utils import timezone


class Invoice(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PAID = "PAID", "Paid"
        OVERDUE = "OVERDUE", "Overdue"

    invoice_number = models.CharField(max_length=32, unique=True)
    garage = models.ForeignKey(
        "garage.Garage",
        on_delete=models.CASCADE,
        related_name="invoices",
    )
    vehicle = models.ForeignKey(
        "garage.Vehicle",
        on_delete=models.CASCADE,
        related_name="invoices",
    )
    service_record = models.OneToOneField(
        "garage.ServiceRecord",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoice",
    )
    labor_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    parts_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    issued_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.invoice_number:
            last_id = Invoice.objects.order_by("-id").values_list("id", flat=True).first() or 0
            self.invoice_number = f"INV-{last_id + 1001:05d}"

        self.total_amount = (
            (self.labor_amount or Decimal("0.00"))
            + (self.parts_amount or Decimal("0.00"))
            + (self.tax_amount or Decimal("0.00"))
        )

        if self.status == self.Status.PAID and self.paid_at is None:
            self.paid_at = timezone.now()
        elif self.status != self.Status.PAID:
            self.paid_at = None

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.invoice_number} - {self.vehicle} ({self.get_status_display()})"