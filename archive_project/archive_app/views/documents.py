import mimetypes
import os

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..access import (can_access_document, can_access_folder, scope_notice, scoped_departments,
                      scoped_documents, scoped_folders)
from ..audit import diff_fields, log_activity
from ..models import ALLOWED_UPLOAD_EXTENSIONS, Document, DocumentCategory, Folder, Notification
from ..permissions import deny, has_perm_code, permission_required_code
from ..utils import format_size, is_ajax, paginate, parse_date, serialize_document

INLINE_TYPES = {
    'pdf': 'application/pdf', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'png': 'image/png',
    'gif': 'image/gif', 'webp': 'image/webp', 'mp4': 'video/mp4', 'mp3': 'audio/mpeg',
    'txt': 'text/plain; charset=utf-8', 'csv': 'text/plain; charset=utf-8',
}


def _filtered_documents(request, base):
    """Apply the standard document filters from the query string."""
    q = request.GET.get('q', '').strip() or request.GET.get('search', '').strip()
    if q:
        base = base.filter(
            Q(name__icontains=q) | Q(category__icontains=q) | Q(folder_name__icontains=q)
            | Q(department__name__icontains=q) | Q(data__icontains=q)
        )
    if request.GET.get('department'):
        base = base.filter(department_id=request.GET['department'])
    if request.GET.get('category'):
        base = base.filter(category=request.GET['category'])
    if request.GET.get('folder'):
        base = base.filter(folder_id=request.GET['folder'])
    file_type = request.GET.get('file_type', '').upper()
    if file_type:
        groups = {'JPG': ['JPG', 'JPEG', 'PNG', 'GIF', 'WEBP'], 'DOCX': ['DOC', 'DOCX'],
                  'XLSX': ['XLS', 'XLSX'], 'PPTX': ['PPT', 'PPTX']}
        base = base.filter(file_type__in=groups.get(file_type, [file_type]))
    if request.GET.get('status'):
        base = base.filter(status=request.GET['status'])
    date_from = parse_date(request.GET.get('date_from'))
    date_to = parse_date(request.GET.get('date_to'))
    if date_from:
        base = base.filter(uploaded_at__date__gte=date_from)
    if date_to:
        base = base.filter(uploaded_at__date__lte=date_to)
    return base


# ============================================
# DOCUMENT REGISTER (list + explorer)
# ============================================
SORT_FIELDS = {
    'name': 'name', '-name': '-name', 'date': 'uploaded_at', '-date': '-uploaded_at',
    'size': 'size_bytes', '-size': '-size_bytes', 'department': 'department__name',
    '-department': '-department__name',
}


@permission_required_code('document.view')
def current_documents(request):
    user = request.user
    docs = _filtered_documents(request, scoped_documents(user)).select_related('department', 'uploaded_by', 'folder')
    sort = request.GET.get('sort', '-date')
    docs = docs.order_by(SORT_FIELDS.get(sort, '-uploaded_at'))
    page = paginate(request, docs, per_page=20)

    all_docs = scoped_documents(user)
    departments = scoped_departments(user)
    dept_counts = dict(all_docs.order_by().values('department').annotate(c=Count('id')).values_list('department', 'c'))
    folder_counts = dict(scoped_folders(user).order_by().values('department').annotate(c=Count('id'))
                         .values_list('department', 'c'))
    dept_cards = [{'obj': d, 'doc_count': dept_counts.get(d.id, 0), 'folder_count': folder_counts.get(d.id, 0)}
                  for d in departments]

    context = {
        'page_title': 'Documents',
        'nav': 'documents',
        'page': page,
        'departments': departments,
        'dept_cards': dept_cards,
        'categories': DocumentCategory.objects.filter(is_active=True),
        'all_categories': sorted({c for c in all_docs.values_list('category', flat=True) if c}),
        'status_choices': Document.STATUS_CHOICES,
        'sort': sort,
        'view_mode': request.GET.get('view', 'list'),
        'filters_active': any(request.GET.get(k) for k in
                              ('q', 'department', 'category', 'file_type', 'status', 'date_from', 'date_to')),
        'scope_notice': scope_notice(user),
    }
    return render(request, 'archive_app/current_documents.html', context)


@permission_required_code('document.view')
def document_detail(request, doc_id):
    document = get_object_or_404(
        Document.objects.select_related('department', 'folder', 'uploaded_by', 'category_obj'), id=doc_id,
    )
    if not can_access_document(request.user, document):
        return deny(request, 'document.view', 'This document is outside your access scope.')

    document.increment_view_count()
    document.refresh_from_db(fields=['view_count', 'last_accessed'])
    log_activity(request, 'VIEW', module='Documents', obj=document, description=f'Opened document "{document.name}"')

    similar_docs = scoped_documents(request.user).filter(
        Q(category=document.category) | Q(department=document.department)
    ).exclude(id=document.id).select_related('department')[:6]

    history = []
    if has_perm_code(request.user, 'log.activity.view'):
        from ..models import AuditLog
        history = AuditLog.objects.filter(model_name='Document', object_id=document.id).select_related('user')[:15]

    context = {
        'page_title': document.name,
        'nav': 'documents',
        'document': document,
        'similar_docs': similar_docs,
        'history': history,
        'categories': DocumentCategory.objects.filter(is_active=True),
        'folders': scoped_folders(request.user).filter(department=document.department) if document.department_id else [],
        'status_choices': Document.STATUS_CHOICES,
    }
    return render(request, 'archive_app/document_detail.html', context)


@require_POST
@permission_required_code('document.edit')
def document_edit(request, doc_id):
    document = get_object_or_404(Document, id=doc_id)
    if not can_access_document(request.user, document):
        return deny(request, 'document.edit', 'This document is outside your access scope.')

    name = request.POST.get('name', '').strip()
    if not name:
        messages.error(request, 'Document name cannot be empty.')
        return redirect(f'/documents/{doc_id}/')

    new_values = {
        'name': name[:255],
        'data': request.POST.get('data', '').strip(),
        'status': request.POST.get('status') if request.POST.get('status') in dict(Document.STATUS_CHOICES) else document.status,
    }
    category_id = request.POST.get('category_id')
    if category_id:
        cat = DocumentCategory.objects.filter(id=category_id).first()
        if cat:
            new_values['category_obj'] = cat
            new_values['category'] = cat.name
    folder_id = request.POST.get('folder_id')
    if folder_id:
        folder = scoped_folders(request.user).filter(id=folder_id).first()
        if folder:
            new_values['folder'] = folder
            new_values['folder_name'] = folder.name
    if has_perm_code(request.user, 'document.view_confidential'):
        new_values['is_confidential'] = request.POST.get('is_confidential') == 'on'

    changes = diff_fields(document, new_values)
    if changes:
        for k, v in new_values.items():
            setattr(document, k, v)
        document.save()
        log_activity(request, 'UPDATE', module='Documents', obj=document,
                     description=f'Updated document "{document.name}"', changes=changes)
        messages.success(request, 'Document details updated.')
    else:
        messages.info(request, 'No changes were made.')
    return redirect(f'/documents/{doc_id}/')


@require_POST
@permission_required_code('document.delete')
def document_delete(request, doc_id):
    document = get_object_or_404(Document, id=doc_id)
    if not can_access_document(request.user, document):
        return deny(request, 'document.delete', 'This document is outside your access scope.')
    name, folder_id = document.name, document.folder_id
    log_activity(request, 'DELETE', module='Documents', obj=document,
                 description=f'Deleted document "{name}"',
                 changes={'department': str(document.department), 'folder': document.folder_name,
                          'category': document.category, 'size': document.size})
    if document.file:
        document.file.delete(save=False)
    document.delete()
    messages.success(request, f'Document "{name}" was deleted.')
    return redirect(f'/folders/{folder_id}/' if folder_id else '/documents/')


# ============================================
# UPLOAD
# ============================================
@permission_required_code('document.upload')
def upload_document(request):
    user = request.user
    if request.method == 'POST':
        return _handle_upload(request)

    departments = scoped_departments(user)
    context = {
        'page_title': 'Upload Documents',
        'nav': 'upload',
        'departments': departments,
        'categories': DocumentCategory.objects.filter(is_active=True),
        'folder_data': list(scoped_folders(user).order_by('name')
                            .values('id', 'name', 'department_id')),
        'allowed_extensions': ALLOWED_UPLOAD_EXTENSIONS,
        'max_upload_mb': getattr(settings, 'ARCHIVE_MAX_UPLOAD_MB', 50),
        'scope_notice': scope_notice(user),
    }
    return render(request, 'archive_app/upload_document.html', context)


def _upload_error(request, message, status=400):
    if is_ajax(request):
        return JsonResponse({'status': 'error', 'message': message}, status=status)
    messages.error(request, message)
    return redirect('/upload/')


def _handle_upload(request):
    user = request.user
    uploaded_file = request.FILES.get('file')
    department_id = request.POST.get('department')
    folder_id = request.POST.get('folder_id')
    folder_name = (request.POST.get('folder_name') or '').strip()
    category_id = request.POST.get('category_id')

    department = scoped_departments(user).filter(id=department_id).first() if department_id else None
    if department is None:
        return _upload_error(request, 'Please select a valid department you have access to.')

    # --- Folder: select existing or create new ---------------------------------
    folder, folder_created = None, False
    if folder_id:
        folder = scoped_folders(user).filter(id=folder_id, department=department).first()
        if folder is None:
            return _upload_error(request, 'The selected folder does not exist in this department.')
    elif folder_name:
        if len(folder_name) > 200:
            return _upload_error(request, 'Folder name is too long (max 200 characters).')
        folder = Folder.objects.filter(name__iexact=folder_name, department=department, parent_folder=None).first()
        if folder is None:
            folder = Folder.objects.create(
                name=folder_name, department=department, icon='fa-folder', color='#2563eb',
                description=f'Created during document upload by {user.get_username()}', created_by=user,
            )
            folder_created = True
            log_activity(request, 'CREATE', module='Folders', obj=folder,
                         description=f'Created folder "{folder.name}" in {department.name} during upload')
        elif not folder.is_active:
            folder.is_active = True
            folder.save(update_fields=['is_active'])

    if not uploaded_file:
        if folder_created:
            if is_ajax(request):
                return JsonResponse({'status': 'success', 'message': f'Folder "{folder.name}" created.',
                                     'folder_id': folder.id, 'folder_created': True})
            messages.success(request, f'Folder "{folder.name}" created.')
            return redirect('/upload/')
        return _upload_error(request, 'Please choose a file to upload.')

    if folder is None:
        return _upload_error(request, 'Please select or create a folder.')

    # --- File validation -----------------------------------------------------
    ext = uploaded_file.name.rsplit('.', 1)[-1].lower() if '.' in uploaded_file.name else ''
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        return _upload_error(request, f'File type ".{ext}" is not permitted.')
    max_bytes = getattr(settings, 'ARCHIVE_MAX_UPLOAD_MB', 50) * 1024 * 1024
    if uploaded_file.size > max_bytes:
        return _upload_error(request, f'"{uploaded_file.name}" exceeds the {max_bytes // (1024 * 1024)} MB limit.')

    category_obj = DocumentCategory.objects.filter(id=category_id).first() if category_id else None
    if category_obj is None:
        return _upload_error(request, 'Please select a valid category.')

    is_confidential = (request.POST.get('is_confidential') == 'on'
                       and has_perm_code(user, 'document.view_confidential'))
    display_name = (request.POST.get('name') or uploaded_file.name).strip()[:255]

    document = Document(
        name=display_name,
        file_type=ext.upper(),
        size=format_size(uploaded_file.size),
        size_bytes=uploaded_file.size,
        category=category_obj.name,
        category_obj=category_obj,
        department=department,
        folder=folder,
        folder_name=folder.name,
        data=(request.POST.get('data') or '').strip()[:5000],
        is_confidential=is_confidential,
        status='APPROVED' if has_perm_code(user, 'document.edit') else 'PENDING',
        uploaded_by=user,
    )
    document.file = uploaded_file
    document.save()

    log_activity(request, 'UPLOAD', module='Documents', obj=document,
                 description=f'Uploaded "{document.name}" ({document.size}) to {department.name} / {folder.name}',
                 changes={'department': department.name, 'folder': folder.name, 'category': category_obj.name,
                          'confidential': is_confidential})

    msg = f'"{document.name}" uploaded to {folder.name}.'
    if is_ajax(request):
        return JsonResponse({
            'status': 'success', 'message': msg, 'document_id': document.id,
            'folder_id': folder.id, 'folder_name': folder.name, 'folder_created': folder_created,
        })
    Notification.objects.create(user=user, notification_type='SUCCESS', message=msg, link=f'/documents/{document.id}/')
    messages.success(request, msg)
    return redirect('/documents/')


@require_POST
@permission_required_code('document.upload')
def upload_complete(request):
    """Called once by the upload wizard after a batch finishes - one notification per batch."""
    count = int(request.POST.get('count') or 0)
    failed = int(request.POST.get('failed') or 0)
    folder = request.POST.get('folder', '')
    if count:
        Notification.objects.create(
            user=request.user, notification_type='SUCCESS' if not failed else 'WARNING',
            message=f'{count} document(s) uploaded to "{folder}"' + (f', {failed} failed.' if failed else '.'),
            link='/documents/',
        )
    return JsonResponse({'status': 'success'})


# ============================================
# FILE DELIVERY
# ============================================
@permission_required_code('document.view')
def download_document(request, document_id):
    document = get_object_or_404(Document, id=document_id)
    if not can_access_document(request.user, document):
        return deny(request, 'document.view', 'This document is outside your access scope.')

    as_attachment = request.GET.get('download') == '1'
    if as_attachment and not has_perm_code(request.user, 'document.download'):
        return deny(request, 'document.download')

    if not document.file:
        return JsonResponse({'status': 'error', 'message': 'This record has no attached file.'}, status=404)
    try:
        path = document.file.path
    except (ValueError, NotImplementedError):
        raise Http404('File unavailable')
    if not os.path.exists(path):
        log_activity(request, 'DOWNLOAD' if as_attachment else 'VIEW', module='Documents', obj=document,
                     description=f'File missing on storage for "{document.name}"', status='FAILED')
        return JsonResponse({'status': 'error', 'message': 'File not found on server.'}, status=404)

    ext = document.extension
    filename = document.name if document.name.lower().endswith(f'.{ext}') else f'{document.name}.{ext}'
    if as_attachment:
        document.increment_download_count()
        log_activity(request, 'DOWNLOAD', module='Documents', obj=document,
                     description=f'Downloaded "{document.name}"')
        return FileResponse(open(path, 'rb'), as_attachment=True, filename=filename)

    content_type = INLINE_TYPES.get(ext) or mimetypes.guess_type(path)[0] or 'application/octet-stream'
    if ext not in INLINE_TYPES:
        # Not previewable inline -> treat as a download (needs the download permission)
        if not has_perm_code(request.user, 'document.download'):
            return deny(request, 'document.download')
        document.increment_download_count()
        log_activity(request, 'DOWNLOAD', module='Documents', obj=document, description=f'Downloaded "{document.name}"')
        return FileResponse(open(path, 'rb'), as_attachment=True, filename=filename)
    response = FileResponse(open(path, 'rb'), content_type=content_type, filename=filename)  # inline
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    return response


# ============================================
# JSON APIs (used by explorer, search and preview)
# ============================================
@permission_required_code('document.view')
def get_documents_api(request):
    docs = _filtered_documents(request, scoped_documents(request.user)).select_related(
        'department', 'uploaded_by', 'folder')[:1000]
    return JsonResponse({'documents': [serialize_document(d) for d in docs]})


@permission_required_code('document.view')
def search_documents_api(request):
    keys = ('q', 'department', 'category', 'file_type', 'status', 'date_from', 'date_to')
    if not any(request.GET.get(k) for k in keys):
        return JsonResponse({'documents': []})
    docs = _filtered_documents(request, scoped_documents(request.user)).select_related(
        'department', 'uploaded_by', 'folder')[:200]
    results = [serialize_document(d) for d in docs]
    if request.GET.get('q'):
        log_activity(request, 'SEARCH', module='Documents',
                     description=f'Searched "{request.GET["q"][:100]}" - {len(results)} result(s)')
    return JsonResponse({'documents': results, 'count': len(results)})


@permission_required_code('document.view')
def get_document_detail(request, document_id):
    document = get_object_or_404(Document.objects.select_related('department', 'uploaded_by', 'folder'), id=document_id)
    if not can_access_document(request.user, document):
        return deny(request, 'document.view')
    return JsonResponse(serialize_document(document))


@permission_required_code('document.view')
def get_document_content(request, document_id):
    document = get_object_or_404(Document.objects.select_related('department', 'uploaded_by', 'folder'), id=document_id)
    if not can_access_document(request.user, document):
        return deny(request, 'document.view')

    document.increment_view_count()
    log_activity(request, 'VIEW', module='Documents', obj=document, description=f'Previewed "{document.name}"')

    payload = serialize_document(document)
    content = document.data or ''
    if document.file and payload['file_ext'] in ('txt', 'csv', 'log'):
        try:
            with open(document.file.path, 'r', encoding='utf-8', errors='replace') as fh:
                content = fh.read(100_000)
        except OSError:
            content = 'Unable to read file content.'
    payload['content'] = content
    payload['can_download'] = has_perm_code(request.user, 'document.download')
    return JsonResponse({'status': 'success', 'document': payload})


# ============================================
# FOLDERS
# ============================================
@permission_required_code('folder.view')
def folder_list(request):
    user = request.user
    folders = scoped_folders(user).select_related('department', 'category').annotate(
        doc_count=Count('documents', distinct=True),
        sub_count=Count('subfolders', filter=Q(subfolders__is_active=True), distinct=True),
    )
    if request.GET.get('department'):
        folders = folders.filter(department_id=request.GET['department'])
    search = request.GET.get('search', '').strip()
    if search:
        folders = folders.filter(Q(name__icontains=search) | Q(description__icontains=search)
                                 | Q(department__name__icontains=search))
    folders = folders.order_by('department__name', 'name')
    context = {
        'page_title': 'Folders',
        'nav': 'folders',
        'page': paginate(request, folders, per_page=24),
        'departments': scoped_departments(user),
        'search': search,
        'scope_notice': scope_notice(user),
    }
    return render(request, 'archive_app/folder_list.html', context)


@permission_required_code('folder.view', 'document.view')
def folder_detail(request, folder_id):
    folder = get_object_or_404(Folder.objects.select_related('department', 'category', 'created_by'), id=folder_id)
    if not can_access_folder(request.user, folder):
        return deny(request, 'document.view', 'This folder is outside your access scope.')

    documents = scoped_documents(request.user).filter(folder=folder).select_related('uploaded_by')
    subfolders = folder.subfolders.filter(is_active=True).annotate(doc_count=Count('documents'))

    breadcrumb, current = [], folder
    while current:
        breadcrumb.insert(0, current)
        current = current.parent_folder

    context = {
        'page_title': folder.name,
        'nav': 'folders',
        'folder': folder,
        'documents': documents,
        'subfolders': subfolders,
        'document_count': documents.count(),
        'subfolder_count': subfolders.count(),
        'breadcrumb': breadcrumb,
    }
    return render(request, 'archive_app/folder_detail.html', context)
