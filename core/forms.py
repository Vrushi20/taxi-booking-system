import re

from django import forms
from django.contrib.auth.hashers import make_password
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import AdminProfile, User as CustomerUser


class AdminRegistrationForm(UserCreationForm):
    """Registration form with Django's built-in password validation."""

    full_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    profile_image = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(
            attrs={"accept": "image/png,image/jpeg,image/webp"}
        ),
    )

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_profile_image(self):
        image = self.cleaned_data.get("profile_image")
        if image and image.size > 2 * 1024 * 1024:
            raise forms.ValidationError("Choose an image smaller than 2 MB.")
        return image

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if AdminProfile.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An admin account already uses this email.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data["full_name"].strip()
        user.email = self.cleaned_data["email"].strip()
        user.is_staff = True

        if commit:
            user.save()
            AdminProfile.objects.create(
                user=user,
                full_name=self.cleaned_data["full_name"].strip(),
                email=self.cleaned_data["email"].strip(),
                profile_image=self.cleaned_data.get("profile_image"),
            )
        return user


class ProfileImageForm(forms.Form):
    profile_image = forms.ImageField(
        label="Choose a profile image",
        widget=forms.ClearableFileInput(
            attrs={"class": "form-control", "accept": "image/png,image/jpeg,image/webp"}
        ),
    )

    def clean_profile_image(self):
        image = self.cleaned_data["profile_image"]
        if image.size > 2 * 1024 * 1024:
            raise forms.ValidationError("Choose an image smaller than 2 MB.")
        return image


class CustomerUserForm(forms.ModelForm):
    password = forms.CharField(
        required=False,
        max_length=128,
        min_length=8,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Required for a new user. Leave blank when editing to keep the current password.",
    )

    class Meta:
        model = CustomerUser
        fields = ("name", "email", "mobile")
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Full name"}),
            "email": forms.EmailInput(attrs={"placeholder": "name@example.com"}),
            "mobile": forms.TextInput(attrs={"placeholder": "+1 555 0100"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        matches = CustomerUser.objects.filter(email__iexact=email)
        if self.instance.pk:
            matches = matches.exclude(pk=self.instance.pk)
        if matches.exists():
            raise forms.ValidationError("A user with this email address already exists.")
        return email

    def clean_mobile(self):
        mobile = self.cleaned_data["mobile"].strip()
        matches = CustomerUser.objects.filter(mobile=mobile)
        if self.instance.pk:
            matches = matches.exclude(pk=self.instance.pk)
        if matches.exists():
            raise forms.ValidationError("A user with this mobile number already exists.")
        return mobile

    def clean(self):
        cleaned_data = super().clean()
        if not self.instance.pk and not cleaned_data.get("password"):
            self.add_error("password", "Enter a password for this user.")
        return cleaned_data

    def save(self, commit=True):
        customer = super().save(commit=False)
        raw_password = self.cleaned_data.get("password")
        if raw_password:
            customer.password = make_password(raw_password)
        if commit:
            customer.save()
        return customer


class PublicUserRegistrationForm(CustomerUserForm):
    """Public sign-up form that maps the requested phone field to User.mobile."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["mobile"].label = "Phone number"
        self.fields["mobile"].widget.input_type = "tel"
        self.fields["mobile"].widget.attrs.update(
            {"autocomplete": "tel", "placeholder": "+91 98765 43210"}
        )
        self.fields["password"].help_text = "Use at least 8 characters. Your password is stored securely."
        self.fields["password"].widget.attrs.update({"required": True, "minlength": 8, "maxlength": 128})

    def clean_mobile(self):
        mobile = super().clean_mobile()
        digits = re.sub(r"\D", "", mobile)
        if not re.fullmatch(r"\+?[0-9][0-9\s().-]*", mobile) or not 7 <= len(digits) <= 15:
            raise forms.ValidationError("Enter a valid phone number with 7 to 15 digits.")
        return mobile


class CustomerLoginForm(forms.Form):
    email = forms.EmailField(
        label="Email address",
        widget=forms.EmailInput(
            attrs={"class": "form-control", "autocomplete": "email", "placeholder": "name@example.com"}
        ),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={"class": "form-control", "autocomplete": "current-password", "placeholder": "Password"}
        )
    )


class PasswordResetRequestForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "Email address"})
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].widget.attrs["class"] = "form-control"


class PasswordResetConfirmForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "Email address"})
    )
    otp = forms.CharField(
        label="One-time code",
        min_length=6,
        max_length=6,
        widget=forms.TextInput(
            attrs={"autocomplete": "one-time-code", "inputmode": "numeric", "placeholder": "6-digit code"}
        ),
    )
    new_password = forms.CharField(
        label="New password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    confirm_password = forms.CharField(
        label="Confirm new password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_otp(self):
        otp = self.cleaned_data["otp"]
        if not otp.isdigit():
            raise forms.ValidationError("Enter the six-digit code from the server email output.")
        return otp

    def clean_new_password(self):
        password = self.cleaned_data["new_password"]
        if self.user:
            try:
                validate_password(password, user=self.user)
            except ValidationError as error:
                raise forms.ValidationError(error.messages)
        return password

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("new_password")
        confirmation = cleaned_data.get("confirm_password")
        if password and confirmation and password != confirmation:
            self.add_error("confirm_password", "The passwords do not match.")
        return cleaned_data
