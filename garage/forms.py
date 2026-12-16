import re
from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from .models import UserProfile, Vehicle, ServiceRecord, PartReplacement, ServiceCategory


class GarageCareLoginForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={'placeholder': 'Username or email'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'placeholder': 'Password'}))

    def clean(self):
        identifier = self.data.get('username', '').strip()
        if '@' in identifier:
            match = User.objects.filter(email__iexact=identifier).first()
            if match:
                self.data = self.data.copy()
                self.data['username'] = match.username
        return super().clean()


class OwnerSignUpForm(UserCreationForm):
    email = forms.EmailField(required=True)
    phone = forms.CharField(
        max_length=10,
        required=False,
        widget=forms.TextInput(attrs={
            'type': 'tel',
            'inputmode': 'numeric',
            'pattern': '[0-9]{10}',
            'maxlength': '10',
            'placeholder': '10-digit phone number',
            'oninput': "this.value = this.value.replace(/\\D/g, '').slice(0, 10);",
        }),
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'phone', 'password1', 'password2')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def clean_phone(self):
        raw_phone = (self.cleaned_data.get('phone') or '').strip()
        if not raw_phone:
            return ''
        digits = re.sub(r'\D', '', raw_phone)
        if len(digits) != 10:
            raise forms.ValidationError('Phone number must be exactly 10 digits.')
        return digits

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
            UserProfile.objects.create(
                user=user,
                phone=self.cleaned_data.get('phone', ''),
                role=UserProfile.ROLE_OWNER,
            )
        return user


class VehicleForm(forms.ModelForm):
    class Meta:
        model = Vehicle
        fields = (
            'make', 'model', 'license_plate', 'owner_name', 'owner',
            'current_mileage_km', 'last_service_date', 'next_service_date',
            'next_service_km', 'repair_notes',
        )
        widgets = {
            'make': forms.TextInput(attrs={'placeholder': 'e.g. Toyota'}),
            'model': forms.TextInput(attrs={'placeholder': 'e.g. Innova'}),
            'license_plate': forms.TextInput(attrs={'placeholder': 'e.g. KL08AB1234'}),
            'owner_name': forms.TextInput(attrs={'placeholder': 'Vehicle owner full name'}),
            'current_mileage_km': forms.NumberInput(attrs={'min': '0', 'placeholder': 'Current odometer in km'}),
            'last_service_date': forms.DateInput(attrs={'type': 'date'}),
            'next_service_date': forms.DateInput(attrs={'type': 'date'}),
            'next_service_km': forms.NumberInput(attrs={'min': '0', 'placeholder': 'Next repair odometer in km'}),
            'repair_notes': forms.TextInput(attrs={'placeholder': 'e.g. Brake pad check or oil change'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['owner'].queryset = User.objects.filter(
            userprofile__role=UserProfile.ROLE_OWNER
        ).order_by('username')
        self.fields['owner'].required = True
        self.fields['owner'].empty_label = 'Select vehicle owner'


class ServiceRecordForm(forms.ModelForm):
    class Meta:
        model = ServiceRecord
        fields = ('vehicle', 'category', 'notes', 'total_cost', 'estimated_cost')
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Work performed, observations, etc.'}),
            'total_cost': forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
            'estimated_cost': forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
        }

    def __init__(self, *args, garage=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['vehicle'].queryset = Vehicle.objects.filter(garage=garage).order_by('license_plate')
        self.fields['category'].queryset = ServiceCategory.objects.order_by('name')
        self.fields['estimated_cost'].required = False


class PartReplacementForm(forms.ModelForm):
    class Meta:
        model = PartReplacement
        fields = (
            'vehicle', 'part_name', 'replacement_date', 'next_replacement_date',
            'mileage_km', 'cost', 'warranty_until', 'notes',
        )
        widgets = {
            'replacement_date': forms.DateInput(attrs={'type': 'date'}),
            'next_replacement_date': forms.DateInput(attrs={'type': 'date'}),
            'warranty_until': forms.DateInput(attrs={'type': 'date'}),
            'mileage_km': forms.NumberInput(attrs={'min': '0'}),
            'cost': forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, garage=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['vehicle'].queryset = Vehicle.objects.filter(garage=garage).order_by('license_plate')


class VehicleReminderForm(forms.ModelForm):
    class Meta:
        model = Vehicle
        fields = ('current_mileage_km', 'next_service_date', 'next_service_km', 'repair_notes')
        widgets = {
            'current_mileage_km': forms.NumberInput(attrs={'min': '0', 'placeholder': 'Current odometer in km'}),
            'next_service_date': forms.DateInput(attrs={'type': 'date'}),
            'next_service_km': forms.NumberInput(attrs={'min': '0', 'placeholder': 'Next repair odometer in km'}),
            'repair_notes': forms.TextInput(attrs={'placeholder': 'e.g. Full service, brake check, oil change'}),
        }