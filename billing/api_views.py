from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import Invoice
from .serializers import InvoiceSerializer
from .views import _get_scoped_invoices


class InvoiceListCreateAPIView(ListCreateAPIView):
    serializer_class = InvoiceSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return _get_scoped_invoices(self.request.user)


class InvoiceDetailAPIView(RetrieveUpdateDestroyAPIView):
    serializer_class = InvoiceSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return _get_scoped_invoices(self.request.user)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def invoice_mark_paid_api(request, pk):
    invoice = _get_scoped_invoices(request.user).filter(pk=pk).first()
    if not invoice:
        return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

    invoice.status = Invoice.Status.PAID
    if not invoice.paid_at:
        invoice.paid_at = timezone.now()
    invoice.save()
    serializer = InvoiceSerializer(invoice)
    return Response(serializer.data, status=status.HTTP_200_OK)