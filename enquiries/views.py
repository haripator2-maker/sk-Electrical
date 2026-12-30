"""Send Your List views and strictly authorized private photo serving."""
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from accounts.security import (
    get_client_ip,
    is_rate_limited,
    record_rate_limit_hit,
)

from .forms import SendListForm
from .models import Enquiry


def send_list_view(request):
    initial = {}
    if request.user.is_authenticated and request.user.is_customer:
        profile = request.user.customer_profile
        initial = {
            "name": profile.full_name,
            "phone": profile.mobile_normalized,
        }

    ip = get_client_ip(request)
    if request.method == "POST":
        if is_rate_limited("send_list_ip", ip):
            messages.error(
                request,
                "You have sent several lists recently. Please wait a few minutes or call/WhatsApp us directly.",
            )
            form = SendListForm(initial=initial)
            return render(
                request, "enquiries/send_list.html", {"form": form}, status=429
            )

        form = SendListForm(request.POST, request.FILES)
        if form.is_valid():
            if form.cleaned_data.get("company_website"):
                # Honeypot hit: silently pretend success without saving.
                return redirect("enquiries:done")

            enquiry = form.save(commit=False)
            if request.user.is_authenticated and request.user.is_customer:
                enquiry.customer = request.user
            enquiry.status = Enquiry.STATUS_NEW
            enquiry.save()

            record_rate_limit_hit("send_list_ip", ip)
            request.session["last_enquiry_id"] = enquiry.pk
            return redirect("enquiries:done")
    else:
        form = SendListForm(initial=initial)

    return render(request, "enquiries/send_list.html", {"form": form})


def send_list_done_view(request):
    last_id = request.session.get("last_enquiry_id")
    return render(request, "enquiries/send_list_done.html", {"enquiry_id": last_id})


def enquiry_photo_view(request, pk: int):
    """Serve private enquiry photo ONLY to staff or the owning customer."""
    if not request.user.is_authenticated:
        raise Http404("Not found")

    enquiry = get_object_or_404(Enquiry, pk=pk)
    if not enquiry.photo:
        raise Http404("Not found")

    is_owner = (
        request.user.is_customer
        and enquiry.customer_id is not None
        and enquiry.customer_id == request.user.id
    )
    if not (request.user.is_staff or is_owner):
        raise Http404("Not found")

    root = Path(settings.PRIVATE_UPLOADS_ROOT).resolve()
    try:
        file_path = Path(enquiry.photo.path).resolve()
        file_path.relative_to(root)
    except (ValueError, OSError):
        raise Http404("Not found")

    if not file_path.is_file():
        raise Http404("Not found")

    response = FileResponse(file_path.open("rb"), content_type="image/webp")
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store, max-age=0"
    response["Content-Disposition"] = f'inline; filename="enquiry-{enquiry.pk}-list.webp"'
    return response
