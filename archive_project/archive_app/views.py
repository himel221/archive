# views.py - সম্পূর্ণ আপডেটেড
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, FileResponse, Http404
from django.db.models import Q, Count
from .models import Document, DocumentCollection, DocumentCategory, Department, FileType, Notification, Folder, SystemParameter, AuditLog
import json
import os
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.models import User
from django.http import JsonResponse, FileResponse, Http404
from django.db.models import Q, Count
from .models import Document, DocumentCollection, DocumentCategory, Department, FileType, Notification, Folder, SystemParameter, AuditLog
import json
import os
from django.utils import timezone
import re
from .models import UserProfile 

# ============================================
# REGISTER VIEW - নতুন ব্যবহারকারী নিবন্ধন
# ============================================
def register_view(request):
    """
    User registration view
    """
    if request.user.is_authenticated:
        return redirect('/dashboard/')
    
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')
        
        # Validation
        errors = []
        
        if not username:
            errors.append('Username is required')
        elif len(username) < 3:
            errors.append('Username must be at least 3 characters')
        elif User.objects.filter(username=username).exists():
            errors.append('Username already exists')
        
        if not email:
            errors.append('Email is required')
        elif User.objects.filter(email=email).exists():
            errors.append('Email already registered')
        
        if not password:
            errors.append('Password is required')
        elif len(password) < 6:
            errors.append('Password must be at least 6 characters')
        elif password != confirm_password:
            errors.append('Passwords do not match')
        
        if errors:
            for error in errors:
                messages.error(request, error)
            return render(request, 'archive_app/register.html', {
                'username': username,
                'email': email,
                'first_name': first_name,
                'last_name': last_name
            })
        
        # Create user
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name
        )
        
        # Create welcome notification
        Notification.objects.create(
            user=user,
            message=f'Welcome {first_name or username}! Your account has been created successfully.',
            notification_type='SUCCESS'
        )
        
        # Log the registration
        AuditLog.objects.create(
            user=user,
            action='CREATE',
            model_name='User',
            object_id=user.id,
            object_repr=user.username,
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', '')
        )
        
        messages.success(request, '✅ Account created successfully! Please login.')
        return redirect('/login/')
    
    return render(request, 'archive_app/register.html')


# ============================================
# LOGIN VIEW - শুধুমাত্র নিবন্ধিত ব্যবহারকারীদের জন্য
# ============================================
def login_view(request):
    """
    Login view - only registered users can login
    """
    if request.user.is_authenticated:
        return redirect('/dashboard/')
    
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        
        if not username or not password:
            messages.error(request, 'Please enter both username and password')
            return render(request, 'archive_app/login.html')
        
        # Authenticate user
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            # Check if user is active
            if user.is_active:
                login(request, user)
                
                # Log the login
                AuditLog.objects.create(
                    user=user,
                    action='LOGIN',
                    model_name='User',
                    object_id=user.id,
                    object_repr=user.username,
                    ip_address=request.META.get('REMOTE_ADDR'),
                    user_agent=request.META.get('HTTP_USER_AGENT', '')
                )
                
                # Create notification
                Notification.objects.create(
                    user=user,
                    message=f'Welcome back {user.get_full_name() or user.username}! You have logged in successfully.',
                    notification_type='SUCCESS'
                )
                
                messages.success(request, f'Welcome back, {user.get_full_name() or user.username}!')
                return redirect('/dashboard/')
            else:
                messages.error(request, 'Your account is disabled. Please contact support.')
        else:
            # Check if user exists
            if User.objects.filter(username=username).exists():
                messages.error(request, 'Invalid password. Please try again.')
            else:
                messages.error(request, 'Username not found. Please register first.')
            
            return render(request, 'archive_app/login.html', {'username': username})
    
    return render(request, 'archive_app/login.html')


# ============================================
# LOGOUT VIEW
# ============================================
def logout_view(request):
    """
    Logout view
    """
    if request.user.is_authenticated:
        # Log the logout
        AuditLog.objects.create(
            user=request.user,
            action='LOGOUT',
            model_name='User',
            object_id=request.user.id,
            object_repr=request.user.username,
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', '')
        )
        logout(request)
        messages.info(request, 'You have been logged out successfully.')
    return redirect('/login/')

# ============================================
# DASHBOARD VIEW - ফোল্ডার সহ
# ============================================
@login_required
def dashboard(request):
    """
    Main dashboard view with all statistics including folders
    """
    # Get all departments with document counts
    departments = Department.objects.filter(
        is_active=True
    ).annotate(
        doc_count=Count('documents')
    ).prefetch_related('documents')
    
    # Get all active folders with related data
    all_folders = Folder.objects.filter(
        is_active=True
    ).select_related('department', 'category', 'created_by').prefetch_related('documents')
    
    # Calculate statistics
    total_documents = Document.objects.count()
    total_folders = all_folders.count()
    
    # Get all unique categories from documents
    all_categories = Document.objects.values_list(
        'category', flat=True
    ).distinct().exclude(category__isnull=True).exclude(category='')
    
    # Get document count by file type
    pdf_count = Document.objects.filter(file_type__iexact='PDF').count()
    image_count = Document.objects.filter(
        file_type__in=['JPG', 'PNG', 'JPEG', 'GIF', 'WEBP']
    ).count()
    video_count = Document.objects.filter(file_type__iexact='MP4').count()
    doc_count = Document.objects.exclude(
        file_type__in=['PDF', 'JPG', 'PNG', 'JPEG', 'GIF', 'WEBP', 'MP4']
    ).count()
    
    # Get pending documents
    pending_documents = Document.objects.filter(
        Q(status='PENDING') | Q(status='REVIEW')
    ).count() if hasattr(Document, 'status') else 0
    
    # Get notifications
    notifications = Notification.objects.filter(
        user=request.user, 
        is_read=False
    )[:5]
    
    # Folders grouped by department
    folders_by_department = {}
    for folder in all_folders:
        dept_name = folder.department.name if folder.department else 'Uncategorized'
        if dept_name not in folders_by_department:
            folders_by_department[dept_name] = []
        folders_by_department[dept_name].append({
            'id': folder.id,
            'name': folder.name,
            'description': folder.description,
            'document_count': folder.documents.count(),
            'subfolder_count': folder.subfolders.filter(is_active=True).count(),
            'color': folder.color,
            'icon': folder.icon,
        })
    
    context = {
        'departments': departments,
        'total_documents': total_documents,
        'total_folders': total_folders,
        'all_folders': all_folders,
        'folders_by_department': folders_by_department,
        'all_categories': list(all_categories),
        'pending_documents': pending_documents,
        'pdf_count': pdf_count,
        'image_count': image_count,
        'video_count': video_count,
        'doc_count': doc_count,
        'notifications': notifications,
        'dept_growth': '0%',
        'doc_growth': '0%',
        'folder_growth': '0%',
        'pending_growth': '0%',
        'user': request.user,
    }
    
    return render(request, 'archive_app/dashboard.html', context)


# ============================================
# ডকুমেন্ট আপলোড ভিউ - ফোল্ডার তৈরি সহ
# ============================================
# views.py - আপডেটেড upload_document ভিউ

@login_required
def upload_document(request):
    """
    Upload a new document with folder creation
    """
    if request.method == 'POST':
        name = request.POST.get('name')
        file_type = request.POST.get('file_type')
        size = request.POST.get('size')
        category_id = request.POST.get('category_id')
        category_name = request.POST.get('category_name')
        department_id = request.POST.get('department')
        folder_name = request.POST.get('folder_name')
        folder_id = request.POST.get('folder_id')
        data = request.POST.get('data', '')
        uploaded_file = request.FILES.get('file')
        
        print("=" * 50)
        print("📤 UPLOAD REQUEST:")
        print(f"📄 Name: {name}")
        print(f"📁 Folder Name: {folder_name}")
        print(f"📁 Folder ID: {folder_id}")
        print(f"🏢 Department ID: {department_id}")
        print("=" * 50)
        
        # Get department
        department = None
        if department_id:
            try:
                department = Department.objects.get(id=department_id)
            except Department.DoesNotExist:
                pass
        
        # ============================================
        # ফোল্ডার তৈরি বা সিলেক্ট করা - আলাদাভাবে Database এ Save
        # ============================================
        folder = None
        folder_created = False
        
        if folder_id:
            # এক্সিস্টিং ফোল্ডার সিলেক্ট করা
            try:
                folder = Folder.objects.get(id=folder_id, is_active=True)
                print(f"✅ Existing folder selected: {folder.name}")
            except Folder.DoesNotExist:
                pass
        elif folder_name and department:
            # নতুন ফোল্ডার তৈরি করা - Database এ Save হচ্ছে
            # Check if folder already exists with same name and department
            existing_folder = Folder.objects.filter(
                name=folder_name.strip(),
                department=department,
                is_active=True
            ).first()
            
            if existing_folder:
                # ফোল্ডার ইতিমধ্যে আছে
                folder = existing_folder
                print(f"✅ Existing folder found: {folder.name}")
                messages.info(request, f'📁 "{folder_name}"folder already exist!')
            else:
                # ============================================
                # নতুন ফোল্ডার তৈরি করা - Database এ Save
                # ============================================
                folder = Folder.objects.create(
                    name=folder_name.strip(),
                    department=department,
                    description=f'Created during document upload: {folder_name}',
                    icon='fa-folder',
                    color='#2563eb',
                    is_active=True,
                    created_by=request.user,
                    created_at=timezone.now()
                )
                folder_created = True
                print(f"✅ New folder created and saved to database: {folder.name}")
                messages.success(request, f'📁 New folder "{folder_name}" created !')
                
                # Audit Log for folder creation
                AuditLog.objects.create(
                    user=request.user,
                    action='CREATE',
                    model_name='Folder',
                    object_id=folder.id,
                    object_repr=folder.name,
                    ip_address=request.META.get('REMOTE_ADDR'),
                    user_agent=request.META.get('HTTP_USER_AGENT', '')
                )
        
        # ============================================
        # ডকুমেন্ট তৈরি (যদি ফাইল থাকে)
        # ============================================
        if uploaded_file or name:
            # Get category
            category_obj = None
            if category_id:
                try:
                    category_obj = DocumentCategory.objects.get(id=category_id)
                except DocumentCategory.DoesNotExist:
                    pass
            elif category_name:
                try:
                    category_obj = DocumentCategory.objects.get(name=category_name)
                except DocumentCategory.DoesNotExist:
                    pass
            
            # Create document - Folder এর সাথে লিংক করা
            document = Document.objects.create(
                name=name,
                file_type=file_type,
                size=size,
                category=category_obj.name if category_obj else category_name or 'Documents',
                category_obj=category_obj,
                department=department,
                folder=folder,  # ← Folder Foreign Key
                folder_name=folder.name if folder else folder_name or 'General',
                data=data,
                uploaded_by=request.user,
                uploaded_at=timezone.now()
            )
            
            # Save the uploaded file
            if uploaded_file:
                document.file = uploaded_file
                # File size calculation
                size_bytes = uploaded_file.size
                if size_bytes < 1024:
                    document.size = f"{size_bytes} B"
                elif size_bytes < 1024 * 1024:
                    document.size = f"{size_bytes / 1024:.1f} KB"
                elif size_bytes < 1024 * 1024 * 1024:
                    document.size = f"{size_bytes / (1024 * 1024):.1f} MB"
                else:
                    document.size = f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"
                document.save()
                print(f"✅ File saved: {document.file.path}")
            
            # Document upload notification
            Notification.objects.create(
                user=request.user,
                message=f"📄 Document '{name}' uploaded successfully{f' in folder {folder.name}' if folder else ''}!"
            )
            
            # Audit Log for document upload
            AuditLog.objects.create(
                user=request.user,
                action='UPLOAD',
                model_name='Document',
                object_id=document.id,
                object_repr=document.name,
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
            
            # Success message with folder info
            if folder_created:
                success_msg = f'📄 "{name}" uploaded and new folder "{folder.name}" created!'
            elif folder:
                success_msg = f'📄 "{name}" upload on "{folder.name}" folder!'
            else:
                success_msg = f'📄 "{name}" uploader!'
            
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'status': 'success', 
                    'message': success_msg,
                    'document_id': document.id,
                    'folder_id': folder.id if folder else None,
                    'folder_name': folder.name if folder else None,
                    'folder_created': folder_created
                })
            
            messages.success(request, success_msg)
            return redirect('/documents/')
        
        # ============================================
        # শুধুমাত্র ফোল্ডার তৈরি (ডকুমেন্ট ছাড়া)
        # ============================================
        elif folder_created and not uploaded_file:
            # শুধু ফোল্ডার তৈরি করা হয়েছে, ডকুমেন্ট আপলোড করা হয়নি
            messages.success(request, f'📁 FOlder "{folder.name}" creatder and saved ! (document not upload)')
            return redirect('/dashboard/')
        
        else:
            messages.warning(request, '⚠️ Please create the folder or upload the document!')
            return redirect('/upload/')
    
    # GET request - show upload form
    collections = DocumentCollection.objects.all()
    categories = DocumentCategory.objects.filter(is_active=True)
    departments = Department.objects.filter(is_active=True)
    folders = Folder.objects.filter(is_active=True).select_related('department')
    
    context = {
        'collections': collections,
        'categories': categories,
        'departments': departments,
        'folders': folders,  # ← সব ফোল্ডার পাস করা হচ্ছে
    }
    return render(request, 'archive_app/upload_document.html', context)


# ============================================
# ফোল্ডার ডিটেইল ভিউ
# ============================================
@login_required
def folder_detail(request, folder_id):
    """
    View folder details and its contents
    """
    folder = get_object_or_404(
        Folder.objects.select_related('department', 'category', 'created_by'),
        id=folder_id
    )
    
    # ফোল্ডারের ডকুমেন্টগুলো
    documents = folder.documents.all().select_related('uploaded_by')
    
    # সাবফোল্ডারগুলো
    subfolders = folder.subfolders.filter(is_active=True)
    
    # ব্রেডক্রাম্ব
    breadcrumb = []
    current = folder
    while current:
        breadcrumb.insert(0, current)
        current = current.parent_folder
    
    context = {
        'folder': folder,
        'documents': documents,
        'subfolders': subfolders,
        'document_count': documents.count(),
        'subfolder_count': subfolders.count(),
        'breadcrumb': breadcrumb,
    }
    
    return render(request, 'archive_app/folder_detail.html', context)


# ============================================
# ফোল্ডার লিস্ট ভিউ
# ============================================
@login_required
def folder_list(request):
    """
    List all folders
    """
    folders = Folder.objects.filter(
        is_active=True
    ).select_related('department', 'category').prefetch_related('documents')
    
    # ফিল্টার
    department_id = request.GET.get('department')
    if department_id:
        folders = folders.filter(department_id=department_id)
    
    search = request.GET.get('search')
    if search:
        folders = folders.filter(
            Q(name__icontains=search) |
            Q(description__icontains=search) |
            Q(department__name__icontains=search)
        )
    
    context = {
        'folders': folders,
        'total_folders': folders.count(),
    }
    
    return render(request, 'archive_app/folder_list.html', context)


# ============================================
# বাকি ভিউগুলো (আপনার আগের মতোই থাকবে)
# ============================================
@login_required
def current_documents(request):
    collection_type = request.GET.get('type', '')
    category = request.GET.get('category', '')
    search_query = request.GET.get('search', '')
    
    documents = Document.objects.all()
    
    if collection_type:
        try:
            collection = DocumentCollection.objects.get(type=collection_type)
            documents = documents.filter(collection=collection)
        except DocumentCollection.DoesNotExist:
            pass
    
    if category:
        documents = documents.filter(category=category)
    
    if search_query:
        documents = documents.filter(
            Q(name__icontains=search_query) | 
            Q(folder_name__icontains=search_query)
        )
    
    folders = Document.objects.values_list('folder_name', flat=True).distinct()
    collections = DocumentCollection.objects.all()
    categories = DocumentCategory.objects.all()
    departments = Department.objects.filter(is_active=True)
    notifications = Notification.objects.filter(user=request.user, is_read=False)
    
    context = {
        'documents': documents,
        'collections': collections,
        'categories': categories,
        'departments': departments,
        'notifications': notifications,
        'current_type': collection_type,
        'current_category': category,
        'search_query': search_query,
        'folders': folders,
    }
    return render(request, 'archive_app/current_documents.html', context)


@login_required
def get_documents_api(request):
    """API endpoint to get documents by department and category"""
    department_id = request.GET.get('department')
    category = request.GET.get('category')
    
    documents = Document.objects.all()
    
    if department_id:
        try:
            department = Department.objects.get(id=department_id)
            documents = documents.filter(department=department)
        except Department.DoesNotExist:
            pass
    
    if category:
        documents = documents.filter(category=category)
    
    data = {
        'documents': [{
            'id': doc.id,
            'name': doc.name,
            'file_type': doc.file_type,
            'size': doc.size,
            'date': doc.date.strftime('%d %b %Y'),
            'category': doc.category,
            'folder': doc.folder_name,
            'department': doc.department.name if doc.department else None,
            'uploaded_by': doc.uploaded_by.username if doc.uploaded_by else 'Unknown',
            'uploaded_at': doc.uploaded_at.strftime('%H:%M') if doc.uploaded_at else '',
            'data': doc.data,
        } for doc in documents]
    }
    return JsonResponse(data)


@login_required
def search_documents_api(request):
    """API endpoint to search documents by category, folder, or file name"""
    query = request.GET.get('q', '').strip()
    
    if not query:
        return JsonResponse({'documents': []})
    
    documents = Document.objects.filter(
        Q(name__icontains=query) |
        Q(category__icontains=query) |
        Q(folder_name__icontains=query) |
        Q(department__name__icontains=query)
    ).select_related('department', 'uploaded_by')
    
    data = {
        'documents': [{
            'id': doc.id,
            'name': doc.name,
            'file_type': doc.file_type,
            'size': doc.size,
            'date': doc.date.strftime('%d %b %Y'),
            'category': doc.category,
            'folder': doc.folder_name,
            'department': doc.department.name if doc.department else None,
            'uploaded_by': doc.uploaded_by.username if doc.uploaded_by else 'Unknown',
            'uploaded_at': doc.uploaded_at.strftime('%H:%M') if doc.uploaded_at else '',
            'data': doc.data,
        } for doc in documents]
    }
    return JsonResponse(data)


@login_required
def download_document(request, document_id):
    """Download or view a document file"""
    try:
        document = get_object_or_404(Document, id=document_id)
        
        if document.file:
            file_path = document.file.path
            if os.path.exists(file_path):
                file_ext = document.name.split('.')[-1].lower()
                
                if file_ext == 'pdf':
                    response = FileResponse(open(file_path, 'rb'), content_type='application/pdf')
                    response['Content-Disposition'] = f'inline; filename="{document.name}"'
                    return response
                elif file_ext in ['jpg', 'jpeg', 'png', 'gif', 'svg', 'webp']:
                    content_type = f'image/{file_ext}'
                    if file_ext == 'jpg':
                        content_type = 'image/jpeg'
                    response = FileResponse(open(file_path, 'rb'), content_type=content_type)
                    response['Content-Disposition'] = f'inline; filename="{document.name}"'
                    return response
                elif file_ext in ['mp4', 'webm', 'ogg']:
                    response = FileResponse(open(file_path, 'rb'), content_type=f'video/{file_ext}')
                    response['Content-Disposition'] = f'inline; filename="{document.name}"'
                    return response
                elif file_ext in ['txt', 'csv', 'log']:
                    response = FileResponse(open(file_path, 'rb'), content_type='text/plain')
                    response['Content-Disposition'] = f'inline; filename="{document.name}"'
                    return response
                else:
                    response = FileResponse(open(file_path, 'rb'))
                    response['Content-Disposition'] = f'attachment; filename="{document.name}"'
                    response['Content-Type'] = 'application/octet-stream'
                    return response
            else:
                return JsonResponse({
                    'status': 'error',
                    'message': 'File not found on server'
                }, status=404)
        else:
            return JsonResponse({
                'status': 'success',
                'document': {
                    'id': document.id,
                    'name': document.name,
                    'file_type': document.file_type,
                    'size': document.size,
                    'date': document.date.strftime('%d %b %Y'),
                    'category': document.category,
                    'folder': document.folder_name,
                    'department': document.department.name if document.department else None,
                    'uploaded_by': document.uploaded_by.username if document.uploaded_by else 'Unknown',
                    'uploaded_at': document.uploaded_at.strftime('%H:%M') if document.uploaded_at else '',
                    'data': document.data,
                }
            })
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=500)


@login_required
def get_document_content(request, document_id):
    """Get document content for preview"""
    try:
        document = get_object_or_404(Document, id=document_id)
        
        file_ext = document.name.split('.')[-1].lower()
        
        file_content = None
        has_file = bool(document.file)
        
        if document.file:
            file_path = document.file.path
            if os.path.exists(file_path):
                if file_ext in ['txt', 'csv', 'log']:
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            file_content = f.read()
                    except:
                        file_content = f'Unable to read {file_ext.upper()} file content'
                else:
                    file_content = document.data or f'File: {document.name}'
            else:
                file_content = 'File not found on server'
        else:
            file_content = document.data or 'No content available'
        
        return JsonResponse({
            'status': 'success',
            'document': {
                'id': document.id,
                'name': document.name,
                'file_type': document.file_type,
                'size': document.size,
                'date': document.date.strftime('%d %b %Y'),
                'category': document.category,
                'folder': document.folder_name,
                'department': document.department.name if document.department else None,
                'uploaded_by': document.uploaded_by.username if document.uploaded_by else 'Unknown',
                'uploaded_at': document.uploaded_at.strftime('%H:%M') if document.uploaded_at else '',
                'data': document.data,
                'content': file_content,
                'has_file': has_file,
                'file_ext': file_ext,
            }
        })
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=500)


@login_required
def settings_view(request):
    # Get or create user profile
    try:
        profile = UserProfile.objects.get(user=request.user)
    except UserProfile.DoesNotExist:
        # Create profile if it doesn't exist
        profile = UserProfile.objects.create(user=request.user)
    
    context = {
        'user': request.user,
        'profile': profile,
        'notifications': [],  # Your notifications logic here
    }
    # Use 'archive_app/settings.html' as the template path
    return render(request, 'archive_app/settings.html', context)


@login_required
def upload_profile_picture(request):
    print("========== UPLOAD VIEW CALLED ==========")
    print("Request FILES:", request.FILES)
    
    if request.method == 'POST' and 'profile_picture' in request.FILES:
        profile = get_object_or_404(UserProfile, user=request.user)
        file = request.FILES['profile_picture']
        
        print(f"File received: {file.name}")
        print(f"File size: {file.size} bytes")
        
        # Delete old picture if exists
        if profile.profile_picture:
            try:
                if os.path.isfile(profile.profile_picture.path):
                    os.remove(profile.profile_picture.path)
                    print("Old picture deleted")
            except Exception as e:
                print(f"Error deleting old picture: {e}")
        
        # Save new picture
        profile.profile_picture = file
        profile.save()
        
        # Get the URL
        image_url = profile.profile_picture.url
        print("Image URL:", image_url)
        
        # Force refresh the URL to ensure it's correct
        full_url = request.build_absolute_uri(image_url)
        print("Full URL:", full_url)
        
        return JsonResponse({
            'status': 'success',
            'message': 'Profile picture updated successfully',
            'image_url': image_url,
            'full_url': full_url  # Optional: for debugging
        })
    
    return JsonResponse({
        'status': 'error',
        'message': 'No file provided'
    })

@login_required
@require_http_methods(["POST"])
def remove_profile_picture(request):
    print("========== REMOVE VIEW CALLED ==========")
    
    profile = get_object_or_404(UserProfile, user=request.user)
    
    if profile.profile_picture:
        try:
            if os.path.isfile(profile.profile_picture.path):
                os.remove(profile.profile_picture.path)
                print("Picture deleted")
        except Exception as e:
            print(f"Error deleting picture: {e}")
        
        profile.profile_picture = None
        profile.save()
        
        return JsonResponse({
            'status': 'success',
            'message': 'Profile picture removed successfully'
        })
    
    return JsonResponse({
        'status': 'error',
        'message': 'No profile picture to remove'
    })

@login_required
def update_profile(request):
    if request.method == 'POST':
        user = request.user
        profile = get_object_or_404(UserProfile, user=user)
        
        # Update User fields
        first_name = request.POST.get('first_name')
        email = request.POST.get('email')
        
        if first_name:
            user.first_name = first_name
        if email:
            user.email = email
        user.save()
        
        # Update profile fields if needed
        # phone = request.POST.get('phone')
        # if phone:
        #     profile.phone = phone
        
        return JsonResponse({'status': 'success', 'message': 'Profile updated successfully'})
    return JsonResponse({'status': 'error', 'message': 'Invalid request'})


# ============ PARAMETER SUBMENU VIEWS ============
@login_required
def parameter_view(request):
    """Main parameter page with submenu selection"""
    submenu = request.GET.get('submenu', 'file_type')
    
    # সব ডেটা লোড করুন
    file_types = FileType.objects.filter(is_active=True)
    departments = Department.objects.filter(is_active=True)
    categories = DocumentCategory.objects.filter(is_active=True)
    folders = Folder.objects.filter(is_active=True).select_related('department', 'category')    
    # ডিবাগ করার জন্য প্রিন্ট করুন
    print(f"📊 Submenu: {submenu}")
    print(f"📁 Departments count: {departments.count()}")
    print(f"📂 Categories count: {categories.count()}")
    print(f"📂 Folders count: {folders.count()}")
    
    context = {
        'active_submenu': submenu,
        'file_types': file_types,
        'departments': departments,
        'categories': categories,
        'folders': folders,
        'notifications': Notification.objects.filter(user=request.user, is_read=False),
    }
    
    # পেজ টাইটেল এবং আইকন সেট করুন
    if submenu == 'file_type':
        context['page_title'] = 'File Type Management'
        context['page_icon'] = 'fa-file-alt'
    elif submenu == 'department':
        context['page_title'] = 'Department Management'
        context['page_icon'] = 'fa-building'
    elif submenu == 'category':
        context['page_title'] = 'Document Category Management'
        context['page_icon'] = 'fa-tags'
    elif submenu == 'folder':
        context['page_title'] = 'Folder Management'
        context['page_icon'] = 'fa-folder'
    
    return render(request, 'archive_app/parameter.html', context)

@login_required
def add_department(request):
    """Add a new department/section"""
    if request.method == 'POST':
        name = request.POST.get('department', '').strip()
        code = request.POST.get('code', '').strip()
        head = request.POST.get('head', '').strip()
        email = request.POST.get('email', '').strip()
        icon = request.POST.get('icon', 'fa-building')
        color = request.POST.get('color', '#1a5c9e')
        description = request.POST.get('description', '')
        
        if name:
            if not Department.objects.filter(name=name).exists():
                Department.objects.create(
                    name=name,
                    code=code or name[:3].upper(),
                    head=head,
                    email=email,
                    icon=icon,
                    color=color,
                    description=description,
                    is_active=True,
                    created_by=request.user
                )
                messages.success(request, f'Department "{name}" added successfully!')
            else:
                messages.error(request, f'Department "{name}" already exists!')
        else:
            messages.error(request, 'Please enter a valid department name.')
    return redirect('/parameter/?submenu=department')


@login_required
def delete_department(request, department_id):
    """Delete a department by ID"""
    if request.method == 'POST':
        try:
            department = Department.objects.get(id=department_id)
            department_name = department.name
            department.delete()
            messages.success(request, f'Department "{department_name}" deleted successfully!')
        except Department.DoesNotExist:
            messages.error(request, 'Department not found!')
    return redirect('/parameter/?submenu=department')


@login_required
def add_file_type(request):
    """Add a new file type"""
    if request.method == 'POST':
        name = request.POST.get('file_type', '').strip().upper()
        icon = request.POST.get('icon', 'fa-file')
        color = request.POST.get('color', 'text-gray-400')
        
        if name:
            if not FileType.objects.filter(name=name).exists():
                FileType.objects.create(
                    name=name,
                    icon=icon,
                    color=color,
                    is_active=True,
                    created_by=request.user
                )
                messages.success(request, f'File type "{name}" added successfully!')
            else:
                messages.error(request, f'File type "{name}" already exists!')
        else:
            messages.error(request, 'Please enter a valid file type.')
    return redirect('/parameter/?submenu=file_type')


@login_required
def delete_file_type(request, file_type_id):
    """Delete a file type by ID"""
    if request.method == 'POST':
        try:
            file_type = FileType.objects.get(id=file_type_id)
            file_type_name = file_type.name
            file_type.delete()
            messages.success(request, f'File type "{file_type_name}" deleted successfully!')
        except FileType.DoesNotExist:
            messages.error(request, 'File type not found!')
    return redirect('/parameter/?submenu=file_type')


@login_required
def add_category(request):
    """Add a new document category"""
    if request.method == 'POST':
        name = request.POST.get('category_name', '').strip()
        category_type = request.POST.get('category_type', 'DOCUMENT')
        icon = request.POST.get('category_icon', 'fa-tag')
        color = request.POST.get('category_color', '#4f46e5')
        description = request.POST.get('description', '')
        
        if name:
            if not DocumentCategory.objects.filter(name=name).exists():
                DocumentCategory.objects.create(
                    name=name,
                    category_type=category_type,
                    icon=icon,
                    color=color,
                    description=description,
                    is_active=True,
                    created_by=request.user
                )
                messages.success(request, f'Category "{name}" added successfully!')
            else:
                messages.error(request, f'Category "{name}" already exists!')
        else:
            messages.error(request, 'Please enter a valid category name.')
    return redirect('/parameter/?submenu=category')


@login_required
def delete_category(request, category_id):
    """Delete a document category"""
    if request.method == 'POST':
        try:
            category = DocumentCategory.objects.get(id=category_id)
            category_name = category.name
            category.delete()
            messages.success(request, f'Category "{category_name}" deleted successfully!')
        except DocumentCategory.DoesNotExist:
            messages.error(request, 'Category not found!')
    return redirect('/parameter/?submenu=category')


@login_required
def get_document_detail(request, document_id):
    document = get_object_or_404(Document, id=document_id)
    data = {
        'id': document.id,
        'name': document.name,
        'type': document.file_type,
        'size': document.size,
        'date': document.date.strftime('%d %b %Y'),
        'category': document.category,
        'folder': document.folder_name,
        'department': document.department.name if document.department else None,
        'uploaded_by': document.uploaded_by.username if document.uploaded_by else 'Unknown',
        'uploaded_at': document.uploaded_at.strftime('%H:%M') if document.uploaded_at else '',
        'data': document.data,
    }
    return JsonResponse(data)


# views.py - ফোল্ডার যোগ করার ফাংশন

@login_required
def add_folder(request):
    """Add a new folder from parameter page"""
    if request.method == 'POST':
        name = request.POST.get('folder_name', '').strip()
        department_id = request.POST.get('department_id')
        description = request.POST.get('folder_description', '')
        
        if not name or not department_id:
            messages.error(request, '❌ Folder name and department are required!')
            return redirect('/parameter/?submenu=folder')
        
        department = get_object_or_404(Department, id=department_id)
        
        # Check if folder already exists
        existing = Folder.objects.filter(name=name, department=department).first()
        if existing:
            messages.warning(request, f'⚠️ Folder "{name}" already exists in {department.name}!')
            return redirect('/parameter/?submenu=folder')
        
        # Create folder - শুধু নাম এবং ডিপার্টমেন্ট দিয়ে
        folder = Folder.objects.create(
            name=name,
            department=department,
            description=description,
            icon='fa-folder',
            color='#d97706',
            is_active=True,
            created_by=request.user
        )
        
        messages.success(request, f'✅ Folder "{name}" created successfully!')
        return redirect('/parameter/?submenu=folder')
    
    return redirect('/parameter/?submenu=folder')


@login_required
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(Notification, id=notification_id, user=request.user)
    notification.is_read = True
    notification.save()
    return JsonResponse({'status': 'success'})

#document details for folder 

# views.py - ডকুমেন্ট ডিটেইল ভিউ

@login_required
def document_detail(request, doc_id):
    """
    View document details page
    """
    document = get_object_or_404(
        Document.objects.select_related('department', 'folder', 'uploaded_by', 'category_obj'),
        id=doc_id
    )
    
    # Increment view count
    document.view_count += 1
    document.save()
    
    # Get similar documents
    similar_docs = Document.objects.filter(
        Q(category=document.category) | Q(department=document.department)
    ).exclude(id=document.id)[:5]
    
    # Get notifications
    notifications = Notification.objects.filter(user=request.user, is_read=False)
    
    context = {
        'document': document,
        'similar_docs': similar_docs,
        'notifications': notifications,
        'user': request.user,
    }
    
    return render(request, 'archive_app/document_detail.html', context)