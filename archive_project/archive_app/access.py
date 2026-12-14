"""
Row-level access scoping.

Users without `document.view_all` only see records belonging to their home
department plus any department granted to them through an active
DepartmentAccess grant (Access Control module). Users without
`document.view_confidential` never see confidential documents (except the ones
they uploaded themselves).
"""
from django.db.models import Q

from .models import Department, DepartmentAccess, Document, Folder
from .permissions import get_user_department, has_perm_code


def has_global_scope(user):
    return has_perm_code(user, 'document.view_all')


def allowed_department_ids(user):
    """Home department + actively granted departments (cached per request on the user object)."""
    cached = getattr(user, '_archive_dept_ids', None)
    if cached is not None:
        return cached
    ids = set(DepartmentAccess.objects.active().filter(user=user).values_list('department_id', flat=True))
    home = get_user_department(user)
    if home:
        ids.add(home.pk)
    user._archive_dept_ids = frozenset(ids)
    return user._archive_dept_ids


def scoped_departments(user):
    qs = Department.objects.filter(is_active=True)
    if has_global_scope(user):
        return qs
    return qs.filter(pk__in=allowed_department_ids(user))


def scoped_folders(user):
    qs = Folder.objects.filter(is_active=True)
    if has_global_scope(user):
        return qs
    return qs.filter(department_id__in=allowed_department_ids(user))


def scoped_documents(user):
    qs = Document.objects.all()
    if not has_global_scope(user):
        qs = qs.filter(department_id__in=allowed_department_ids(user))
    if not has_perm_code(user, 'document.view_confidential'):
        qs = qs.filter(Q(is_confidential=False) | Q(uploaded_by=user))
    return qs


def can_access_document(user, document):
    return scoped_documents(user).filter(pk=document.pk).exists()


def can_access_folder(user, folder):
    return scoped_folders(user).filter(pk=folder.pk).exists()


def scope_notice(user):
    """Human-readable explanation shown when a user's view is restricted."""
    if has_global_scope(user):
        return None
    names = list(Department.objects.filter(pk__in=allowed_department_ids(user)).values_list('name', flat=True))
    if not names:
        return ('Your account is not assigned to a department yet, so no records are visible. '
                'Please contact your system administrator.')
    if len(names) == 1:
        return f'Showing records for your department: {names[0]}.'
    return f'Showing records for your departments: {", ".join(sorted(names))}.'
