from rest_framework import serializers
from .models import Invoice


class InvoiceSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    total_amount = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    paid_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Invoice
        fields = [
            "id",
            "invoice_number",
            "garage",
            "vehicle",
            "service_record",
            "labor_amount",
            "parts_amount",
            "tax_amount",
            "total_amount",
            "status",
            "status_display",
            "issued_date",
            "due_date",
            "paid_at",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "invoice_number",
            "total_amount",
            "paid_at",
            "created_at",
            "updated_at",
        ]