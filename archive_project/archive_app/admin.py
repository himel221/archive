from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django.utils.html import format_html

from .models import (AuditLog, Department, DepartmentAccess, Document, DocumentCategory, DocumentCollection, FileType, Folder,
                     LoginLog, Notification, Role, SystemParameter, UserProfile)


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ['name', 'code', 'level', 'is_system', 'is_active', 'user_count']
    list_filter = ['is_system', 'is_active']
    search_fields = ['name', 'code']
    readonly_fields = ['created_at', 'updated_at']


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


@admin.register(Folder)
class FolderAdmin(admin.ModelAdmin):
    list_display = ['name', 'department', 'category', 'parent_folder', 'is_active', 'created_by', 'created_at']
    list_filter = ['department', 'is_active']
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
    list_display = ['name', 'file_type', 'folder_name', 'category', 'department', 'status', 'is_confidential',
                    'uploaded_by', 'uploaded_at']
    list_filter = ['file_type', 'category', 'department', 'status', 'is_confidential']
    search_fields = ['name', 'folder_name', 'data']
    readonly_fields = ['uploaded_at', 'updated_at', 'view_count', 'download_count']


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


@admin.register(DepartmentAccess)
class DepartmentAccessAdmin(admin.ModelAdmin):
    list_display = ['user', 'department', 'state', 'expires_at', 'granted_by', 'granted_at', 'revoked_at']
    list_filter = ['department']
    search_fields = ['user__username', 'reason']
    raw_id_fields = ['user', 'granted_by', 'revoked_by']


class ReadOnlyAdmin(admin.ModelAdmin):
    """Audit records are immutable - no add/change/delete from the admin."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AuditLog)
class AuditLogAdmin(ReadOnlyAdmin):
    list_display = ['created_at', 'username', 'action', 'module', 'object_repr', 'status', 'ip_address']
    list_filter = ['action', 'module', 'status']
    search_fields = ['username', 'object_repr', 'description', 'ip_address']
    date_hierarchy = 'created_at'


@admin.register(LoginLog)
class LoginLogAdmin(ReadOnlyAdmin):
    list_display = ['created_at', 'username', 'event', 'ip_address', 'browser', 'os', 'reason']
    list_filter = ['event', 'device', 'os']
    search_fields = ['username', 'ip_address', 'reason']
    date_hierarchy = 'created_at'


# ---------------------------------------------------------------------------
# User admin with profile inline
# ---------------------------------------------------------------------------
class UserProfileInline(admin.StackedInline):
    model = UserProfile
    fk_name = 'user'
    can_delete = False
    verbose_name_plural = 'Profile & access'
    fields = ['role', 'department', 'employee_id', 'designation', 'phone', 'profile_picture',
              'must_change_password', 'approved_by', 'approved_at']
    readonly_fields = ['approved_by', 'approved_at']
    max_num = 1


class CustomUserAdmin(UserAdmin):
    inlines = (UserProfileInline,)
    list_display = ['username', 'email', 'first_name', 'last_name', 'role_name', 'is_active', 'is_staff', 'last_login']

    def get_inline_instances(self, request, obj=None):
        return super().get_inline_instances(request, obj) if obj else []

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('profile__role')

    @admin.display(description='Role')
    def role_name(self, obj):
        role = getattr(getattr(obj, 'profile', None), 'role', None)
        return role.name if role else '—'


try:
    admin.site.unregister(User)
except admin.sites.NotRegistered:
    pass
admin.site.register(User, CustomUserAdmin)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'role', 'department', 'designation', 'picture']
    list_filter = ['role', 'department']
    search_fields = ['user__username', 'user__email', 'user__first_name', 'user__last_name', 'employee_id']
    readonly_fields = ['created_at', 'updated_at']
    raw_id_fields = ['user']

    @admin.display(description='Picture')
    def picture(self, obj):
        if obj.profile_picture:
            return format_html('<img src="{}" width="36" height="36" style="border-radius:50%;object-fit:cover" />',
                               obj.profile_picture.url)
        return '—'

    def has_add_permission(self, request):
        return False


admin.site.site_header = 'Digital Archive Administration'
admin.site.site_title = 'Digital Archive Admin'
admin.site.index_title = 'System administration'
