from django.urls import path
from . import api_views, views

app_name = "billing"

urlpatterns = [
    # Web views
    path("invoices/", views.invoice_list, name="invoice_list"),
    path("invoices/<int:pk>/", views.invoice_detail, name="invoice_detail"),
    path("invoices/<int:pk>/mark-paid/", views.invoice_mark_paid, name="invoice_mark_paid"),

    # DRF / JWT API endpoints
    path("api/invoices/", api_views.InvoiceListCreateAPIView.as_view(), name="api_invoice_list_create"),
    path("api/invoices/<int:pk>/", api_views.InvoiceDetailAPIView.as_view(), name="api_invoice_detail"),
    path("api/invoices/<int:pk>/mark-paid/", api_views.invoice_mark_paid_api, name="api_invoice_mark_paid"),
]