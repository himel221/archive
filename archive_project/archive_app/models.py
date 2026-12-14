import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

ALLOWED_UPLOAD_EXTENSIONS = [
    'pdf', 'jpg', 'jpeg', 'png', 'gif', 'webp', 'doc', 'docx', 'xls', 'xlsx',
    'ppt', 'pptx', 'mp4', 'mp3', 'txt', 'csv',
]


# ============================================
# ROLE MODEL (RBAC)
# ============================================
class Role(models.Model):
    """A named set of permission codes (see permissions.py)."""
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    permissions = models.JSONField(default=list, blank=True)
    level = models.PositiveSmallIntegerField(default=10, help_text='Higher level = more privileged (used for ordering).')
    is_system = models.BooleanField(default=False, help_text='System roles cannot be deleted.')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-level', 'name']
        verbose_name = 'Role'
        verbose_name_plural = 'Roles'

    def __str__(self):
        return self.name

    @property
    def user_count(self):
        return self.members.count()


# ============================================
# USER PROFILE
# ============================================
class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    profile_picture = models.ImageField(upload_to='profile_pics/', null=True, blank=True)
    employee_id = models.CharField(max_length=30, blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    designation = models.CharField(max_length=100, blank=True, null=True)
    department = models.ForeignKey(
        'Department', on_delete=models.SET_NULL, null=True, blank=True, related_name='members',
    )
    role = models.ForeignKey(Role, on_delete=models.SET_NULL, null=True, blank=True, related_name='members')
    # Per-user exceptions to the role: rights added to / removed from this user only.
    extra_permissions = models.JSONField(default=list, blank=True)
    revoked_permissions = models.JSONField(default=list, blank=True)
    must_change_password = models.BooleanField(default=False)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_profiles',
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'User Profile'
        verbose_name_plural = 'User Profiles'

    def __str__(self):
        return f"{self.user.username}'s Profile"

    def get_profile_picture_url(self):
        if self.profile_picture:
            return self.profile_picture.url
        return None

    @property
    def is_pending_approval(self):
        return not self.user.is_active and self.approved_at is None


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """Every user always has a profile."""
    if created:
        UserProfile.objects.get_or_create(user=instance)


def get_user_profile(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


# ============================================
# FILE TYPE MODEL
# ============================================
class FileType(models.Model):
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
        return self.documents.count()

    def get_folder_count(self):
        return self.folders.count()

    def get_category_count(self):
        return self.documents.values('category').distinct().count()


# ============================================
# DOCUMENT CATEGORY MODEL
# ============================================
class DocumentCategory(models.Model):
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
        return self.documents.count()

    def get_subcategories_count(self):
        return self.subcategories.filter(is_active=True).count()


# ============================================
# FOLDER MODEL
# ============================================
class Folder(models.Model):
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
        return self.documents.count()

    def get_subfolder_count(self):
        return self.subfolders.filter(is_active=True).count()


# ============================================
# SYSTEM PARAMETER MODEL
# ============================================
class SystemParameter(models.Model):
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
        if self.param_type == 'INTEGER':
            return int(self.value) if self.value else None
        if self.param_type == 'FLOAT':
            return float(self.value) if self.value else None
        if self.param_type == 'BOOLEAN':
            return self.value.lower() in ['true', '1', 'yes', 'on']
        if self.param_type == 'JSON':
            try:
                return json.loads(self.value)
            except (TypeError, ValueError):
                return {}
        return self.value


# ============================================
# DOCUMENT MODEL
# ============================================
class Document(models.Model):
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('ARCHIVED', 'Archived'),
    ]

    name = models.CharField(max_length=255)
    file_type = models.CharField(max_length=50, blank=True, null=True)
    file_type_obj = models.ForeignKey(FileType, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    size = models.CharField(max_length=20, blank=True, null=True)
    size_bytes = models.BigIntegerField(default=0)
    date = models.DateField(auto_now_add=True)
    category = models.CharField(max_length=100, blank=True, null=True)
    category_obj = models.ForeignKey(DocumentCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    folder = models.ForeignKey(Folder, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    folder_name = models.CharField(max_length=200, blank=True, null=True)
    data = models.TextField(blank=True, null=True)
    file = models.FileField(
        upload_to='documents/%Y/%m/%d/',
        null=True,
        blank=True,
        validators=[FileExtensionValidator(allowed_extensions=ALLOWED_UPLOAD_EXTENSIONS)],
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

    @property
    def extension(self):
        source = self.file.name if self.file else self.name
        return source.rsplit('.', 1)[-1].lower() if source and '.' in source else ''

    def get_file_size_display(self):
        return self.size or '0 KB'

    def increment_view_count(self):
        Document.objects.filter(pk=self.pk).update(
            view_count=models.F('view_count') + 1, last_accessed=timezone.now(),
        )

    def increment_download_count(self):
        Document.objects.filter(pk=self.pk).update(
            download_count=models.F('download_count') + 1, last_accessed=timezone.now(),
        )


# ============================================
# NOTIFICATION MODEL
# ============================================
class Notification(models.Model):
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
    link = models.CharField(max_length=300, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Notification'
        verbose_name_plural = 'Notifications'

    def __str__(self):
        return f"Notification for {self.user.username}: {self.message[:50]}"

    def mark_as_read(self):
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=['is_read', 'read_at'])


# ============================================
# DOCUMENT COLLECTION MODEL
# ============================================
class DocumentCollection(models.Model):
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


# ============================================
# ACTIVITY (AUDIT) LOG MODEL
# ============================================
class AuditLog(models.Model):
    """Immutable trail of every significant user action."""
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
        ('ACTIVATE', 'Activate'),
        ('DEACTIVATE', 'Deactivate'),
        ('PASSWORD_CHANGE', 'Password Change'),
        ('PASSWORD_RESET', 'Password Reset'),
        ('PERMISSION_CHANGE', 'Permission Change'),
        ('ACCESS_DENIED', 'Access Denied'),
        ('SEARCH', 'Search'),
    ]
    STATUS_CHOICES = [
        ('SUCCESS', 'Success'),
        ('FAILED', 'Failed'),
    ]

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs')
    username = models.CharField(max_length=150, blank=True, help_text='Snapshot, kept if the user is deleted.')
    action = models.CharField(max_length=30, choices=ACTION_TYPES)
    module = models.CharField(max_length=50, blank=True)
    model_name = models.CharField(max_length=100, blank=True)
    object_id = models.IntegerField(null=True, blank=True)
    object_repr = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    changes = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='SUCCESS')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    request_method = models.CharField(max_length=10, blank=True)
    request_path = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Activity Log'
        verbose_name_plural = 'Activity Logs'
        indexes = [
            models.Index(fields=['user', 'action']),
            models.Index(fields=['created_at']),
            models.Index(fields=['module']),
        ]

    def __str__(self):
        return f"{self.get_action_display()} by {self.username or self.user} at {self.created_at}"


# ============================================
# LOGIN LOG MODEL
# ============================================
class LoginLog(models.Model):
    """Authentication events: logins, failures, lockouts, logouts, timeouts."""
    EVENT_CHOICES = [
        ('LOGIN_SUCCESS', 'Login Success'),
        ('LOGIN_FAILED', 'Login Failed'),
        ('LOCKED_OUT', 'Locked Out'),
        ('INACTIVE', 'Inactive Account'),
        ('LOGOUT', 'Logout'),
        ('SESSION_TIMEOUT', 'Session Timeout'),
        ('FORCED_LOGOUT', 'Forced Logout'),
    ]

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='login_logs')
    username = models.CharField(max_length=150, db_index=True)
    event = models.CharField(max_length=20, choices=EVENT_CHOICES, db_index=True)
    reason = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    browser = models.CharField(max_length=60, blank=True)
    os = models.CharField(max_length=60, blank=True)
    device = models.CharField(max_length=20, blank=True)
    session_key = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Login Log'
        verbose_name_plural = 'Login Logs'
        indexes = [
            models.Index(fields=['username', 'event', 'created_at']),
            models.Index(fields=['ip_address', 'created_at']),
        ]

    def __str__(self):
        return f"{self.username} - {self.get_event_display()} at {self.created_at}"

    @property
    def is_success(self):
        return self.event in ('LOGIN_SUCCESS', 'LOGOUT')


# ============================================
# DEPARTMENT ACCESS GRANT (Access Control module)
# ============================================
class DepartmentAccessQuerySet(models.QuerySet):
    def active(self):
        now = timezone.now()
        return self.filter(revoked_at__isnull=True).filter(
            models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=now))


class DepartmentAccess(models.Model):
    """
    Grants a user access to an additional department beyond their home
    department, optionally time-bound. The user's role still decides WHAT
    they can do; the grant only widens WHERE they can do it.
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='department_grants')
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='access_grants')
    reason = models.CharField(max_length=255)
    expires_at = models.DateTimeField(null=True, blank=True)
    granted_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='grants_given')
    granted_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='grants_revoked')

    objects = DepartmentAccessQuerySet.as_manager()

    class Meta:
        ordering = ['-granted_at']
        verbose_name = 'Department Access Grant'
        verbose_name_plural = 'Department Access Grants'
        indexes = [models.Index(fields=['user', 'revoked_at', 'expires_at'])]

    def __str__(self):
        return f'{self.user.username} → {self.department.name}'

    @property
    def state(self):
        if self.revoked_at:
            return 'REVOKED'
        if self.expires_at and self.expires_at <= timezone.now():
            return 'EXPIRED'
        return 'ACTIVE'

    @property
    def expires_soon(self):
        return (self.state == 'ACTIVE' and self.expires_at is not None
                and self.expires_at <= timezone.now() + timedelta(days=7))


# ============================================
# LEGACY / RESERVED MODELS
# ============================================
class UserActivity(models.Model):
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


class SystemHealth(models.Model):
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
