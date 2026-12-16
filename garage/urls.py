from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import auth_views
from .views import (
    VehicleViewSet,
    PartViewSet,
    ServiceCategoryViewSet,
    ServiceRecordViewSet,
    dashboard_view,
    garage_chatbot_api,
    reminders_view,
)

router = DefaultRouter()
router.register(r'vehicles', VehicleViewSet, basename='vehicle')
router.register(r'parts', PartViewSet, basename='part')
router.register(r'service-categories', ServiceCategoryViewSet, basename='service-category')
router.register(r'service-records', ServiceRecordViewSet, basename='service-record')

urlpatterns = [
    path('overview/', auth_views.overview_view, name='overview'),
    path('features/', auth_views.features_view, name='features'),
    path('portals/', auth_views.portals_view, name='portals'),
    path('dashboard/', dashboard_view, name='dashboard'),
    path('reminders/', reminders_view, name='reminders-list'),
    path('api/chatbot/', garage_chatbot_api, name='garage-chatbot-api'),
    path('', include(router.urls)),
]