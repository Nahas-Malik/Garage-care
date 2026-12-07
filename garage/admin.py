from django.contrib import admin
from .models import Garage, UserProfile, Vehicle, Part, ServiceCategory, ServiceRecord, PartReplacement

@admin.register(Garage)
class GarageAdmin(admin.ModelAdmin):
    list_display = ('name', 'contact_phone', 'created_at')
    search_fields = ('name', 'address')

@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'garage', 'phone')
    list_filter = ('role', 'garage')
    search_fields = ('user__username', 'user__email')

@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ('license_plate', 'make', 'model', 'owner_name', 'owner', 'garage')
    list_filter = ('garage',)
    search_fields = ('license_plate', 'owner_name', 'owner__username')

admin.site.register(Part)
admin.site.register(ServiceCategory)
admin.site.register(ServiceRecord)

@admin.register(PartReplacement)
class PartReplacementAdmin(admin.ModelAdmin):
    list_display = ('part_name', 'vehicle', 'garage', 'replacement_date', 'next_replacement_date', 'cost')
    list_filter = ('garage', 'replacement_date')
    search_fields = ('part_name', 'vehicle__license_plate')
