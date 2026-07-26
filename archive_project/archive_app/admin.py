from django.contrib import admin
from .models import DocumentCategory, DocumentCollection, Document, Notification

from django.contrib import admin
from .models import (
    FileType, Department, DocumentCategory, SystemParameter,
    Document, Notification, DocumentCollection, AuditLog
)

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
    list_display = ['name', 'file_type','folder_name', 'category', 'department', 'uploaded_by', 'uploaded_at']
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