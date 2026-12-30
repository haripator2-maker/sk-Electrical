from django.urls import path

from . import views

app_name = "enquiries"

urlpatterns = [
    path("send-list/", views.send_list_view, name="send_list"),
    path("send-list/sent/", views.send_list_done_view, name="done"),
    path("enquiries/<int:pk>/photo/", views.enquiry_photo_view, name="photo"),
]
