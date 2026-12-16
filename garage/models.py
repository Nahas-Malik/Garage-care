from datetime import date, timedelta
from django.db import models
from django.contrib.auth.models import User


class Garage(models.Model):
    name = models.CharField(max_length=100, unique=True)
    address = models.TextField(blank=True, null=True)
    contact_phone = models.CharField(max_length=20, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class UserProfile(models.Model):
    ROLE_ADMIN = 'admin'
    ROLE_GARAGE = 'garage'
    ROLE_OWNER = 'owner'
    ROLE_CHOICES = [
        (ROLE_ADMIN, 'Admin'),
        (ROLE_GARAGE, 'Garage staff'),
        (ROLE_OWNER, 'Vehicle owner'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    garage = models.ForeignKey(Garage, on_delete=models.CASCADE, null=True, blank=True)
    phone = models.CharField(max_length=15, blank=True, null=True)
    role = models.CharField(max_length=12, choices=ROLE_CHOICES, default=ROLE_GARAGE)

    def __str__(self):
        garage_name = self.garage.name if self.garage else "Super Admin / No Garage"
        return f"{self.user.username} ({garage_name})"


class Vehicle(models.Model):
    garage = models.ForeignKey(Garage, on_delete=models.CASCADE, related_name='vehicles', null=True, blank=True)
    make = models.CharField(max_length=50)
    model = models.CharField(max_length=50)
    license_plate = models.CharField(max_length=20, unique=True)
    owner_name = models.CharField(max_length=100)
    owner = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='owned_vehicles')

    # Repair & reminder tracking fields
    current_mileage_km = models.PositiveIntegerField(null=True, blank=True)
    last_service_date = models.DateField(null=True, blank=True)
    next_service_date = models.DateField(null=True, blank=True)
    next_service_km = models.PositiveIntegerField(null=True, blank=True)
    repair_notes = models.CharField(max_length=255, blank=True, default='')

    def __str__(self):
        return f"{self.make} {self.model} ({self.license_plate})"

    @property
    def reminder_status(self):
        today = date.today()
        soon_cutoff = today + timedelta(days=7)

        # Check date-based due/overdue first
        if self.next_service_date:
            if self.next_service_date < today:
                return 'Overdue'
            if self.next_service_date <= soon_cutoff:
                return 'Due Soon'

        # Check mileage-based due/overdue if both are set
        if self.next_service_km and self.current_mileage_km is not None:
            if self.current_mileage_km >= self.next_service_km:
                return 'Overdue'
            if (self.next_service_km - self.current_mileage_km) <= 500:
                return 'Due Soon'

        if self.next_service_date or self.next_service_km:
            return 'Upcoming'
        return 'Not Scheduled'


class Part(models.Model):
    garage = models.ForeignKey(Garage, on_delete=models.CASCADE, related_name='parts', null=True, blank=True)
    name = models.CharField(max_length=100)
    stock_quantity = models.PositiveIntegerField(default=0)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        garage_name = self.garage.name if self.garage else "Unassigned"
        return f"{self.name} - {garage_name}"


class ServiceCategory(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class ServiceRecord(models.Model):
    garage = models.ForeignKey(Garage, on_delete=models.CASCADE, related_name='service_records', null=True, blank=True)
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='service_records')
    category = models.ForeignKey(ServiceCategory, on_delete=SET_NULL if False else models.SET_NULL, null=True, blank=True)
    notes = models.TextField(blank=True)
    service_date = models.DateTimeField(auto_now_add=True)
    total_cost = models.DecimalField(max_digits=10, decimal_places=2)
    estimated_cost = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    def __str__(self):
        garage_name = self.garage.name if self.garage else "Unassigned"
        return f"Service for {self.vehicle} at {garage_name}"


class PartReplacement(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='part_replacements')
    garage = models.ForeignKey(Garage, on_delete=models.SET_NULL, null=True, blank=True, related_name='part_replacements')
    part_name = models.CharField(max_length=120)
    replacement_date = models.DateField()
    next_replacement_date = models.DateField(null=True, blank=True)
    mileage_km = models.PositiveIntegerField(null=True, blank=True)
    cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    warranty_until = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-replacement_date', '-created_at']

    def __str__(self):
        return f"{self.part_name} - {self.vehicle.license_plate}"
import hashlib
import secrets
from datetime import timedelta
from django.conf import settings
from django.db import models
from django.utils import timezone


class LoginMagicLink(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="magic_links",
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @classmethod
    def issue_for_user(cls, user, minutes: int = 15):
        cls.objects.filter(user=user, used_at__isnull=True).update(
            used_at=timezone.now()
        )
        raw_token = secrets.token_urlsafe(32)
        link = cls.objects.create(
            user=user,
            token_hash=cls.hash_token(raw_token),
            expires_at=timezone.now() + timedelta(minutes=minutes),
        )
        return link, raw_token

    @property
    def is_valid(self) -> bool:
        return self.used_at is None and timezone.now() < self.expires_at

    def __str__(self):
        return f"MagicLink for {self.user.username}"

import random
from datetime import timedelta
from django.conf import settings
from django.db import models
from django.utils import timezone


class EmailOTP(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='email_otps',
    )
    code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = f"{random.randint(0, 999999):06d}"
        if not self.expires_at:
            self.expires_at = timezone.now() + timedelta(minutes=5)
        super().save(*args, **kwargs)

    def is_valid(self):
        return (not self.is_used) and (timezone.now() <= self.expires_at)

    def __str__(self):
        return f"{self.user.email} - {self.code}"
