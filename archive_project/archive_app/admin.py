# admin.py
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from .models import (
    FileType, Department, DocumentCategory, SystemParameter,
    Document, Notification, DocumentCollection, AuditLog, UserProfile
)

# ============================================
# REGULAR MODEL ADMINS
# ============================================

@admin.register(FileType)
class FileTypeAdmin(admin.ModelAdmin):
    list_display = ['name', 'extension', 'icon', 'is_active', 'created_at']
    list_filter = ['is_active']
    search_fields = ['name', 'extension']
    readonly_fields = ['created_at', 'updated_at']

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ['name', 'code', 'head', 'email', 'status', 'is_active']
    list_filter = ['status', 'is_active']
    search_fields = ['name', 'code', 'head', 'email']
    readonly_fields = ['created_at', 'updated_at']

@admin.register(DocumentCategory)
class DocumentCategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'category_type', 'icon', 'parent_category', 'is_active']
    list_filter = ['category_type', 'is_active']
    search_fields = ['name', 'description']
    readonly_fields = ['created_at', 'updated_at']

@admin.register(SystemParameter)
class SystemParameterAdmin(admin.ModelAdmin):
    list_display = ['key', 'value', 'param_type', 'category', 'is_editable', 'is_active']
    list_filter = ['param_type', 'category', 'is_editable', 'is_active']
    search_fields = ['key', 'value', 'description']
    readonly_fields = ['created_at', 'updated_at']

@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ['name', 'file_type', 'folder_name', 'category', 'department', 'uploaded_by', 'uploaded_at']
    list_filter = ['file_type', 'category', 'department', 'status']
    search_fields = ['name', 'folder_name', 'data']
    readonly_fields = ['uploaded_at', 'updated_at']

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ['user', 'message', 'notification_type', 'is_read', 'created_at']
    list_filter = ['notification_type', 'is_read']
    search_fields = ['user__username', 'message']
    readonly_fields = ['created_at']

@admin.register(DocumentCollection)
class DocumentCollectionAdmin(admin.ModelAdmin):
    list_display = ['name', 'type', 'department', 'is_active']
    list_filter = ['type', 'is_active', 'department']
    search_fields = ['name', 'description']

@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ['user', 'action', 'model_name', 'object_repr', 'created_at']
    list_filter = ['action', 'model_name']
    search_fields = ['user__username', 'object_repr']
    readonly_fields = ['created_at']


# ============================================
# CUSTOM USER ADMIN WITH PROFILE HANDLING
# ============================================

class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    verbose_name_plural = 'Profile'
    max_num = 1
    
    def get_extra(self, request, obj=None, **kwargs):
        return 1
    
    def has_add_permission(self, request, obj=None):
        return True
    
    def has_delete_permission(self, request, obj=None):
        return False


class CustomUserAdmin(UserAdmin):
    inlines = (UserProfileInline,)
    
    def get_inline_instances(self, request, obj=None):
        if obj is None:
            return []
        return super().get_inline_instances(request, obj)
    
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        # Ensure profile exists for user
        UserProfile.objects.get_or_create(user=obj)
    
    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('profile')


# Unregister the default User admin and register the custom one
try:
    admin.site.unregister(User)
except admin.sites.NotRegistered:
    pass
admin.site.register(User, CustomUserAdmin)


# ============================================
# USER PROFILE ADMIN
# ============================================

@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'profile_picture_preview', 'created_at', 'updated_at']
    search_fields = ['user__username', 'user__email', 'user__first_name', 'user__last_name']
    list_filter = ['created_at']
    readonly_fields = ['created_at', 'updated_at']
    raw_id_fields = ['user']
    
    def profile_picture_preview(self, obj):
        if obj.profile_picture:
            from django.utils.html import format_html
            return format_html(
                '<img src="{}" width="50" height="50" style="border-radius: 50%; object-fit: cover;" />',
                obj.profile_picture.url
            )
        return "No image"
    profile_picture_preview.short_description = 'Profile Picture'
    
    def has_add_permission(self, request):
        return False
    
    def has_delete_permission(self, request, obj=None):
        return False


# ============================================
# ADMIN SITE CUSTOMIZATION
# ============================================

admin.site.site_header = 'Bank Archive Administration'
admin.site.site_title = 'Bank Archive Admin'
admin.site.index_title = 'Welcome to Bank Archive Admin Panel'