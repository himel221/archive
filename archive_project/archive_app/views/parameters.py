"""Master data management: file types, departments, categories and folders."""
from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..access import scoped_departments, scoped_folders
from ..audit import diff_fields, log_activity
from ..models import Department, DocumentCategory, FileType, Folder
from ..permissions import deny, has_perm_code, permission_required_code

TABS = {
    'file_type': ('File Types', 'fa-file-lines', 'file type'),
    'department': ('Departments', 'fa-building', 'department'),
    'category': ('Categories', 'fa-tags', 'category'),
    'folder': ('Folders', 'fa-folder', 'folder'),
}

ICONS = {
    'file_type': [('fa-file-pdf', 'PDF'), ('fa-file-word', 'Word'), ('fa-file-excel', 'Excel'),
                  ('fa-file-powerpoint', 'PowerPoint'), ('fa-file-image', 'Image'), ('fa-file-video', 'Video'),
                  ('fa-file-audio', 'Audio'), ('fa-file-lines', 'Text'), ('fa-file', 'Generic')],
    'department': [('fa-building', 'Building'), ('fa-building-columns', 'Bank'), ('fa-landmark', 'Landmark'),
                   ('fa-briefcase', 'Briefcase'), ('fa-users', 'People'), ('fa-scale-balanced', 'Legal'),
                   ('fa-coins', 'Finance'), ('fa-shield-halved', 'Risk'), ('fa-server', 'IT')],
    'category': [('fa-tag', 'Tag'), ('fa-folder-open', 'Folder'), ('fa-file-lines', 'File'),
                 ('fa-hand-holding-dollar', 'Loan'), ('fa-credit-card', 'Credit'),
                 ('fa-money-bill-wave', 'Finance'), ('fa-gavel', 'Legal'), ('fa-users', 'People'),
                 ('fa-book', 'Book'), ('fa-images', 'Images')],
}
COLORS = [('#1a5c9e', 'Corporate Blue'), ('#0f766e', 'Teal'), ('#15803d', 'Green'), ('#7c3aed', 'Purple'),
          ('#b91c1c', 'Red'), ('#c2410c', 'Orange'), ('#a16207', 'Amber'), ('#be185d', 'Pink'),
          ('#334155', 'Slate')]


# Master-data tab -> permission module (view/create/edit/delete)
TAB_MODULE = {'file_type': 'filetype', 'department': 'department', 'category': 'category', 'folder': 'folder'}


def _tab_rights(user, tab):
    module = TAB_MODULE[tab]
    rights = {a: has_perm_code(user, f'{module}.{a}') for a in ('view', 'create', 'edit', 'delete')}
    if tab == 'folder':
        # Folders are browsed under /folders/; this tab is for managing them.
        rights['view'] = rights['view'] and (rights['create'] or rights['edit'] or rights['delete'])
    return rights


@permission_required_code('filetype.view', 'department.view', 'category.view', 'folder.view', require_all=False)
def parameter_view(request):
    user = request.user
    allowed_tabs = [t for t in TABS if _tab_rights(user, t)['view']]
    if not allowed_tabs:
        return deny(request, 'department.view')
    submenu = request.GET.get('submenu') or allowed_tabs[0]
    if submenu not in allowed_tabs:
        submenu = allowed_tabs[0]

    q = request.GET.get('q', '').strip()
    file_types = FileType.objects.filter(is_active=True).annotate(doc_count=Count('documents'))
    departments = Department.objects.filter(is_active=True).annotate(
        doc_count=Count('documents', distinct=True), folder_count=Count('folders', distinct=True))
    categories = DocumentCategory.objects.filter(is_active=True).annotate(doc_count=Count('documents'))
    folders = scoped_folders(user).select_related('department', 'category').annotate(doc_count=Count('documents'))
    if q:
        file_types = file_types.filter(name__icontains=q)
        departments = departments.filter(name__icontains=q)
        categories = categories.filter(name__icontains=q)
        folders = folders.filter(name__icontains=q)

    title, icon, singular = TABS[submenu]
    context = {
        'page_title': 'Master Data',
        'nav': 'parameter',
        'active_submenu': submenu,
        'tabs': [(k, TABS[k][0], TABS[k][1]) for k in allowed_tabs],
        'tab_title': title,
        'tab_icon': icon,
        'tab_singular': singular,
        'q': q,
        'file_types': file_types,
        'departments': departments,
        'categories': categories,
        'category_types': DocumentCategory.CATEGORY_TYPES,
        'folders': folders.order_by('department__name', 'name'),
        'folder_departments': scoped_departments(user),
        'counts': {
            'file_type': FileType.objects.filter(is_active=True).count(),
            'department': Department.objects.filter(is_active=True).count(),
            'category': DocumentCategory.objects.filter(is_active=True).count(),
            'folder': scoped_folders(user).count(),
        },
        'rights': _tab_rights(user, submenu),
        'icons': ICONS,
        'colors': COLORS,
    }
    return render(request, 'archive_app/parameter.html', context)


def _back(tab):
    return redirect(f'/parameter/?submenu={tab}')


# ---------------------------------------------------------------------------
# File types
# ---------------------------------------------------------------------------
@require_POST
@permission_required_code('filetype.create')
def add_file_type(request):
    name = request.POST.get('file_type', '').strip().upper().lstrip('.')
    if not name:
        messages.error(request, 'Please enter a file type.')
    elif FileType.objects.filter(name__iexact=name, is_active=True).exists():
        messages.error(request, f'File type "{name}" already exists.')
    else:
        ft, created = FileType.objects.get_or_create(name=name, defaults={'created_by': request.user})
        ft.icon = request.POST.get('icon', 'fa-file')
        ft.description = request.POST.get('description', '').strip() or None
        ft.is_active = True
        ft.save()
        log_activity(request, 'CREATE', module='Master Data', obj=ft, description=f'Added file type "{name}"')
        messages.success(request, f'File type "{name}" added.')
    return _back('file_type')


@require_POST
@permission_required_code('filetype.edit')
def edit_file_type(request, file_type_id):
    ft = get_object_or_404(FileType, id=file_type_id)
    name = request.POST.get('file_type', '').strip().upper().lstrip('.')
    if not name:
        messages.error(request, 'File type cannot be empty.')
        return _back('file_type')
    if FileType.objects.filter(name__iexact=name).exclude(id=ft.id).exists():
        messages.error(request, f'File type "{name}" already exists.')
        return _back('file_type')
    new = {'name': name, 'icon': request.POST.get('icon', ft.icon),
           'description': request.POST.get('description', '').strip() or None}
    changes = diff_fields(ft, new)
    for k, v in new.items():
        setattr(ft, k, v)
    ft.extension = name.lower()
    ft.save()
    log_activity(request, 'UPDATE', module='Master Data', obj=ft, description=f'Updated file type "{name}"', changes=changes)
    messages.success(request, f'File type "{name}" updated.')
    return _back('file_type')


@require_POST
@permission_required_code('filetype.delete')
def delete_file_type(request, file_type_id):
    ft = get_object_or_404(FileType, id=file_type_id)
    name = ft.name
    log_activity(request, 'DELETE', module='Master Data', obj=ft, description=f'Deleted file type "{name}"')
    ft.delete()
    messages.success(request, f'File type "{name}" deleted.')
    return _back('file_type')


# ---------------------------------------------------------------------------
# Departments
# ---------------------------------------------------------------------------
def _department_values(request):
    return {
        'name': request.POST.get('department', '').strip(),
        'code': request.POST.get('code', '').strip().upper() or None,
        'head': request.POST.get('head', '').strip() or None,
        'email': request.POST.get('email', '').strip() or None,
        'phone': request.POST.get('phone', '').strip() or None,
        'location': request.POST.get('location', '').strip() or None,
        'icon': request.POST.get('icon', 'fa-building'),
        'color': request.POST.get('color', '#1a5c9e'),
        'description': request.POST.get('description', '').strip() or None,
    }


@require_POST
@permission_required_code('department.create')
def add_department(request):
    vals = _department_values(request)
    if not vals['name']:
        messages.error(request, 'Please enter a department name.')
        return _back('department')
    existing = Department.objects.filter(name__iexact=vals['name']).first()
    if existing and existing.is_active:
        messages.error(request, f'Department "{vals["name"]}" already exists.')
        return _back('department')
    vals['code'] = vals['code'] or vals['name'][:3].upper()
    if existing:  # re-activate an archived department of the same name
        for k, v in vals.items():
            setattr(existing, k, v)
        existing.is_active, existing.status = True, 'ACTIVE'
        existing.save()
        dept = existing
    else:
        dept = Department.objects.create(created_by=request.user, **vals)
    log_activity(request, 'CREATE', module='Master Data', obj=dept, description=f'Added department "{dept.name}"')
    messages.success(request, f'Department "{dept.name}" added.')
    return _back('department')


@require_POST
@permission_required_code('department.edit')
def edit_department(request, department_id):
    dept = get_object_or_404(Department, id=department_id)
    vals = _department_values(request)
    if not vals['name']:
        messages.error(request, 'Department name cannot be empty.')
        return _back('department')
    if Department.objects.filter(name__iexact=vals['name']).exclude(id=dept.id).exists():
        messages.error(request, f'Department "{vals["name"]}" already exists.')
        return _back('department')
    changes = diff_fields(dept, vals)
    for k, v in vals.items():
        setattr(dept, k, v)
    dept.save()
    log_activity(request, 'UPDATE', module='Master Data', obj=dept, description=f'Updated department "{dept.name}"',
                 changes=changes)
    messages.success(request, f'Department "{dept.name}" updated.')
    return _back('department')


@require_POST
@permission_required_code('department.delete')
def delete_department(request, department_id):
    dept = get_object_or_404(Department, id=department_id)
    doc_count, folder_count = dept.documents.count(), dept.folders.count()
    if doc_count or folder_count:
        messages.error(request, f'"{dept.name}" cannot be deleted: it still contains {doc_count} document(s) and '
                                f'{folder_count} folder(s). Move or delete them first.')
        log_activity(request, 'DELETE', module='Master Data', obj=dept, status='FAILED',
                     description=f'Blocked deletion of non-empty department "{dept.name}"')
        return _back('department')
    name = dept.name
    log_activity(request, 'DELETE', module='Master Data', obj=dept, description=f'Deleted department "{name}"')
    dept.delete()
    messages.success(request, f'Department "{name}" deleted.')
    return _back('department')


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------
def _category_values(request):
    ctype = request.POST.get('category_type', 'OTHER')
    return {
        'name': request.POST.get('category_name', '').strip(),
        'category_type': ctype if ctype in dict(DocumentCategory.CATEGORY_TYPES) else 'OTHER',
        'icon': request.POST.get('category_icon', 'fa-tag'),
        'color': request.POST.get('category_color', '#1a5c9e'),
        'description': request.POST.get('description', '').strip() or None,
    }


@require_POST
@permission_required_code('category.create')
def add_category(request):
    vals = _category_values(request)
    if not vals['name']:
        messages.error(request, 'Please enter a category name.')
        return _back('category')
    existing = DocumentCategory.objects.filter(name__iexact=vals['name']).first()
    if existing and existing.is_active:
        messages.error(request, f'Category "{vals["name"]}" already exists.')
        return _back('category')
    if existing:
        for k, v in vals.items():
            setattr(existing, k, v)
        existing.is_active = True
        existing.save()
        cat = existing
    else:
        cat = DocumentCategory.objects.create(created_by=request.user, **vals)
    log_activity(request, 'CREATE', module='Master Data', obj=cat, description=f'Added category "{cat.name}"')
    messages.success(request, f'Category "{cat.name}" added.')
    return _back('category')


@require_POST
@permission_required_code('category.edit')
def edit_category(request, category_id):
    cat = get_object_or_404(DocumentCategory, id=category_id)
    vals = _category_values(request)
    if not vals['name']:
        messages.error(request, 'Category name cannot be empty.')
        return _back('category')
    if DocumentCategory.objects.filter(name__iexact=vals['name']).exclude(id=cat.id).exists():
        messages.error(request, f'Category "{vals["name"]}" already exists.')
        return _back('category')
    old_name = cat.name
    changes = diff_fields(cat, vals)
    for k, v in vals.items():
        setattr(cat, k, v)
    cat.save()
    if old_name != cat.name:  # keep the denormalised label on documents in sync
        cat.documents.update(category=cat.name)
    log_activity(request, 'UPDATE', module='Master Data', obj=cat, description=f'Updated category "{cat.name}"',
                 changes=changes)
    messages.success(request, f'Category "{cat.name}" updated.')
    return _back('category')


@require_POST
@permission_required_code('category.delete')
def delete_category(request, category_id):
    cat = get_object_or_404(DocumentCategory, id=category_id)
    doc_count = cat.documents.count()
    if doc_count:
        messages.error(request, f'"{cat.name}" cannot be deleted: {doc_count} document(s) use this category.')
        log_activity(request, 'DELETE', module='Master Data', obj=cat, status='FAILED',
                     description=f'Blocked deletion of category "{cat.name}" in use by {doc_count} document(s)')
        return _back('category')
    name = cat.name
    log_activity(request, 'DELETE', module='Master Data', obj=cat, description=f'Deleted category "{name}"')
    cat.delete()
    messages.success(request, f'Category "{name}" deleted.')
    return _back('category')


# ---------------------------------------------------------------------------
# Folders
# ---------------------------------------------------------------------------
@require_POST
@permission_required_code('folder.create')
def add_folder(request):
    name = request.POST.get('folder_name', '').strip()
    department = scoped_departments(request.user).filter(id=request.POST.get('department_id') or 0).first()
    if not name or department is None:
        messages.error(request, 'Folder name and a department you have access to are required.')
        return _back('folder')
    if Folder.objects.filter(name__iexact=name, department=department, parent_folder=None).exists():
        messages.warning(request, f'Folder "{name}" already exists in {department.name}.')
        return _back('folder')
    category = DocumentCategory.objects.filter(id=request.POST.get('category_id') or 0).first()
    folder = Folder.objects.create(
        name=name, department=department, category=category,
        description=request.POST.get('folder_description', '').strip() or None,
        icon='fa-folder', color='#a16207', created_by=request.user,
    )
    log_activity(request, 'CREATE', module='Folders', obj=folder,
                 description=f'Created folder "{name}" in {department.name}')
    messages.success(request, f'Folder "{name}" created.')
    return _back('folder')


@require_POST
@permission_required_code('folder.edit')
def edit_folder(request, folder_id):
    folder = get_object_or_404(Folder, id=folder_id)
    if not scoped_folders(request.user).filter(id=folder.id).exists():
        return deny(request, 'folder.view', 'This folder is outside your access scope.')
    name = request.POST.get('folder_name', '').strip()
    if not name:
        messages.error(request, 'Folder name cannot be empty.')
        return _back('folder')
    if Folder.objects.filter(name__iexact=name, department=folder.department,
                             parent_folder=folder.parent_folder).exclude(id=folder.id).exists():
        messages.error(request, f'A folder named "{name}" already exists in {folder.department.name}.')
        return _back('folder')
    vals = {
        'name': name,
        'description': request.POST.get('folder_description', '').strip() or None,
        'category': DocumentCategory.objects.filter(id=request.POST.get('category_id') or 0).first(),
    }
    changes = diff_fields(folder, vals)
    for k, v in vals.items():
        setattr(folder, k, v)
    folder.save()
    if 'name' in changes:
        folder.documents.update(folder_name=folder.name)
    log_activity(request, 'UPDATE', module='Folders', obj=folder, description=f'Updated folder "{folder.name}"',
                 changes=changes)
    messages.success(request, f'Folder "{folder.name}" updated.')
    return _back('folder')


@require_POST
@permission_required_code('folder.delete')
def delete_folder(request, folder_id):
    folder = get_object_or_404(Folder, id=folder_id)
    if not scoped_folders(request.user).filter(id=folder.id).exists():
        return deny(request, 'folder.view', 'This folder is outside your access scope.')
    doc_count, sub_count = folder.documents.count(), folder.subfolders.count()
    if doc_count or sub_count:
        messages.error(request, f'"{folder.name}" cannot be deleted: it contains {doc_count} document(s) and '
                                f'{sub_count} subfolder(s).')
        log_activity(request, 'DELETE', module='Folders', obj=folder, status='FAILED',
                     description=f'Blocked deletion of non-empty folder "{folder.name}"')
        return _back('folder')
    name = folder.name
    log_activity(request, 'DELETE', module='Folders', obj=folder, description=f'Deleted folder "{name}"')
    folder.delete()
    messages.success(request, f'Folder "{name}" deleted.')
    return _back('folder')
