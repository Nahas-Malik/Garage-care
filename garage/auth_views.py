import json
from datetime import date, timedelta
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.core.mail import send_mail
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from billing.views import get_invoice_dashboard_context
from .forms import (
    GarageCareLoginForm, OwnerSignUpForm, VehicleForm,
    ServiceRecordForm, PartReplacementForm, VehicleReminderForm,
)
from .models import EmailOTP, Garage, UserProfile, Vehicle, PartReplacement, ServiceRecord

THREE_GARAGES = ['Greenline', 'Blueline', 'Pinkline']


def _ensure_three_garages():
    if Garage.objects.exists():
        return Garage.objects.all().order_by('id')
    for name in THREE_GARAGES:
        Garage.objects.get_or_create(name=name)
    return Garage.objects.all().order_by('id')


def _normalize_garage_label(name):
    cleaned = (name or '').strip()
    if cleaned.lower().endswith(' garage'):
        cleaned = cleaned[:-7].strip()
    return cleaned.title() if cleaned else 'Garage'


def _build_reminders(vehicles, replacements):
    today = date.today()
    soon_cutoff = today + timedelta(days=7)
    reminders = []

    for v in vehicles:
        next_date = getattr(v, 'next_service_date', None)
        next_km = getattr(v, 'next_service_km', None)
        cur_km = getattr(v, 'current_mileage_km', None)

        status = None
        if next_date:
            if next_date < today:
                status = 'Overdue'
            elif next_date <= soon_cutoff:
                status = 'Due Soon'
            else:
                status = 'Upcoming'
        elif next_km and cur_km is not None:
            if cur_km >= next_km:
                status = 'Overdue'
            elif (next_km - cur_km) <= 500:
                status = 'Due Soon'
            else:
                status = 'Upcoming'

        if status:
            reminders.append({
                'type': 'Repair / Service',
                'vehicle': v,
                'title': f'Repair due for {v.license_plate}',
                'due_date': next_date,
                'due_km': next_km,
                'notes': getattr(v, 'repair_notes', '') or 'Scheduled vehicle maintenance',
                'status': status,
            })

    for rep in replacements:
        if rep.next_replacement_date:
            if rep.next_replacement_date < today:
                status = 'Overdue'
            elif rep.next_replacement_date <= soon_cutoff:
                status = 'Due Soon'
            else:
                status = 'Upcoming'

            reminders.append({
                'type': 'Part Replacement',
                'vehicle': rep.vehicle,
                'title': f'{rep.part_name} ({rep.vehicle.license_plate})',
                'due_date': rep.next_replacement_date,
                'due_km': rep.mileage_km,
                'notes': rep.notes or 'Part replacement schedule',
                'status': status,
            })

    order = {'Overdue': 0, 'Due Soon': 1, 'Upcoming': 2}
    reminders.sort(key=lambda r: (order.get(r['status'], 9), r['due_date'] or date.max))
    return reminders


def home_view(request):
    garages = _ensure_three_garages()
    context = {
        'total_vehicles': Vehicle.objects.count(),
        'total_services': ServiceRecord.objects.count(),
        'total_garages': garages.count(),
    }
    return render(request, 'garage/home.html', context)


def overview_view(request):
    garages = _ensure_three_garages()
    context = {
        'total_vehicles': Vehicle.objects.count(),
        'total_services': ServiceRecord.objects.count(),
        'total_garages': garages.count(),
    }
    return render(request, 'garage/overview.html', context)


def features_view(request):
    return render(request, 'garage/features.html')


def portals_view(request):
    return render(request, 'garage/portals.html')


class GarageCareLoginView(LoginView):
    template_name = 'garage/auth/login.html'
    authentication_form = GarageCareLoginForm
    redirect_authenticated_user = False

    def get_success_url(self):
        return self.get_redirect_url() or reverse_lazy('role-dashboard')


def signin_view(request):
    return render(request, 'garage/auth/signin.html')


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('role-dashboard')
    form = OwnerSignUpForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, 'Your vehicle owner account has been created.')
        return redirect('role-dashboard')
    return render(request, 'garage/auth/signup.html', {'form': form})


def _is_admin(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, 'userprofile', None)
    return bool(profile and profile.role == UserProfile.ROLE_ADMIN)


def _is_garage_staff(user):
    profile = getattr(user, 'userprofile', None)
    return bool(profile and profile.role == UserProfile.ROLE_GARAGE and profile.garage)


def _garage_staff_required(view_func):
    @login_required
    def wrapped(request, *args, **kwargs):
        if not _is_garage_staff(request.user):
            messages.error(request, 'This action is available only to assigned garage staff.')
            return redirect('role-dashboard')
        return view_func(request, *args, **kwargs)
    return wrapped


@login_required
def role_dashboard(request):
    _ensure_three_garages()
    user = request.user
    if user.is_superuser:
        return redirect('admin-dashboard')
    profile = getattr(user, 'userprofile', None)
    if profile and profile.role == UserProfile.ROLE_OWNER:
        return redirect('owner-dashboard')
    if profile and profile.role == UserProfile.ROLE_ADMIN:
        return redirect('admin-dashboard')
    return redirect('garage-dashboard')


@login_required
def admin_dashboard(request):
    if not _is_admin(request.user):
        messages.warning(request, 'You are signed in with a non-admin account. Sign out to access Admin.')
        return redirect('role-dashboard')

    garages = _ensure_three_garages()
    vehicles = Vehicle.objects.all().select_related('garage', 'owner').order_by('-id')
    owners = User.objects.filter(
        userprofile__role=UserProfile.ROLE_OWNER,
        is_superuser=False,
    ).select_related('userprofile').order_by('username')
    replacements = PartReplacement.objects.all().select_related('vehicle', 'garage')
    services = ServiceRecord.objects.all().select_related('vehicle', 'category')
    reminders = _build_reminders(vehicles, replacements)

    grouped_bars = {}
    for g in garages:
        label = _normalize_garage_label(g.name)
        v_cnt = vehicles.filter(garage=g).count()
        s_cnt = services.filter(Q(garage=g) | Q(vehicle__garage=g)).distinct().count()
        if label not in grouped_bars:
            grouped_bars[label] = {'vehicles': 0, 'services': 0}
        grouped_bars[label]['vehicles'] += v_cnt
        grouped_bars[label]['services'] += s_cnt

    garage_names = list(grouped_bars.keys())
    garage_vehicle_counts = [grouped_bars[k]['vehicles'] for k in garage_names]
    garage_service_counts = [grouped_bars[k]['services'] for k in garage_names]
    status_counts = [
        len([r for r in reminders if r['status'] == 'Overdue']),
        len([r for r in reminders if r['status'] == 'Due Soon']),
        len([r for r in reminders if r['status'] == 'Upcoming']),
    ]
    chart_data_json = json.dumps({
        'bar_labels': garage_names,
        'bar_vehicles': garage_vehicle_counts,
        'bar_services': garage_service_counts,
        'donut_labels': ['Overdue', 'Due Soon', 'Upcoming'],
        'donut_values': status_counts,
    })

    context = {
        'dashboard_title': 'Admin overview',
        'garages': garages,
        'vehicle_count': vehicles.count(),
        'part_count': replacements.count(),
        'service_count': services.count(),
        'reminder_count': len([r for r in reminders if r['status'] in ('Overdue', 'Due Soon')]),
        'vehicles': vehicles[:8],
        'owners': owners[:20],
        'replacements': replacements[:8],
        'services': services.order_by('-service_date')[:20],
        'reminders': reminders[:15],
        'chart_data_json': chart_data_json,
        **get_invoice_dashboard_context(request.user),
    }
    return render(request, 'garage/role_dashboard.html', context)


@login_required
def vehicle_delete(request, pk):
    if not _is_admin(request.user):
        messages.error(request, 'Only administrators can delete vehicles.')
        return redirect('role-dashboard')

    if request.method != 'POST':
        return redirect('admin-dashboard')

    vehicle = get_object_or_404(Vehicle, pk=pk)
    plate = vehicle.license_plate
    vehicle.delete()
    messages.success(request, f'Vehicle {plate} has been deleted.')
    return redirect('admin-dashboard')


@login_required
def owner_delete(request, pk):
    if not _is_admin(request.user):
        messages.error(request, 'Only administrators can delete vehicle owners.')
        return redirect('role-dashboard')

    if request.method != 'POST':
        return redirect('owners-list')

    owner_user = get_object_or_404(User, pk=pk, is_superuser=False, is_staff=False)
    profile = getattr(owner_user, 'userprofile', None)
    if not profile or profile.role != UserProfile.ROLE_OWNER:
        messages.error(request, 'Selected user is not a vehicle owner.')
        return redirect('owners-list')

    username = owner_user.username
    owner_user.delete()
    messages.success(request, f'Vehicle owner "{username}" has been deleted.')
    return redirect('owners-list')


@login_required
def owners_view(request):
    if not _is_admin(request.user):
        messages.warning(request, 'Only administrators can view vehicle owners.')
        return redirect('role-dashboard')

    garages = _ensure_three_garages()
    owners = User.objects.filter(
        userprofile__role=UserProfile.ROLE_OWNER,
        is_superuser=False,
    ).select_related('userprofile').order_by('username')

    return render(request, 'garage/owners.html', {
        'dashboard_title': 'Vehicle owners',
        'garages': garages,
        'owners': owners,
    })


@login_required
def garage_dashboard(request):
    if not _is_garage_staff(request.user):
        messages.warning(request, 'You are not signed in as assigned garage staff. Sign out to switch accounts.')
        return redirect('role-dashboard')
    _ensure_three_garages()
    garage = request.user.userprofile.garage
    vehicles = Vehicle.objects.filter(garage=garage).select_related('owner').order_by('-id')
    replacements = PartReplacement.objects.filter(
        Q(garage=garage) | Q(vehicle__garage=garage)
    ).distinct().select_related('vehicle', 'garage')
    services = ServiceRecord.objects.filter(
        Q(garage=garage) | Q(vehicle__garage=garage)
    ).distinct().select_related('vehicle', 'category').order_by('-service_date')
    reminders = _build_reminders(vehicles, replacements)

    status_counts = [
        len([r for r in reminders if r['status'] == 'Overdue']),
        len([r for r in reminders if r['status'] == 'Due Soon']),
        len([r for r in reminders if r['status'] == 'Upcoming']),
    ]
    chart_data_json = json.dumps({
        'bar_labels': ['Vehicles', 'Services', 'Parts', 'Reminders'],
        'bar_vehicles': [vehicles.count(), services.count(), replacements.count(), len(reminders)],
        'bar_services': [0, 0, 0, 0],
        'donut_labels': ['Overdue', 'Due Soon', 'Upcoming'],
        'donut_values': status_counts,
    })

    return render(request, 'garage/role_dashboard.html', {
        'dashboard_title': f'{garage.name} workspace',
        'garage': garage,
        'vehicle_count': vehicles.count(),
        'part_count': replacements.count(),
        'service_count': services.count(),
        'reminder_count': len([r for r in reminders if r['status'] in ('Overdue', 'Due Soon')]),
        'vehicles': vehicles[:20],
        'replacements': replacements[:20],
        'services': services[:20],
        'reminders': reminders[:20],
        'garage_staff_view': True,
        'chart_data_json': chart_data_json,
        **get_invoice_dashboard_context(request.user),
    })


@login_required
def owner_dashboard(request):
    profile = getattr(request.user, 'userprofile', None)
    if not profile or profile.role != UserProfile.ROLE_OWNER:
        messages.warning(request, 'You are not signed in as a vehicle owner. Sign out to switch accounts.')
        return redirect('role-dashboard')
    _ensure_three_garages()
    vehicles = Vehicle.objects.filter(owner=request.user).select_related('garage')
    replacements = PartReplacement.objects.filter(vehicle__owner=request.user).select_related('vehicle', 'garage')
    services = ServiceRecord.objects.filter(vehicle__owner=request.user).select_related('vehicle', 'garage', 'category')
    reminders = _build_reminders(vehicles, replacements)

    return render(request, 'garage/role_dashboard.html', {
        'dashboard_title': 'My vehicles',
        'vehicle_count': vehicles.count(),
        'part_count': replacements.count(),
        'service_count': services.count(),
        'reminder_count': len([r for r in reminders if r['status'] in ('Overdue', 'Due Soon')]),
        'vehicles': vehicles,
        'replacements': replacements[:30],
        'services': services.order_by('-service_date')[:30],
        'reminders': reminders[:30],
        'owner_view': True,
        **get_invoice_dashboard_context(request.user),
    })


@_garage_staff_required
def vehicle_create(request):
    garage = request.user.userprofile.garage
    form = VehicleForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        vehicle = form.save(commit=False)
        vehicle.garage = garage
        vehicle.save()
        messages.success(request, f'{vehicle.license_plate} was registered to {garage.name}.')
        return redirect('garage-dashboard')
    return render(request, 'garage/form_page.html', {
        'form': form, 'page_title': 'Register vehicle',
        'page_description': f'Add a vehicle to {garage.name}.',
    })


@_garage_staff_required
def service_create(request):
    garage = request.user.userprofile.garage
    form = ServiceRecordForm(request.POST or None, garage=garage)
    if request.method == 'POST' and form.is_valid():
        service = form.save(commit=False)
        service.garage = garage
        service.save()
        messages.success(request, 'Service record saved.')
        return redirect('garage-dashboard')
    return render(request, 'garage/form_page.html', {
        'form': form, 'page_title': 'Record service',
        'page_description': 'Record completed work and service costs.',
    })


@_garage_staff_required
def replacement_create(request):
    garage = request.user.userprofile.garage
    form = PartReplacementForm(request.POST or None, garage=garage)
    if request.method == 'POST' and form.is_valid():
        replacement = form.save(commit=False)
        replacement.garage = garage
        replacement.save()
        messages.success(request, 'Part replacement saved.')
        return redirect('garage-dashboard')
    return render(request, 'garage/form_page.html', {
        'form': form, 'page_title': 'Record part replacement',
        'page_description': 'Track replaced parts, warranty and next replacement date.',
    })


@_garage_staff_required
def vehicle_reminder_update(request, pk):
    garage = request.user.userprofile.garage
    vehicle = get_object_or_404(Vehicle, pk=pk, garage=garage)
    form = VehicleReminderForm(request.POST or None, instance=vehicle)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'Repair reminder updated for {vehicle.license_plate}.')
        return redirect('garage-dashboard')
    return render(request, 'garage/form_page.html', {
        'form': form,
        'page_title': f'Set repair reminder · {vehicle.license_plate}',
        'page_description': f'Schedule when {vehicle.make} {vehicle.model} needs its next repair.',
    })


@login_required
def parts_view(request):
    _ensure_three_garages()
    user = request.user
    profile = getattr(user, 'userprofile', None)

    if _is_admin(user):
        garages = _ensure_three_garages()
        replacements = PartReplacement.objects.all().select_related('vehicle', 'garage')
        context = {
            'dashboard_title': 'Part replacement history',
            'garages': garages,
            'replacements': replacements,
        }
    elif _is_garage_staff(user):
        garage = profile.garage
        replacements = PartReplacement.objects.filter(
            Q(garage=garage) | Q(vehicle__garage=garage)
        ).distinct().select_related('vehicle', 'garage')
        context = {
            'dashboard_title': f'{garage.name} parts',
            'garage': garage,
            'replacements': replacements,
            'garage_staff_view': True,
        }
    else:
        messages.warning(request, 'Part replacement history is not available for this account.')
        return redirect('role-dashboard')

    return render(request, 'garage/parts.html', context)


@login_required
def services_view(request):
    _ensure_three_garages()
    user = request.user
    profile = getattr(user, 'userprofile', None)

    if _is_admin(user):
        garages = _ensure_three_garages()
        services = ServiceRecord.objects.all().select_related('vehicle', 'category').order_by('-service_date')
        context = {
            'dashboard_title': 'Service & repair history',
            'garages': garages,
            'services': services,
        }
    elif _is_garage_staff(user):
        garage = profile.garage
        services = ServiceRecord.objects.filter(
            Q(garage=garage) | Q(vehicle__garage=garage)
        ).distinct().select_related('vehicle', 'category').order_by('-service_date')
        context = {
            'dashboard_title': f'{garage.name} services',
            'garage': garage,
            'services': services,
            'garage_staff_view': True,
        }
    elif profile and profile.role == UserProfile.ROLE_OWNER:
        services = ServiceRecord.objects.filter(
            vehicle__owner=user
        ).select_related('vehicle', 'garage', 'category').order_by('-service_date')
        context = {
            'dashboard_title': 'My service & repair history',
            'services': services,
            'owner_view': True,
        }
    else:
        messages.warning(request, 'No role profile assigned for services.')
        return redirect('role-dashboard')

    return render(request, 'garage/services.html', context)


@login_required
def vehicles_view(request):
    _ensure_three_garages()
    user = request.user
    profile = getattr(user, 'userprofile', None)

    if _is_admin(user):
        garages = _ensure_three_garages()
        vehicles = Vehicle.objects.all().select_related('garage', 'owner').order_by('-id')
        context = {
            'dashboard_title': 'Vehicles & repair schedule',
            'garages': garages,
            'vehicles': vehicles,
        }
    elif _is_garage_staff(user):
        garage = profile.garage
        vehicles = Vehicle.objects.filter(garage=garage).select_related('owner').order_by('-id')
        context = {
            'dashboard_title': f'{garage.name} vehicles',
            'garage': garage,
            'vehicles': vehicles,
            'garage_staff_view': True,
        }
    elif profile and profile.role == UserProfile.ROLE_OWNER:
        vehicles = Vehicle.objects.filter(owner=user).select_related('garage').order_by('-id')
        context = {
            'dashboard_title': 'My vehicles',
            'vehicles': vehicles,
            'owner_view': True,
        }
    else:
        messages.warning(request, 'No role profile assigned for vehicles.')
        return redirect('role-dashboard')

    return render(request, 'garage/vehicles.html', context)


@login_required
def reminders_view(request):
    _ensure_three_garages()
    user = request.user
    profile = getattr(user, 'userprofile', None)

    if _is_admin(user):
        garages = _ensure_three_garages()
        vehicles = Vehicle.objects.all().select_related('garage', 'owner')
        replacements = PartReplacement.objects.all().select_related('vehicle', 'garage')
        reminders = _build_reminders(vehicles, replacements)
        context = {
            'dashboard_title': 'Active reminders',
            'garages': garages,
            'reminders': reminders,
        }
    elif _is_garage_staff(user):
        garage = profile.garage
        vehicles = Vehicle.objects.filter(garage=garage).select_related('owner')
        replacements = PartReplacement.objects.filter(
            Q(garage=garage) | Q(vehicle__garage=garage)
        ).distinct().select_related('vehicle', 'garage')
        reminders = _build_reminders(vehicles, replacements)
        context = {
            'dashboard_title': f'{garage.name} reminders',
            'garage': garage,
            'reminders': reminders,
            'garage_staff_view': True,
        }
    elif profile and profile.role == UserProfile.ROLE_OWNER:
        vehicles = Vehicle.objects.filter(owner=user).select_related('garage')
        replacements = PartReplacement.objects.filter(vehicle__owner=user).select_related('vehicle', 'garage')
        reminders = _build_reminders(vehicles, replacements)
        context = {
            'dashboard_title': 'My repair reminders',
            'reminders': reminders,
            'owner_view': True,
        }
    else:
        messages.warning(request, 'No role profile assigned for reminders.')
        return redirect('role-dashboard')

    return render(request, 'garage/reminders.html', context)


def logout_view(request):
    logout(request)
    return redirect('login')


class RequestOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = (request.data.get('email') or '').strip().lower()
        if not email:
            return Response(
                {'email': ['This field is required.']},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if not user:
            return Response(
                {'detail': 'No active account found with this email.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        EmailOTP.objects.filter(user=user, is_used=False).update(is_used=True)
        otp_obj = EmailOTP.objects.create(user=user)

        send_mail(
            subject='Your GarageCare Login OTP',
            message=f'Your one-time OTP is {otp_obj.code}. It expires in 5 minutes.',
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', None),
            recipient_list=[user.email],
            fail_silently=False,
        )

        return Response(
            {'detail': 'OTP sent successfully.'},
            status=status.HTTP_200_OK,
        )


class VerifyOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = (request.data.get('email') or '').strip().lower()
        code = (request.data.get('otp') or '').strip()

        if not email or not code:
            return Response(
                {'detail': 'Both email and otp are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if not user:
            return Response(
                {'detail': 'Invalid email or OTP.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        otp_obj = (
            EmailOTP.objects.filter(user=user, code=code, is_used=False)
            .order_by('-created_at')
            .first()
        )

        if not otp_obj or not otp_obj.is_valid():
            return Response(
                {'detail': 'Invalid or expired OTP.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        otp_obj.is_used = True
        otp_obj.save(update_fields=['is_used'])

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                'access': str(refresh.access_token),
                'refresh': str(refresh),
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                },
            },
            status=status.HTTP_200_OK,
        )
