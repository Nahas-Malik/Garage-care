from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    VehicleViewSet,
    PartViewSet,
    ServiceCategoryViewSet,
    ServiceRecordViewSet,
    dashboard_view,
    garage_chatbot_api,
)

router = DefaultRouter()
router.register(r'vehicles', VehicleViewSet, basename='vehicle')
router.register(r'parts', PartViewSet, basename='part')
router.register(r'service-categories', ServiceCategoryViewSet, basename='service-category')
router.register(r'service-records', ServiceRecordViewSet, basename='service-record')

urlpatterns = [
    path('dashboard/', dashboard_view, name='dashboard'),
    path('api/chatbot/', garage_chatbot_api, name='garage-chatbot-api'),
    path('', include(router.urls)),
]