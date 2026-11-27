import random
from datetime import timedelta
from functools import wraps

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth import get_user_model
from django.contrib.auth import login as auth_login
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    AdminRegistrationForm,
    CustomerLoginForm,
    CustomerUserForm,
    ProfileImageForm,
    PublicUserRegistrationForm,
    PasswordResetConfirmForm,
    PasswordResetRequestForm,
)
from .models import Driver, PasswordResetOTP, User as CustomerUser


class AdminLoginView(LoginView):
    """Manual staff login using Django's built-in authentication."""

    template_name = "core/admin_login.html"
    redirect_authenticated_user = True
    next_page = reverse_lazy("core:dashboard")

    def form_valid(self, form):
        # Keep the login restricted to staff/admin accounts.
        if not form.get_user().is_staff:
            form.add_error(None, "This account does not have staff access.")
            return self.form_invalid(form)
        return super().form_valid(form)


@login_required
def dashboard(request):
    profile = getattr(request.user, "admin_profile", None)
    display_name = (
        profile.full_name.strip()
        if profile and profile.full_name.strip()
        else request.user.get_full_name().strip() or request.user.get_username()
    )
    initials = "".join(part[0] for part in display_name.split()[:2]).upper()
    return render(
        request,
        "core/dashboard.html",
        {
            "admin_profile": profile,
            "display_name": display_name,
            "admin_initials": initials,
            "profile_image_form": ProfileImageForm(),
        },
    )


@login_required
@require_POST
def update_profile_image(request):
    profile = getattr(request.user, "admin_profile", None)
    form = ProfileImageForm(request.POST, request.FILES)
    if not profile:
        messages.error(request, "Your administrator profile could not be found.")
    elif form.is_valid():
        profile.profile_image = form.cleaned_data["profile_image"]
        profile.save(update_fields=["profile_image"])
        messages.success(request, "Your profile image has been updated.")
    else:
        messages.error(request, form.errors.get("profile_image", ["Choose a valid image."])[0])
    return redirect("core:dashboard")


def _module_placeholder(request, module_name, module_title, description):
    return render(
        request,
        "core/module_placeholder.html",
        {
            "module_name": module_name,
            "module_title": module_title,
            "description": description,
        },
    )


@staff_member_required(login_url="core:admin_login")
def drivers(request):
    search_query = request.GET.get("q", "").strip()
    driver_list = Driver.objects.all()
    if search_query:
        driver_list = driver_list.filter(
            Q(name__icontains=search_query)
            | Q(email__icontains=search_query)
            | Q(license_number__icontains=search_query)
            | Q(mobile__icontains=search_query)
        )
    return render(
        request,
        "core/drivers.html",
        {"drivers": driver_list, "search_query": search_query},
    )


@staff_member_required(login_url="core:admin_login")
def driver_detail(request, pk):
    driver = get_object_or_404(Driver, pk=pk)
    return render(
        request,
        "core/driver_detail.html",
        {"driver": driver, "booking_history": []},
    )


@staff_member_required(login_url="core:admin_login")
def driver_delete(request, pk):
    driver = get_object_or_404(Driver, pk=pk)
    if request.method == "POST":
        driver_name = driver.name
        driver.delete()
        messages.success(request, f"{driver_name} was removed from the driver list.")
        return redirect("core:drivers")
    return render(request, "core/driver_confirm_delete.html", {"driver": driver})


@staff_member_required(login_url="core:admin_login")
def users(request):
    search_query = request.GET.get("q", "").strip()
    user_list = CustomerUser.objects.all()
    if search_query:
        user_list = user_list.filter(
            Q(name__icontains=search_query)
            | Q(email__icontains=search_query)
        )
    return render(
        request,
        "core/users.html",
        {"users": user_list, "search_query": search_query},
    )


@staff_member_required(login_url="core:admin_login")
def user_create(request):
    form = CustomerUserForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        customer = form.save()
        messages.success(request, f"{customer.name} was added to the user list.")
        return redirect("core:user_detail", pk=customer.pk)
    return render(
        request,
        "core/user_form.html",
        {"form": form, "page_title": "Add user", "is_edit": False},
    )


@staff_member_required(login_url="core:admin_login")
def user_detail(request, pk):
    customer = get_object_or_404(CustomerUser, pk=pk)
    return render(request, "core/user_detail.html", {"customer": customer})


@staff_member_required(login_url="core:admin_login")
def user_edit(request, pk):
    customer = get_object_or_404(CustomerUser, pk=pk)
    form = CustomerUserForm(request.POST or None, instance=customer)
    if request.method == "POST" and form.is_valid():
        customer = form.save()
        messages.success(request, f"{customer.name}'s details were updated.")
        return redirect("core:user_detail", pk=customer.pk)
    return render(
        request,
        "core/user_form.html",
        {"form": form, "page_title": "Edit user", "is_edit": True, "customer": customer},
    )


@staff_member_required(login_url="core:admin_login")
def user_delete(request, pk):
    customer = get_object_or_404(CustomerUser, pk=pk)
    if request.method == "POST":
        customer_name = customer.name
        customer.delete()
        messages.success(request, f"{customer_name} was deleted.")
        return redirect("core:users")
    return render(request, "core/user_confirm_delete.html", {"customer": customer})


def user_register(request):
    form = PublicUserRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        customer = form.save()
        messages.success(request, f"Your account for {customer.name} has been created.")
        return redirect("core:user_register")
    return render(request, "core/user_register.html", {"form": form})


def customer_login_required(view_func):
    @wraps(view_func)
    def wrapped_view(request, *args, **kwargs):
        customer_id = request.session.get("customer_user_id")
        customer = CustomerUser.objects.filter(pk=customer_id).first() if customer_id else None
        if customer is None:
            request.session.pop("customer_user_id", None)
            return redirect("core:user_login")
        request.customer_user = customer
        return view_func(request, *args, **kwargs)

    return wrapped_view


def customer_login(request):
    form = CustomerLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        customer = (
            CustomerUser.objects.filter(email__iexact=form.cleaned_data["email"].strip())
            .first()
        )
        if customer and customer.check_password(form.cleaned_data["password"]):
            request.session.cycle_key()
            request.session["customer_user_id"] = customer.pk
            return redirect("core:user_dashboard")
        form.add_error(None, "The email or password is incorrect.")
    return render(request, "core/user_login.html", {"form": form})


@customer_login_required
def customer_dashboard(request):
    return render(request, "core/user_dashboard.html", {"customer": request.customer_user})


@require_POST
def customer_logout(request):
    request.session.pop("customer_user_id", None)
    return redirect("core:user_login")


@login_required
def bookings(request):
    return _module_placeholder(
        request, "bookings", "Bookings", "Ride requests and booking status will be managed here."
    )


def admin_register(request):
    """Create a staff login and its custom admin profile record."""
    if request.user.is_authenticated:
        return redirect("core:dashboard")

    form = AdminRegistrationForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
        auth_login(request, user)
        return redirect("core:dashboard")

    return render(request, "core/admin_register.html", {"form": form})


def forgot_password(request):
    form = PasswordResetRequestForm(request.POST or None)
    submitted = False

    if request.method == "POST" and form.is_valid():
        submitted = True
        email = form.cleaned_data["email"].strip()
        admin_user = (
            get_user_model()
            .objects.filter(email__iexact=email, is_staff=True, is_active=True)
            .order_by("pk")
            .first()
        )

        # Keep the response the same whether or not the email belongs to an account.
        if admin_user:
            otp = str(random.randint(100000, 999999))
            now = timezone.now()
            PasswordResetOTP.objects.update_or_create(
                user=admin_user,
                defaults={
                    "otp_hash": make_password(otp),
                    "created_at": now,
                    "expires_at": now + timedelta(minutes=10),
                    "attempts": 0,
                },
            )
            send_mail(
                subject="RideDesk password reset code",
                message=(
                    f"Your RideDesk password reset code is {otp}. "
                    "It expires in 10 minutes. If you did not request this, ignore this email."
                ),
                from_email=None,
                recipient_list=[email],
            )

    return render(request, "core/forgot_password.html", {"form": form, "submitted": submitted})


def reset_password(request):
    email = request.POST.get("email", "").strip()
    admin_user = None
    if email:
        admin_user = (
            get_user_model()
            .objects.filter(email__iexact=email, is_staff=True)
            .order_by("pk")
            .first()
        )

    form = PasswordResetConfirmForm(
        request.POST or None,
        user=admin_user,
        initial={"email": email},
    )
    if request.method == "POST" and form.is_valid():
        if not admin_user or not admin_user.is_active:
            form.add_error(None, "The email or reset code is invalid or has expired.")
        else:
            reset_record = PasswordResetOTP.objects.filter(user=admin_user).first()
            if not reset_record or reset_record.expires_at <= timezone.now():
                if reset_record:
                    reset_record.delete()
                form.add_error("otp", "This code is invalid or expired. Request a new code.")
            elif reset_record.attempts >= 5:
                reset_record.delete()
                form.add_error("otp", "Too many attempts. Request a new code and try again.")
            elif not check_password(form.cleaned_data["otp"], reset_record.otp_hash):
                reset_record.attempts += 1
                reset_record.save(update_fields=["attempts"])
                form.add_error("otp", "That code is incorrect. Check the server email output and try again.")
            else:
                with transaction.atomic():
                    user = admin_user
                    user.set_password(form.cleaned_data["new_password"])
                    user.save(update_fields=["password"])
                    reset_record.delete()
                return render(request, "core/reset_password.html", {"form": None, "complete": True})

    return render(request, "core/reset_password.html", {"form": form, "complete": False})


@require_POST
def admin_logout(request):
    logout(request)
    return redirect("core:admin_login")
