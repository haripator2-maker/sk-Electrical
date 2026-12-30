from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register_view, name="register"),
    path("login/", views.customer_login_view, name="login"),
    path("logout/", views.customer_logout_view, name="logout"),
    path("account/", views.account_view, name="account"),
    path("forgot-password/", views.forgot_password_view, name="forgot_password"),
]
