from django.contrib import admin
from django.urls import path
from garage.auth_views import (
    GarageCareLoginView,
    signup_view,
    logout_view,
    role_dashboard,
    admin_dashboard,
    garage_dashboard,
    owner_dashboard,
    vehicle_create,
    service_create,
    replacement_create,
    vehicle_reminder_update,
)
from garage.views import garage_chatbot_api

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', GarageCareLoginView.as_view(), name='login'),
    path('signup/', signup_view, name='signup'),
    path('logout/', logout_view, name='logout'),
    path('dashboard/', role_dashboard, name='role-dashboard'),
    path('dashboard/admin/', admin_dashboard, name='admin-dashboard'),
    path('dashboard/garage/', garage_dashboard, name='garage-dashboard'),
    path('dashboard/owner/', owner_dashboard, name='owner-dashboard'),
    path('dashboard/garage/vehicles/add/', vehicle_create, name='vehicle-create'),
    path('dashboard/garage/vehicles/<int:pk>/reminder/', vehicle_reminder_update, name='vehicle-reminder'),
    path('dashboard/garage/services/add/', service_create, name='service-create'),
    path('dashboard/garage/replacements/add/', replacement_create, name='replacement-create'),
    path('api/chatbot/', garage_chatbot_api, name='garage-chatbot-api'),
]