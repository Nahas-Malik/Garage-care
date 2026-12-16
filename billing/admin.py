from django.contrib import admin
from .models import Invoice


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = (
        "invoice_number",
        "vehicle",
        "garage",
        "total_amount",
        "status",
        "issued_date",
        "due_date",
    )
    list_filter = ("status", "garage", "issued_date")
    search_fields = ("invoice_number", "vehicle__license_plate", "notes")