from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "role", "email_verified", "is_active", "is_staff")
    list_filter = ("role", "email_verified", "is_active", "is_staff", "is_superuser")
    fieldsets = UserAdmin.fieldsets + (("ZENOBEGLOBE", {"fields": ("role", "email_verified")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("ZENOBEGLOBE", {"fields": ("role",)}),)
