from decimal import Decimal
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from .models import Invoice


def _get_scoped_invoices(user):
    qs = (
        Invoice.objects.select_related("garage", "vehicle", "service_record")
        .order_by("-issued_date", "-id")
    )
    role = getattr(user, "role", None)

    # Admin / superuser sees all invoices
    if user.is_superuser or role == "admin":
        return qs

    # Garage staff sees only invoices belonging to their assigned garage
    if role == "garage" or hasattr(user, "garage") or hasattr(user, "managed_garage"):
        if hasattr(user, "garage") and user.garage is not None:
            return qs.filter(garage=user.garage)
        if hasattr(user, "managed_garage") and user.managed_garage is not None:
            return qs.filter(garage=user.managed_garage)
        return qs.none()

    # Vehicle owner sees only invoices for vehicles linked to their owner profile/account
    if role == "owner":
        vehicle_model = Invoice._meta.get_field("vehicle").related_model
        if hasattr(vehicle_model, "owner"):
            owner_field = vehicle_model._meta.get_field("owner")
            if getattr(owner_field, "related_model", None) and hasattr(owner_field.related_model, "user"):
                return qs.filter(vehicle__owner__user=user)
            return qs.filter(vehicle__owner=user)
        return qs.none()

    return qs.none()


def get_invoice_dashboard_context(user):
    scoped_invoices = _get_scoped_invoices(user)
    totals = scoped_invoices.aggregate(
        total_billed=Sum("total_amount"),
    )
    return {
        "billing_invoice_count": scoped_invoices.count(),
        "billing_paid_count": scoped_invoices.filter(status=Invoice.Status.PAID).count(),
        "billing_open_count": scoped_invoices.exclude(status=Invoice.Status.PAID).count(),
        "billing_total_billed": totals["total_billed"] or Decimal("0.00"),
    }


@login_required
def invoice_list(request):
    invoices = list(_get_scoped_invoices(request.user))
    total_billed = sum(
        (inv.total_amount or Decimal("0.00") for inv in invoices),
        Decimal("0.00"),
    )
    return render(
        request,
        "billing/invoice_list.html",
        {
            "invoices": invoices,
            "total_billed": total_billed,
            "active_nav": "invoices",
        },
    )


@login_required
def invoice_detail(request, pk):
    invoice = get_object_or_404(_get_scoped_invoices(request.user), pk=pk)
    return render(
        request,
        "billing/invoice_detail.html",
        {
            "invoice": invoice,
            "active_nav": "invoices",
        },
    )


@login_required
def invoice_mark_paid(request, pk):
    if request.method != "POST":
        return HttpResponseForbidden("POST required.")
    invoice = get_object_or_404(_get_scoped_invoices(request.user), pk=pk)
    invoice.status = Invoice.Status.PAID
    if not invoice.paid_at:
        invoice.paid_at = timezone.now()
    invoice.save()
    return redirect("billing:invoice_detail", pk=invoice.pk)