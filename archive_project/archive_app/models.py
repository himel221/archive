from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.core.validators import FileExtensionValidator
import json

# ============================================
# FILE TYPE MODEL
# ============================================

from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

# models.py
from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    profile_picture = models.ImageField(upload_to='profile_pics/', null=True, blank=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    department = models.CharField(max_length=100, blank=True, null=True)
    designation = models.CharField(max_length=100, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username}'s Profile"

    def get_profile_picture_url(self):
        if self.profile_picture:
            return self.profile_picture.url
        return None

# FIXED: Signal to create UserProfile automatically when User is created
@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)

# FIXED: Signal to save UserProfile - with error handling
@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    # Check if profile exists before trying to save
    try:
        if hasattr(instance, 'profile'):
            instance.profile.save()
    except UserProfile.DoesNotExist:
        # If profile doesn't exist, create it
        UserProfile.objects.get_or_create(user=instance)
    except Exception as e:
        # Log the error but don't break the application
        print(f"Error saving user profile: {e}")

# Helper function to safely get user profile
def get_user_profile(user):
    try:
        return user.profile
    except UserProfile.DoesNotExist:
        return UserProfile.objects.create(user=user)

# Helper function to safely check if user has profile
def has_user_profile(user):
    try:
        user.profile
        return True
    except UserProfile.DoesNotExist:
        return False


class FileType(models.Model):
    """
    Model to store file types like PDF, DOCX, JPG, etc.
    """
    name = models.CharField(max_length=50, unique=True)
    extension = models.CharField(max_length=10, blank=True, null=True)
    icon = models.CharField(max_length=50, default='fa-file')
    color = models.CharField(max_length=50, default='text-gray-400')
    mime_type = models.CharField(max_length=100, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_file_types')
    
    class Meta:
        ordering = ['name']
        verbose_name = 'File Type'
        verbose_name_plural = 'File Types'
    
    def __str__(self):
        return self.name
    
    def save(self, *args, **kwargs):
        if not self.extension and self.name:
            self.extension = self.name.lower()
        super().save(*args, **kwargs)


# ============================================
# DEPARTMENT MODEL
# ============================================
class Department(models.Model):
    """
    Model to store departments like IT, HR, Finance, etc.
    """
    DEPARTMENT_STATUS = [
        ('ACTIVE', 'Active'),
        ('INACTIVE', 'Inactive'),
        ('ARCHIVED', 'Archived'),
    ]
    
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=20, blank=True, null=True)
    icon = models.CharField(max_length=50, default='fa-building')
    color = models.CharField(max_length=50, default='#1a5c9e')
    description = models.TextField(blank=True, null=True)
    head = models.CharField(max_length=100, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    location = models.CharField(max_length=200, blank=True, null=True)
    status = models.CharField(max_length=20, choices=DEPARTMENT_STATUS, default='ACTIVE')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_departments')
    
    class Meta:
        ordering = ['name']
        verbose_name = 'Department'
        verbose_name_plural = 'Departments'
    
    def __str__(self):
        return self.name
    
    def get_document_count(self):
        """Get count of documents in this department"""
        return self.documents.count()
    
    def get_folder_count(self):
        """Get count of folders in this department"""
        return self.folders.count()
    
    def get_category_count(self):
        """Get count of unique categories in this department"""
        return self.documents.values('category').distinct().count()


# ============================================
# DOCUMENT CATEGORY MODEL
# ============================================
class DocumentCategory(models.Model):
    """
    Model to store document categories like Loan, Credit, HR, etc.
    """
    CATEGORY_TYPES = [
        ('LOAN', 'Loan'),
        ('CREDIT', 'Credit'),
        ('HR', 'Human Resources'),
        ('FINANCE', 'Finance'),
        ('LEGAL', 'Legal'),
        ('OPERATIONS', 'Operations'),
        ('IT', 'Information Technology'),
        ('COMPLIANCE', 'Compliance'),
        ('RISK', 'Risk Management'),
        ('AUDIT', 'Audit'),
        ('OTHER', 'Other'),
    ]
    
    name = models.CharField(max_length=100, unique=True)
    category_type = models.CharField(max_length=20, choices=CATEGORY_TYPES, default='OTHER')
    icon = models.CharField(max_length=50, default='fa-tag')
    color = models.CharField(max_length=50, default='#4f46e5')
    description = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    parent_category = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='subcategories')
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='categories')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_categories')
    
    class Meta:
        ordering = ['name']
        verbose_name = 'Document Category'
        verbose_name_plural = 'Document Categories'
    
    def __str__(self):
        return self.name
    
    def get_document_count(self):
        """Get count of documents in this category"""
        return self.documents.count()
    
    def get_subcategories_count(self):
        """Get count of subcategories"""
        return self.subcategories.filter(is_active=True).count()


# ============================================
# FOLDER MODEL
# ============================================
class Folder(models.Model):
    """
    Model to store folders for organizing documents
    """
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)
    icon = models.CharField(max_length=50, default='fa-folder')
    color = models.CharField(max_length=50, default='#2563eb')
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='folders')
    category = models.ForeignKey(DocumentCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='folders')
    parent_folder = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='subfolders')
    is_active = models.BooleanField(default=True)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_folders')
    
    class Meta:
        ordering = ['name']
        verbose_name = 'Folder'
        verbose_name_plural = 'Folders'
        unique_together = ['name', 'department', 'parent_folder']
    
    def __str__(self):
        if self.parent_folder:
            return f"{self.parent_folder} / {self.name}"
        return self.name
    
    def get_document_count(self):
        """Get count of documents in this folder"""
        return self.documents.count()
    
    def get_subfolder_count(self):
        """Get count of subfolders"""
        return self.subfolders.filter(is_active=True).count()


# ============================================
# SYSTEM PARAMETER MODEL
# ============================================
class SystemParameter(models.Model):
    """
    Model to store system-wide parameters and settings
    """
    PARAM_TYPES = [
        ('STRING', 'String'),
        ('INTEGER', 'Integer'),
        ('BOOLEAN', 'Boolean'),
        ('FLOAT', 'Float'),
        ('JSON', 'JSON'),
        ('DATE', 'Date'),
        ('DATETIME', 'DateTime'),
        ('EMAIL', 'Email'),
        ('URL', 'URL'),
    ]
    
    PARAM_CATEGORIES = [
        ('SYSTEM', 'System'),
        ('SECURITY', 'Security'),
        ('EMAIL', 'Email'),
        ('STORAGE', 'Storage'),
        ('BACKUP', 'Backup'),
        ('NOTIFICATION', 'Notification'),
        ('INTEGRATION', 'Integration'),
        ('USER', 'User'),
        ('BANKING', 'Banking'),
    ]
    
    key = models.CharField(max_length=100, unique=True)
    value = models.TextField()
    param_type = models.CharField(max_length=20, choices=PARAM_TYPES, default='STRING')
    category = models.CharField(max_length=20, choices=PARAM_CATEGORIES, default='SYSTEM')
    description = models.TextField(blank=True, null=True)
    is_editable = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='updated_parameters')
    
    class Meta:
        ordering = ['category', 'key']
        verbose_name = 'System Parameter'
        verbose_name_plural = 'System Parameters'
    
    def __str__(self):
        return f"{self.key} = {self.value}"
    
    def get_typed_value(self):
        """Return the value in its proper type"""
        if self.param_type == 'INTEGER':
            return int(self.value) if self.value else None
        elif self.param_type == 'FLOAT':
            return float(self.value) if self.value else None
        elif self.param_type == 'BOOLEAN':
            return self.value.lower() in ['true', '1', 'yes', 'on']
        elif self.param_type == 'JSON':
            try:
                return json.loads(self.value)
            except:
                return {}
        else:
            return self.value


# ============================================
# DOCUMENT MODEL (Enhanced)
# ============================================
class Document(models.Model):
    """
    Enhanced Document model with department, folder, and category relationships
    """
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('ARCHIVED', 'Archived'),
    ]
    
    name = models.CharField(max_length=255)
    file_type = models.CharField(max_length=50, blank=True, null=True)  # PDF, JPG, etc.
    file_type_obj = models.ForeignKey(FileType, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    size = models.CharField(max_length=20, blank=True, null=True)
    date = models.DateField(auto_now_add=True)
    category = models.CharField(max_length=100, blank=True, null=True)  # Loan, Credit, etc.
    category_obj = models.ForeignKey(DocumentCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    folder = models.ForeignKey(Folder, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    folder_name = models.CharField(max_length=200, blank=True, null=True)
    data = models.TextField(blank=True, null=True)
    file = models.FileField(
        upload_to='documents/%Y/%m/%d/',
        null=True, 
        blank=True,
        validators=[FileExtensionValidator(allowed_extensions=['pdf', 'jpg', 'jpeg', 'png', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'mp4', 'mp3'])]
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='DRAFT')
    version = models.IntegerField(default=1)
    is_confidential = models.BooleanField(default=False)
    access_level = models.CharField(max_length=20, default='PUBLIC')
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='uploaded_documents')
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_documents')
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_accessed = models.DateTimeField(null=True, blank=True)
    view_count = models.IntegerField(default=0)
    download_count = models.IntegerField(default=0)
    
    class Meta:
        ordering = ['-uploaded_at']
        verbose_name = 'Document'
        verbose_name_plural = 'Documents'
        indexes = [
            models.Index(fields=['department', 'category']),
            models.Index(fields=['uploaded_at']),
            models.Index(fields=['status']),
        ]
    
    def __str__(self):
        return self.name
    
    def get_file_size_display(self):
        """Convert file size to human readable format"""
        if not self.size:
            return '0 KB'
        try:
            size = float(self.size.replace(' MB', '').replace(' KB', '').replace(' GB', ''))
            if 'GB' in self.size:
                return f"{size:.2f} GB"
            elif 'MB' in self.size:
                return f"{size:.2f} MB"
            elif 'KB' in self.size:
                return f"{size:.2f} KB"
            return self.size
        except:
            return self.size
    
    def increment_view_count(self):
        """Increment view count"""
        self.view_count += 1
        self.last_accessed = timezone.now()
        self.save(update_fields=['view_count', 'last_accessed'])
    
    def increment_download_count(self):
        """Increment download count"""
        self.download_count += 1
        self.save(update_fields=['download_count'])


# ============================================
# NOTIFICATION MODEL
# ============================================
class Notification(models.Model):
    """
    Model to store user notifications
    """
    NOTIFICATION_TYPES = [
        ('INFO', 'Information'),
        ('SUCCESS', 'Success'),
        ('WARNING', 'Warning'),
        ('ERROR', 'Error'),
        ('REMINDER', 'Reminder'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    message = models.TextField()
    notification_type = models.CharField(max_length=20, choices=NOTIFICATION_TYPES, default='INFO')
    is_read = models.BooleanField(default=False)
    link = models.URLField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Notification'
        verbose_name_plural = 'Notifications'
    
    def __str__(self):
        return f"Notification for {self.user.username}: {self.message[:50]}"
    
    def mark_as_read(self):
        """Mark notification as read"""
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save()


# ============================================
# DOCUMENT COLLECTION MODEL
# ============================================
class DocumentCollection(models.Model):
    """
    Model for document collections (Loan, Credit, etc.)
    """
    COLLECTION_TYPES = [
        ('LOAN', 'Loan'),
        ('CREDIT', 'Credit'),
        ('INSURANCE', 'Insurance'),
        ('ACCOUNT', 'Account'),
        ('TRANSACTION', 'Transaction'),
    ]
    
    name = models.CharField(max_length=100)
    type = models.CharField(max_length=20, choices=COLLECTION_TYPES)
    icon = models.CharField(max_length=50, default='fa-folder')
    color = models.CharField(max_length=50, default='#4f46e5')
    description = models.TextField(blank=True)
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='collections')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['name']
        verbose_name = 'Document Collection'
        verbose_name_plural = 'Document Collections'
    
    def __str__(self):
        return self.name
    
    def get_document_count(self):
        """Get count of documents in this collection"""
        return self.documents.count()


# ============================================
# AUDIT LOG MODEL
# ============================================
class AuditLog(models.Model):
    """
    Model to track all changes and actions
    """
    ACTION_TYPES = [
        ('CREATE', 'Create'),
        ('UPDATE', 'Update'),
        ('DELETE', 'Delete'),
        ('VIEW', 'View'),
        ('DOWNLOAD', 'Download'),
        ('UPLOAD', 'Upload'),
        ('LOGIN', 'Login'),
        ('LOGOUT', 'Logout'),
        ('EXPORT', 'Export'),
        ('IMPORT', 'Import'),
        ('APPROVE', 'Approve'),
        ('REJECT', 'Reject'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs')
    action = models.CharField(max_length=20, choices=ACTION_TYPES)
    model_name = models.CharField(max_length=100)
    object_id = models.IntegerField(null=True, blank=True)
    object_repr = models.CharField(max_length=200, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Audit Log'
        verbose_name_plural = 'Audit Logs'
        indexes = [
            models.Index(fields=['user', 'action']),
            models.Index(fields=['created_at']),
        ]
    
    def __str__(self):
        return f"{self.get_action_display()} by {self.user} at {self.created_at}"


# ============================================
# USER ACTIVITY MODEL
# ============================================
class UserActivity(models.Model):
    """
    Track user activity and sessions
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='activities')
    activity_type = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'User Activity'
        verbose_name_plural = 'User Activities'
    
    def __str__(self):
        return f"{self.user.username} - {self.activity_type} at {self.created_at}"


# ============================================
# SYSTEM HEALTH CHECK MODEL
# ============================================
class SystemHealth(models.Model):
    """
    Track system health and performance metrics
    """
    STATUS_CHOICES = [
        ('HEALTHY', 'Healthy'),
        ('WARNING', 'Warning'),
        ('CRITICAL', 'Critical'),
    ]
    
    component = models.CharField(max_length=100)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='HEALTHY')
    message = models.TextField(blank=True)
    details = models.JSONField(default=dict, blank=True)
    checked_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-checked_at']
        verbose_name = 'System Health'
        verbose_name_plural = 'System Health Checks'
    
    def __str__(self):
        return f"{self.component} - {self.status} at {self.checked_at}"