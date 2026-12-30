from django.urls import path

from . import views

app_name = "shop"

urlpatterns = [
    path("", views.home_view, name="home"),
    path("products/", views.products_view, name="products"),
    path("products/category/<slug:slug>/", views.category_detail_view, name="category_detail"),
    path("products/<slug:slug>/", views.product_detail_view, name="product_detail"),
    path("about/", views.about_view, name="about"),
    path("contact/", views.contact_view, name="contact"),
    path("photo-credits/", views.photo_credits_view, name="photo_credits"),
    path("og-image.png", views.og_image_view, name="og_image"),
    path("favicon.ico", views.favicon_view, name="favicon_ico"),
    path("robots.txt", views.robots_txt_view, name="robots_txt"),
]
