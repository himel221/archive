from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, FileResponse, Http404
from django.db.models import Q
from .models import Document, DocumentCollection, DocumentCategory, Department, FileType, Notification
import json
import os

def login_view(request):
    if request.user.is_authenticated:
        return redirect('/dashboard/')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            login(request, user)
            return redirect('/dashboard/')
        else:
            messages.error(request, 'Invalid username or password.')
            return render(request, 'archive_app/login_simple.html')
    
    return render(request, 'archive_app/login.html')

def logout_view(request):
    logout(request)
    return redirect('/login/')

@login_required
def dashboard(request):
    """Dashboard view with Department → Category → Folder → File hierarchy"""
    
    # Get all active departments
    departments = Department.objects.filter(is_active=True)
    notifications = Notification.objects.filter(user=request.user, is_read=False)
    
    # Debug print
    print("=" * 50)
    print("DASHBOARD DATA:")
    print(f"Total Departments: {departments.count()}")
    for dept in departments:
        print(f"  - {dept.name}: {dept.documents.count()} documents")
    print("=" * 50)
    
    context = {
        'departments': departments,
        'notifications': notifications,
    }
    return render(request, 'archive_app/dashboard.html', context)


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
                # Get file extension
                file_ext = document.name.split('.')[-1].lower()
                
                # For PDF, display in browser instead of downloading
                if file_ext == 'pdf':
                    response = FileResponse(open(file_path, 'rb'), content_type='application/pdf')
                    response['Content-Disposition'] = f'inline; filename="{document.name}"'
                    return response
                # For images, display in browser
                elif file_ext in ['jpg', 'jpeg', 'png', 'gif', 'svg', 'webp']:
                    content_type = f'image/{file_ext}'
                    if file_ext == 'jpg':
                        content_type = 'image/jpeg'
                    response = FileResponse(open(file_path, 'rb'), content_type=content_type)
                    response['Content-Disposition'] = f'inline; filename="{document.name}"'
                    return response
                # For videos, display in browser
                elif file_ext in ['mp4', 'webm', 'ogg']:
                    response = FileResponse(open(file_path, 'rb'), content_type=f'video/{file_ext}')
                    response['Content-Disposition'] = f'inline; filename="{document.name}"'
                    return response
                # For text files
                elif file_ext in ['txt', 'csv', 'log']:
                    response = FileResponse(open(file_path, 'rb'), content_type='text/plain')
                    response['Content-Disposition'] = f'inline; filename="{document.name}"'
                    return response
                # For other files, download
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
def upload_document(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        file_type = request.POST.get('file_type')
        size = request.POST.get('size')
        category_id = request.POST.get('category_id')  # Changed from 'category' to 'category_id'
        category_name = request.POST.get('category_name')  # Optional
        department_id = request.POST.get('department')
        folder_name = request.POST.get('folder_name')
        data = request.POST.get('data', '')
        uploaded_file = request.FILES.get('file')
        
        print("=" * 50)
        print("UPLOAD REQUEST:")
        print(f"Name: {name}")
        print(f"File Type: {file_type}")
        print(f"Size: {size}")
        print(f"Category ID: {category_id}")
        print(f"Category Name: {category_name}")
        print(f"Department ID: {department_id}")
        print(f"Folder: {folder_name}")
        print("=" * 50)
        
        # Get category if provided
        category_obj = None
        if category_id:
            try:
                category_obj = DocumentCategory.objects.get(id=category_id)
                print(f"✅ Category found: {category_obj.name}")
            except DocumentCategory.DoesNotExist:
                print(f"❌ Category not found with ID: {category_id}")
                # Try to get by name if ID not found
                if category_name:
                    try:
                        category_obj = DocumentCategory.objects.get(name=category_name)
                        print(f"✅ Category found by name: {category_obj.name}")
                    except DocumentCategory.DoesNotExist:
                        pass
        
        # Get department if provided
        department = None
        if department_id:
            try:
                department = Department.objects.get(id=department_id)
            except Department.DoesNotExist:
                pass
        
        # Create document with category
        document = Document.objects.create(
            name=name,
            file_type=file_type,
            size=size,
            category=category_obj.name if category_obj else category_name or 'Documents',  # For the choice field
            category_obj=category_obj,  # Foreign key to DocumentCategory
            department=department,
            folder_name=folder_name,
            data=data,
            uploaded_by=request.user
        )
        
        # Save the uploaded file
        if uploaded_file:
            document.file = uploaded_file
            document.save()
            print(f"✅ File saved: {document.file.path}")
        
        # Create notification
        Notification.objects.create(
            user=request.user,
            message=f"Document '{name}' uploaded successfully"
        )
        
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'status': 'success', 
                'message': f'Document "{name}" uploaded successfully!',
                'document_id': document.id,
                'category': category_obj.name if category_obj else 'None'
            })
        
        messages.success(request, f'Document "{name}" uploaded successfully!')
        return redirect('/documents/')
    
    # GET request - show upload form
    collections = DocumentCollection.objects.all()
    categories = DocumentCategory.objects.filter(is_active=True)
    departments = Department.objects.filter(is_active=True)
    folders = Document.objects.values_list('folder_name', flat=True).distinct()
    
    context = {
        'collections': collections,
        'categories': categories,
        'departments': departments,
        'folders': folders,
    }
    return render(request, 'archive_app/upload_document.html', context)

@login_required
def settings_view(request):
    if request.method == 'POST':
        pass
    
    notifications = Notification.objects.filter(user=request.user, is_read=False)
    context = {
        'notifications': notifications,
    }
    return render(request, 'archive_app/settings.html', context)

# ============ PARAMETER SUBMENU VIEWS ============

@login_required
def parameter_view(request):
    """Main parameter page with submenu selection"""
    submenu = request.GET.get('submenu', 'file_type')
    
    context = {
        'active_submenu': submenu,
        'notifications': Notification.objects.filter(user=request.user, is_read=False),
    }
    
    if submenu == 'file_type':
        context['file_types'] = FileType.objects.filter(is_active=True)
        context['page_title'] = 'File Type Management'
        context['page_icon'] = 'fa-file-alt'
    elif submenu == 'department':
        context['departments'] = Department.objects.filter(is_active=True)
        context['page_title'] = 'Department Management'
        context['page_icon'] = 'fa-building'
    elif submenu == 'category':
        context['categories'] = DocumentCategory.objects.filter(is_active=True)
        context['page_title'] = 'Document Category Management'
        context['page_icon'] = 'fa-tags'
    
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
        color = request.POST.get('color', 'from-blue-400 to-blue-600')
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
                messages.success(request, f'Department/Section "{name}" added successfully!')
            else:
                messages.error(request, f'Department/Section "{name}" already exists!')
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
            messages.success(request, f'Department/Section "{department_name}" deleted successfully!')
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
        color = request.POST.get('category_color', 'from-blue-400 to-blue-600')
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

@login_required
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(Notification, id=notification_id, user=request.user)
    notification.is_read = True
    notification.save()
    return JsonResponse({'status': 'success'})
