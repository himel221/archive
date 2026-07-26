
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone

# ============================================
# FILE TYPE MODEL
# ============================================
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
        # Auto-generate extension from name if not provided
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
    color = models.CharField(max_length=50, default='from-green-400 to-emerald-600')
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
        return Document.objects.filter(department=self).count()


# ============================================
# DOCUMENT CATEGORY MODEL
# ============================================
class DocumentCategory(models.Model):
    """
    Model to store document categories like Documents, Photos, Records, etc.
    """
    CATEGORY_TYPES = [
        ('DOCUMENT', 'Document'),
        ('PHOTO', 'Photo'),
        ('RECORD', 'Record'),
        ('VIDEO', 'Video'),
        ('AUDIO', 'Audio'),
        ('ARCHIVE', 'Archive'),
        ('OTHER', 'Other'),
    ]
    
    name = models.CharField(max_length=100, unique=True)
    category_type = models.CharField(max_length=20, choices=CATEGORY_TYPES, default='DOCUMENT')
    icon = models.CharField(max_length=50, default='fa-tag')
    color = models.CharField(max_length=50, default='from-blue-400 to-blue-600')
    description = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    parent_category = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='subcategories')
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
        return Document.objects.filter(category=self.name).count()
    
    def get_subcategories_count(self):
        """Get count of subcategories"""
        return self.subcategories.filter(is_active=True).count()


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
    Enhanced Document model with department and file type relationships
    """
    CATEGORY_CHOICES = [
        ('Documents', 'Documents'),
        ('Photos', 'Photos'),
        ('Records', 'Records'),
    ]
    
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('ARCHIVED', 'Archived'),
    ]
    
    name = models.CharField(max_length=255)
    file_type = models.CharField(max_length=10)  # This can be a foreign key to FileType
    file_type_obj = models.ForeignKey(FileType, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    size = models.CharField(max_length=20)
    date = models.DateField(auto_now_add=True)
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES)
    category_obj = models.ForeignKey(DocumentCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    folder_name = models.CharField(max_length=100)
    data = models.TextField(blank=True)
    file = models.FileField(upload_to='documents/', null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='DRAFT')
    version = models.IntegerField(default=1)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='uploaded_documents')
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_documents')
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-uploaded_at']
        verbose_name = 'Document'
        verbose_name_plural = 'Documents'
    
    def __str__(self):
        return self.name
    
    def get_file_size_display(self):
        """Convert file size to human readable format"""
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
    ]
    
    name = models.CharField(max_length=100)
    type = models.CharField(max_length=10, choices=COLLECTION_TYPES)
    icon = models.CharField(max_length=50, default='fa-folder')
    color = models.CharField(max_length=50, default='from-blue-400 to-blue-600')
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
        return Document.objects.filter(collection=self).count()


# ============================================
# AUDIT LOG MODEL (Optional)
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
    
    def __str__(self):
        return f"{self.get_action_display()} by {self.user} at {self.created_at}"