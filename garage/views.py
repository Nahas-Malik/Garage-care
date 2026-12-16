import json
from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from .models import Garage, Vehicle, Part, PartReplacement, ServiceCategory, ServiceRecord
from .serializers import (
    VehicleSerializer,
    PartSerializer,
    ServiceCategorySerializer,
    ServiceRecordSerializer,
)

DEFAULT_GARAGE_NAMES = ["Greenline", "Blueline", "Pinkline"]


def _ensure_three_garages():
    if Garage.objects.exists():
        return Garage.objects.all().order_by("id")
    for name in DEFAULT_GARAGE_NAMES:
        Garage.objects.get_or_create(name=name)
    return Garage.objects.all().order_by("id")


def _get_user_role(user):
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return "admin"
    profile = getattr(user, "userprofile", None)
    if profile and profile.role:
        return profile.role
    if _get_user_garage(user):
        return "garage"
    return "owner"


def _get_user_garage(user):
    if hasattr(user, "garage") and user.garage:
        return user.garage
    profile = getattr(user, "userprofile", None)
    return getattr(profile, "garage", None)


def _build_reminder_items(vehicles):
    today = date.today()
    soon_cutoff = today + timedelta(days=7)
    reminders = []

    for v in vehicles:
        status = getattr(v, "reminder_status", None)
        if not status:
            if v.next_service_date and v.next_service_date < today:
                status = "Overdue"
            elif v.next_service_date and v.next_service_date <= soon_cutoff:
                status = "Due Soon"
            elif v.next_service_date or v.next_service_km:
                status = "Upcoming"
            else:
                status = "Not Scheduled"

        if status in ("Overdue", "Due Soon", "Upcoming"):
            reminders.append({
                "vehicle": v,
                "status": status,
                "next_service_date": v.next_service_date,
                "next_service_km": v.next_service_km,
                "current_mileage_km": v.current_mileage_km,
                "notes": v.repair_notes,
            })

    priority = {"Overdue": 0, "Due Soon": 1, "Upcoming": 2}
    reminders.sort(key=lambda item: (
        priority.get(item["status"], 9),
        item["next_service_date"] or date.max,
    ))
    return reminders


def _get_scoped_querysets(user):
    garages = _ensure_three_garages()
    role = _get_user_role(user)

    if user.is_authenticated and role == "admin":
        vehicles = Vehicle.objects.all()
        parts = PartReplacement.objects.all()
        records = ServiceRecord.objects.all()
        scope_label = "All Garages (Admin)"
    elif user.is_authenticated and role == "garage":
        garage = _get_user_garage(user)
        garages = Garage.objects.filter(pk=garage.pk) if garage else Garage.objects.none()
        vehicles = Vehicle.objects.filter(garage=garage) if garage else Vehicle.objects.none()
        parts = PartReplacement.objects.filter(Q(garage=garage) | Q(vehicle__garage=garage)).distinct() if garage else PartReplacement.objects.none()
        records = ServiceRecord.objects.filter(Q(garage=garage) | Q(vehicle__garage=garage)).distinct() if garage else ServiceRecord.objects.none()
        scope_label = f"{garage.name}" if garage else "Garage Workspace"
    elif user.is_authenticated and role == "owner":
        vehicles = Vehicle.objects.filter(
            Q(owner=user) | Q(owner_name__iexact=user.get_full_name()) | Q(owner_name__iexact=user.username)
        ).distinct()
        parts = PartReplacement.objects.filter(vehicle__in=vehicles)
        records = ServiceRecord.objects.filter(vehicle__in=vehicles)
        scope_label = "Your Vehicles"
    else:
        garages = Garage.objects.none()
        vehicles = Vehicle.objects.none()
        parts = PartReplacement.objects.none()
        records = ServiceRecord.objects.none()
        scope_label = "Guest"

    return role, garages, vehicles, parts, records, scope_label


@login_required
def reminders_view(request):
    role, garages, vehicles, _, _, scope_label = _get_scoped_querysets(request.user)
    reminders = _build_reminder_items(vehicles)

    context = {
        "user_role": role,
        "owner_view": role == "owner",
        "garages": garages if role == "admin" else None,
        "reminders": reminders,
        "scope_label": scope_label,
    }
    return render(request, "garage/reminders.html", context)


@login_required
@require_POST
def garage_chatbot_api(request):
    try:
        payload = json.loads(request.body)
        msg = (payload.get("message") or "").strip().lower()
    except json.JSONDecodeError:
        return JsonResponse({"reply": "Invalid JSON payload."}, status=400)

    if not msg:
        return JsonResponse({
            "reply": "Ask me about vehicles, reminders, service records, parts, expenses, or how to use GarageCare."
        })

    _, garages, vehicles, parts, records, scope_label = _get_scoped_querysets(request.user)
    reminders = _build_reminder_items(vehicles)
    overdue_count = sum(1 for r in reminders if r["status"] == "Overdue")
    due_soon_count = sum(1 for r in reminders if r["status"] == "Due Soon")

    if any(word in msg for word in ["hi", "hello", "hey"]):
        reply = (
            f"Hello {request.user.username}! You're currently scoped to {scope_label}.\n"
            f"Summary: {vehicles.count()} vehicles, {records.count()} services, {parts.count()} part replacements, "
            f"and {overdue_count + due_soon_count} urgent reminders."
        )
    elif "reminder" in msg or "overdue" in msg or "due" in msg:
        if reminders:
            top_items = [
                f"{r['vehicle']} — {r['status']} ({r['next_service_date'] or 'km-based'})"
                for r in reminders[:4]
            ]
            reply = (
                f"Reminders in {scope_label} ({overdue_count} Overdue, {due_soon_count} Due Soon):\n• "
                + "\n• ".join(top_items)
            )
        else:
            reply = f"No active or upcoming service reminders in {scope_label}."
    elif "vehicle" in msg or "car" in msg or "fleet" in msg:
        v_list = [str(v) for v in vehicles[:6]]
        details = "\n• " + "\n• ".join(v_list) if v_list else " None registered yet."
        reply = f"Vehicles in {scope_label}: {vehicles.count()}.{details}"
    elif "service" in msg or "repair" in msg or "cost" in msg or "expense" in msg:
        total_cost = records.aggregate(total=Coalesce(Sum("total_cost"), Decimal("0.00")))["total"]
        reply = f"Service records in {scope_label}: {records.count()} (Total billed: ₹{total_cost})."
    elif "part" in msg or "warranty" in msg or "replacement" in msg:
        p_list = [f"{p.part_name} ({p.vehicle.license_plate})" for p in parts[:5]]
        details = "\n• " + "\n• ".join(p_list) if p_list else " None logged yet."
        reply = f"Part replacements in {scope_label}: {parts.count()}.{details}"
    elif "garage" in msg or "branch" in msg or "line" in msg:
        names = ", ".join(g.name for g in garages) or "No garages found"
        reply = f"GarageCare branches available in your view: {names}."
    elif "how" in msg and ("vehicle" in msg or "register" in msg or "add" in msg):
        reply = (
            "To register a vehicle:\n"
            "1. Open your Garage Workspace (/dashboard/garage/).\n"
            "2. Click '+ Register Vehicle'.\n"
            "3. Select the owner, enter mileage, service dates, and notes, then save."
        )
    elif "how" in msg and ("service" in msg or "log" in msg):
        reply = (
            "To log a service record:\n"
            "1. Click '+ Log Service' on your Garage Workspace.\n"
            "2. Pick the vehicle and category, add work notes, and enter estimated and total costs."
        )
    else:
        reply = (
            f"I checked {scope_label}. Try asking:\n"
            "• 'Show vehicles'\n"
            "• 'Overdue reminders'\n"
            "• 'Service records & cost'\n"
            "• 'Part replacements'\n"
            "• 'How to register a vehicle'"
        )

    return JsonResponse({"reply": reply})


class VehicleViewSet(viewsets.ModelViewSet):
    serializer_class = VehicleSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Vehicle.objects.all()
        garage = _get_user_garage(user)
        if garage:
            return Vehicle.objects.filter(garage=garage)
        return Vehicle.objects.filter(owner=user)

    def perform_create(self, serializer):
        user = self.request.user
        garage = serializer.validated_data.get("garage") or _get_user_garage(user)
        serializer.save(garage=garage)


class PartViewSet(viewsets.ModelViewSet):
    serializer_class = PartSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Part.objects.all()
        garage = _get_user_garage(user)
        if garage:
            return Part.objects.filter(garage=garage)
        return Part.objects.none()

    def perform_create(self, serializer):
        garage = _get_user_garage(self.request.user)
        serializer.save(garage=garage)


class ServiceCategoryViewSet(viewsets.ModelViewSet):
    queryset = ServiceCategory.objects.all()
    serializer_class = ServiceCategorySerializer
    permission_classes = [IsAuthenticated]


class ServiceRecordViewSet(viewsets.ModelViewSet):
    serializer_class = ServiceRecordSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return ServiceRecord.objects.all()
        garage = _get_user_garage(user)
        if garage:
            return ServiceRecord.objects.filter(garage=garage)
        return ServiceRecord.objects.filter(vehicle__owner=user)

    def perform_create(self, serializer):
        user = self.request.user
        garage = _get_user_garage(user)
        vehicle = serializer.validated_data.get("vehicle")
        if not user.is_superuser and garage and vehicle and vehicle.garage != garage:
            raise ValidationError({"vehicle": "This vehicle does not belong to your garage."})
        target_garage = garage or (vehicle.garage if vehicle else None)
        serializer.save(garage=target_garage)


def dashboard_view(request):
    user = request.user
    role, garages, vehicles, parts, records, _ = _get_scoped_querysets(user)

    total_service_cost = records.aggregate(
        total=Coalesce(Sum("total_cost"), Decimal("0.00"))
    )["total"]

    per_garage_expenses = []
    total_saved = Decimal("0.00")

    for garage in garages:
        g_records = records.filter(Q(garage=garage) | Q(vehicle__garage=garage)).distinct()
        g_vehicles = vehicles.filter(garage=garage)
        g_cost = g_records.aggregate(
            total=Coalesce(Sum("total_cost"), Decimal("0.00"))
        )["total"]

        g_saved = Decimal("0.00")
        for rec in g_records:
            est = getattr(rec, "estimated_cost", None)
            if est is not None and rec.total_cost is not None:
                diff = est - rec.total_cost
                if diff > Decimal("0.00"):
                    g_saved += diff

        total_saved += g_saved
        g_reminders = _build_reminder_items(g_vehicles)
        due_or_overdue_count = sum(
            1 for r in g_reminders if r["status"] in ("Overdue", "Due Soon")
        )

        per_garage_expenses.append({
            "garage": garage,
            "vehicle_count": g_vehicles.count(),
            "service_count": g_records.count(),
            "reminder_alert_count": due_or_overdue_count,
            "total_cost": g_cost,
            "saved_amount": g_saved,
        })

    reminders = _build_reminder_items(vehicles)
    urgent_reminders = [r for r in reminders if r["status"] in ("Overdue", "Due Soon")]

    context = {
        "user_role": role,
        "garage_count": garages.count(),
        "vehicle_count": vehicles.count(),
        "part_count": parts.count(),
        "service_record_count": records.count(),
        "category_count": ServiceCategory.objects.count(),
        "reminder_count": len(urgent_reminders),
        "garages": garages,
        "vehicles": vehicles,
        "parts": parts,
        "records": records,
        "reminders": reminders,
        "urgent_reminders": urgent_reminders,
        "total_service_cost": total_service_cost,
        "total_saved": total_saved,
        "per_garage_expenses": per_garage_expenses,
    }
    return render(request, "garage/dashboard.html", context)
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone
from .models import LoginMagicLink


def request_magic_link(request):
    from django.shortcuts import redirect
    User = get_user_model()
    if request.user.is_authenticated:
        return redirect("role-dashboard")

    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        user = User.objects.filter(email__iexact=email, is_active=True).first()

        if user:
            _, raw_token = LoginMagicLink.issue_for_user(user, minutes=15)
            path = reverse("verify_magic_link", args=[raw_token])
            magic_url = request.build_absolute_uri(path)
            send_mail(
                subject="Your GarageCare One-Time Sign-In Link",
                message=(
                    f"Hello {user.username},\n\n"
                    f"Use this one-time link to sign in to GarageCare (valid for 15 minutes):\n"
                    f"{magic_url}\n\n"
                    f"If you did not request this, you can safely ignore this email."
                ),
                from_email=None,
                recipient_list=[user.email],
            )

        messages.success(
            request,
            "If an active account exists with that email, a one-time sign-in link has been sent.",
        )
        return redirect("request_magic_link")

    return render(request, "garage/request_magic_link.html")


def verify_magic_link(request, token):
    from django.shortcuts import redirect
    token_hash = LoginMagicLink.hash_token(token)
    link = (
        LoginMagicLink.objects.select_related("user")
        .filter(token_hash=token_hash)
        .first()
    )

    if not link or not link.is_valid or not link.user.is_active:
        messages.error(request, "This sign-in link is invalid, already used, or expired.")
        return redirect("request_magic_link")

    link.used_at = timezone.now()
    link.save(update_fields=["used_at"])

    login(request, link.user)
    messages.success(request, f"Welcome back, {link.user.username}!")
    return redirect("role-dashboard")
