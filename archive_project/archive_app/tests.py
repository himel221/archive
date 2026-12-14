import shutil
import tempfile
import time

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from .models import AuditLog, Department, DepartmentAccess, Document, DocumentCategory, Folder, LoginLog, Role

TEMP_MEDIA = tempfile.mkdtemp()
PASSWORD = 'Str0ng-Passw0rd!'


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ArchiveTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.loan = Department.objects.create(name='Loan', code='LN')
        self.hr = Department.objects.create(name='HR', code='HR')
        self.cat = DocumentCategory.objects.create(name='Agreements')
        self.loan_folder = Folder.objects.create(name='Customer A', department=self.loan)
        self.hr_folder = Folder.objects.create(name='Staff B', department=self.hr)
        self.loan_doc = Document.objects.create(name='loan.pdf', file_type='PDF', department=self.loan,
                                                folder=self.loan_folder, folder_name='Customer A', category='Agreements')
        self.hr_doc = Document.objects.create(name='hr.pdf', file_type='PDF', department=self.hr,
                                              folder=self.hr_folder, folder_name='Staff B', category='Agreements')
        self.secret_doc = Document.objects.create(name='secret.pdf', file_type='PDF', department=self.loan,
                                                  folder=self.loan_folder, folder_name='Customer A',
                                                  category='Agreements', is_confidential=True)

    def make_user(self, username, role_code, department=None, **extra):
        user = User.objects.create_user(username=username, password=PASSWORD, email=f'{username}@example.com', **extra)
        user.profile.role = Role.objects.get(code=role_code)
        user.profile.department = department
        user.profile.approved_at = user.date_joined
        user.profile.save()
        return user

    def login(self, user):
        self.client.force_login(user)


class RoleSeedTests(ArchiveTestCase):
    def test_default_roles_exist(self):
        self.assertEqual(
            set(Role.objects.values_list('code', flat=True)),
            {'SUPER_ADMIN', 'ADMIN', 'MANAGER', 'OFFICER', 'AUDITOR', 'VIEWER'},
        )


class AccessControlTests(ArchiveTestCase):
    def test_viewer_cannot_open_admin_pages(self):
        self.login(self.make_user('viewer', 'VIEWER', self.loan))
        for url in ('/parameter/', '/users/', '/roles/', '/logs/activity/', '/logs/login/', '/upload/'):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertTrue(AuditLog.objects.filter(action='ACCESS_DENIED').exists())

    def test_viewer_cannot_post_master_data(self):
        self.login(self.make_user('viewer', 'VIEWER', self.loan))
        self.client.post('/parameter/add-department/', {'department': 'Hacked'})
        self.assertFalse(Department.objects.filter(name='Hacked').exists())

    def test_admin_can_manage_master_data(self):
        self.login(self.make_user('boss', 'ADMIN'))
        self.client.post('/parameter/add-department/', {'department': 'Treasury'})
        self.assertTrue(Department.objects.filter(name='Treasury').exists())
        self.assertTrue(AuditLog.objects.filter(action='CREATE', module='Master Data').exists())

    def test_department_scoping(self):
        self.login(self.make_user('officer', 'OFFICER', self.loan))
        names = {d['name'] for d in self.client.get('/api/documents/').json()['documents']}
        self.assertEqual(names, {'loan.pdf'})  # no HR, no confidential
        self.assertEqual(self.client.get(f'/documents/{self.hr_doc.id}/').status_code, 403)
        self.assertEqual(self.client.get(f'/documents/{self.secret_doc.id}/').status_code, 403)

    def test_unassigned_scoped_user_sees_nothing(self):
        self.login(self.make_user('lost', 'OFFICER'))
        self.assertEqual(self.client.get('/api/documents/').json()['documents'], [])

    def test_auditor_sees_everything_read_only(self):
        self.login(self.make_user('audit', 'AUDITOR'))
        self.assertEqual(len(self.client.get('/api/documents/').json()['documents']), 3)
        self.assertEqual(self.client.get('/logs/login/').status_code, 200)
        self.assertEqual(self.client.post(f'/documents/{self.loan_doc.id}/delete/').status_code, 403)

    def test_role_permission_change_takes_effect(self):
        user = self.make_user('viewer', 'VIEWER', self.loan)
        self.login(user)
        self.assertEqual(self.client.get('/upload/').status_code, 403)
        role = Role.objects.get(code='VIEWER')
        role.permissions = role.permissions + ['document.upload']
        role.save()
        self.assertEqual(self.client.get('/upload/').status_code, 200)

    def test_media_documents_not_publicly_served(self):
        self.assertEqual(self.client.get('/media/documents/2026/01/01/x.pdf').status_code, 404)


class PageRenderTests(ArchiveTestCase):
    def test_all_pages_render_for_superuser(self):
        admin = User.objects.create_superuser('root', 'root@example.com', PASSWORD)
        self.login(admin)
        urls = ['/dashboard/', '/documents/', '/documents/?view=browse', '/documents/?q=loan&sort=-name',
                f'/documents/{self.loan_doc.id}/', '/folders/', f'/folders/{self.loan_folder.id}/', '/upload/',
                '/parameter/?submenu=file_type', '/parameter/?submenu=department', '/parameter/?submenu=category',
                '/parameter/?submenu=folder', '/settings/', '/settings/?tab=security', '/notifications/',
                '/users/', '/users/new/', f'/users/{admin.id}/', '/roles/', '/logs/activity/', '/logs/login/']
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_csv_exports(self):
        self.login(User.objects.create_superuser('root', 'root@example.com', PASSWORD))
        for url in ('/logs/activity/?export=csv', '/logs/login/?export=csv'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertIn('text/csv', response['Content-Type'])
            b''.join(response.streaming_content)

    def test_anonymous_redirected_to_login(self):
        response = self.client.get('/dashboard/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response['Location'])
        self.assertEqual(self.client.get('/login/').status_code, 200)
        self.assertEqual(self.client.get('/register/').status_code, 200)


class LoginLogTests(ArchiveTestCase):
    def test_success_and_logout_logged(self):
        self.make_user('alice', 'OFFICER', self.loan)
        response = self.client.post('/login/', {'username': 'alice', 'password': PASSWORD})
        self.assertRedirects(response, '/dashboard/', fetch_redirect_response=False)
        self.client.post('/logout/')
        events = list(LoginLog.objects.filter(username='alice').values_list('event', flat=True))
        self.assertIn('LOGIN_SUCCESS', events)
        self.assertIn('LOGOUT', events)

    def test_generic_error_and_failure_logged(self):
        self.make_user('alice', 'OFFICER', self.loan)
        response = self.client.post('/login/', {'username': 'alice', 'password': 'wrong'})
        self.assertContains(response, 'Invalid username or password', status_code=401)
        response = self.client.post('/login/', {'username': 'nobody', 'password': 'wrong'})
        self.assertContains(response, 'Invalid username or password', status_code=401)
        self.assertEqual(LoginLog.objects.filter(event='LOGIN_FAILED').count(), 2)

    def test_lockout_after_threshold(self):
        self.make_user('alice', 'OFFICER', self.loan)
        for _ in range(5):
            self.client.post('/login/', {'username': 'alice', 'password': 'wrong'})
        self.assertTrue(LoginLog.objects.filter(username='alice', event='LOCKED_OUT').exists())
        # Correct password is refused while locked
        response = self.client.post('/login/', {'username': 'alice', 'password': PASSWORD})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_safe_next_redirect(self):
        self.make_user('alice', 'OFFICER', self.loan)
        r = self.client.post('/login/', {'username': 'alice', 'password': PASSWORD, 'next': 'https://evil.example/'})
        self.assertEqual(r['Location'], '/dashboard/')


class RegistrationTests(ArchiveTestCase):
    def test_registration_requires_approval(self):
        response = self.client.post('/register/', {
            'first_name': 'New', 'username': 'newbie', 'email': 'new@example.com',
            'password': PASSWORD, 'confirm_password': PASSWORD, 'agree_terms': 'on',
        })
        self.assertRedirects(response, '/login/', fetch_redirect_response=False)
        user = User.objects.get(username='newbie')
        self.assertFalse(user.is_active)
        self.assertEqual(user.profile.role.code, 'VIEWER')
        response = self.client.post('/login/', {'username': 'newbie', 'password': PASSWORD})
        self.assertContains(response, 'awaiting administrator approval', status_code=403)
        self.assertTrue(LoginLog.objects.filter(username='newbie', event='INACTIVE').exists())

    def test_admin_approves_user(self):
        pending = User.objects.create_user('p', password=PASSWORD, is_active=False)
        self.login(self.make_user('boss', 'ADMIN'))
        self.client.post(f'/users/{pending.id}/status/', {'action': 'approve'})
        pending.refresh_from_db()
        self.assertTrue(pending.is_active)
        self.assertTrue(AuditLog.objects.filter(action='APPROVE').exists())


class UserAdminTests(ArchiveTestCase):
    def test_created_user_must_change_password(self):
        self.login(self.make_user('boss', 'ADMIN'))
        self.client.post('/users/new/', {
            'username': 'fresh', 'email': 'fresh@example.com', 'first_name': 'Fresh',
            'role': Role.objects.get(code='OFFICER').id, 'department': self.loan.id, 'password': PASSWORD,
        })
        fresh = User.objects.get(username='fresh')
        self.assertTrue(fresh.profile.must_change_password)
        self.client.logout()
        self.client.force_login(fresh)
        self.assertRedirects(self.client.get('/dashboard/'), '/settings/password/', fetch_redirect_response=False)
        self.client.post('/settings/password/', {'current_password': PASSWORD, 'new_password': 'An0ther-Secret#9',
                                                 'confirm_password': 'An0ther-Secret#9'})
        fresh.refresh_from_db()
        self.assertFalse(fresh.profile.must_change_password)
        self.assertEqual(self.client.get('/dashboard/').status_code, 200)

    def test_admin_cannot_grant_super_admin(self):
        self.login(self.make_user('boss', 'ADMIN'))
        self.client.post('/users/new/', {
            'username': 'sneaky', 'email': 's@example.com', 'first_name': 'S',
            'role': Role.objects.get(code='SUPER_ADMIN').id,
        })
        self.assertFalse(User.objects.filter(username='sneaky').exists())

    def test_deactivate_ends_sessions(self):
        victim = self.make_user('victim', 'OFFICER', self.loan)
        other = self.client_class()
        other.force_login(victim)
        self.assertEqual(other.get('/dashboard/').status_code, 200)
        self.login(self.make_user('boss', 'ADMIN'))
        self.client.post(f'/users/{victim.id}/status/', {'action': 'deactivate'})
        self.assertEqual(other.get('/dashboard/').status_code, 302)


class DocumentWorkflowTests(ArchiveTestCase):
    def upload(self, **extra):
        data = {'department': self.loan.id, 'folder_name': 'New Folder', 'category_id': self.cat.id,
                'file': SimpleUploadedFile('statement.pdf', b'%PDF-1.4 test', content_type='application/pdf')}
        data.update(extra)
        return self.client.post('/upload/', data, HTTP_X_REQUESTED_WITH='XMLHttpRequest')

    def test_upload_creates_folder_document_and_logs(self):
        self.login(self.make_user('officer', 'OFFICER', self.loan))
        response = self.upload()
        self.assertEqual(response.json()['status'], 'success')
        doc = Document.objects.get(name='statement.pdf')
        self.assertEqual(doc.folder.name, 'New Folder')
        self.assertEqual(doc.size_bytes, len(b'%PDF-1.4 test'))
        self.assertTrue(AuditLog.objects.filter(action='UPLOAD', object_id=doc.id).exists())
        self.assertTrue(AuditLog.objects.filter(action='CREATE', module='Folders').exists())

    def test_upload_rejects_other_department_and_bad_extension(self):
        self.login(self.make_user('officer', 'OFFICER', self.loan))
        self.assertEqual(self.upload(department=self.hr.id).status_code, 400)
        bad = SimpleUploadedFile('evil.exe', b'MZ', content_type='application/octet-stream')
        self.assertEqual(self.upload(file=bad).status_code, 400)

    def test_download_logged_and_counted(self):
        self.login(self.make_user('officer', 'OFFICER', self.loan))
        self.upload()
        doc = Document.objects.get(name='statement.pdf')
        response = self.client.get(f'/api/download/{doc.id}/?download=1')
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment', response['Content-Disposition'])
        b''.join(response.streaming_content)
        response.close()
        doc.refresh_from_db()
        self.assertEqual(doc.download_count, 1)
        self.assertTrue(AuditLog.objects.filter(action='DOWNLOAD', object_id=doc.id).exists())

    def test_delete_blocked_for_non_empty_folder_and_department(self):
        self.login(self.make_user('boss', 'ADMIN'))
        self.client.post(f'/parameter/delete-folder/{self.loan_folder.id}/')
        self.client.post(f'/parameter/delete-department/{self.loan.id}/')
        self.assertTrue(Folder.objects.filter(id=self.loan_folder.id).exists())
        self.assertTrue(Department.objects.filter(id=self.loan.id).exists())

    def test_edit_records_changes(self):
        self.login(self.make_user('mgr', 'MANAGER', self.loan))
        self.client.post(f'/documents/{self.loan_doc.id}/edit/', {'name': 'renamed.pdf', 'status': 'APPROVED'})
        log = AuditLog.objects.get(action='UPDATE', object_id=self.loan_doc.id)
        self.assertEqual(log.changes['name'], ['loan.pdf', 'renamed.pdf'])

    def test_search_filters_applied(self):
        self.login(self.make_user('audit', 'AUDITOR'))
        docs = self.client.get(f'/api/search-documents/?department={self.hr.id}').json()['documents']
        self.assertEqual([d['name'] for d in docs], ['hr.pdf'])


@override_settings(ARCHIVE_IDLE_TIMEOUT_MINUTES=1)
class SessionTimeoutTests(ArchiveTestCase):
    def test_idle_session_expires(self):
        user = self.make_user('alice', 'OFFICER', self.loan)
        self.login(user)
        self.client.get('/dashboard/')
        session = self.client.session
        session['_last_activity'] = int(time.time()) - 3600
        session.save()
        response = self.client.get('/dashboard/')
        self.assertEqual(response.status_code, 302)
        self.assertTrue(LoginLog.objects.filter(username='alice', event='SESSION_TIMEOUT').exists())


class AccessControlModuleTests(ArchiveTestCase):
    def test_pages_render(self):
        self.login(User.objects.create_superuser('root', 'root@example.com', PASSWORD))
        for url in ('/access/', '/access/matrix/', '/access/grants/', '/access/grants/?state=all',
                    '/access/review/', '/access/review/?flag=admin', '/access/review/?export=csv'):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_viewer_blocked_from_module(self):
        self.login(self.make_user('viewer', 'VIEWER', self.loan))
        for url in ('/access/', '/access/matrix/', '/access/grants/', '/access/review/'):
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_auditor_reads_but_cannot_grant_or_edit_matrix(self):
        auditor = self.make_user('audit', 'AUDITOR')
        target = self.make_user('officer', 'OFFICER', self.loan)
        self.login(auditor)
        self.assertEqual(self.client.get('/access/review/').status_code, 200)
        self.assertEqual(self.client.get('/access/matrix/').status_code, 403)
        self.client.post('/access/grants/new/', {'user': target.id, 'department': self.hr.id, 'reason': 'cover leave'})
        self.assertFalse(DepartmentAccess.objects.exists())

    def test_grant_widens_scope_and_revoke_removes_it(self):
        officer = self.make_user('officer', 'OFFICER', self.loan)
        self.login(self.make_user('boss', 'ADMIN'))
        self.client.post('/access/grants/new/', {'user': officer.id, 'department': self.hr.id,
                                                 'reason': 'Covering HR desk'})
        grant = DepartmentAccess.objects.get(user=officer)
        self.assertTrue(AuditLog.objects.filter(action='PERMISSION_CHANGE', module='Access Control').exists())

        officer_client = self.client_class()
        officer_client.force_login(officer)
        names = {d['name'] for d in officer_client.get('/api/documents/').json()['documents']}
        self.assertEqual(names, {'loan.pdf', 'hr.pdf'})

        self.client.post(f'/access/grants/{grant.id}/revoke/')
        names = {d['name'] for d in officer_client.get('/api/documents/').json()['documents']}
        self.assertEqual(names, {'loan.pdf'})

    def test_expired_grant_gives_no_access(self):
        from datetime import timedelta
        from django.utils import timezone
        officer = self.make_user('officer', 'OFFICER', self.loan)
        DepartmentAccess.objects.create(user=officer, department=self.hr, reason='old',
                                        expires_at=timezone.now() - timedelta(days=1))
        self.login(officer)
        self.assertEqual(self.client.get(f'/documents/{self.hr_doc.id}/').status_code, 403)

    def test_grant_validation(self):
        officer = self.make_user('officer', 'OFFICER', self.loan)
        self.login(self.make_user('boss', 'ADMIN'))
        self.client.post('/access/grants/new/', {'user': officer.id, 'department': self.loan.id, 'reason': 'home dept'})
        self.client.post('/access/grants/new/', {'user': officer.id, 'department': self.hr.id, 'reason': 'x'})
        self.client.post('/access/grants/new/', {'user': officer.id, 'department': self.hr.id, 'reason': 'valid reason',
                                                 'expires_on': '2000-01-01'})
        self.assertFalse(DepartmentAccess.objects.exists())

    def test_matrix_updates_roles(self):
        self.login(User.objects.create_superuser('root', 'root@example.com', PASSWORD))
        viewer = Role.objects.get(code='VIEWER')
        data = {f'perm_{r.id}': r.permissions for r in Role.objects.all()}
        data[f'perm_{viewer.id}'] = ['document.view', 'document.download', 'document.upload']
        self.client.post('/access/matrix/', data)
        viewer.refresh_from_db()
        self.assertIn('document.upload', viewer.permissions)
        self.assertEqual(AuditLog.objects.filter(action='PERMISSION_CHANGE', module='Roles').count(), 1)

    def test_matrix_cannot_lock_out_self(self):
        admin_role = Role.objects.get(code='ADMIN')
        admin_role.permissions = admin_role.permissions + ['role.view', 'role.edit']
        admin_role.save()
        self.login(self.make_user('boss', 'ADMIN'))
        data = {f'perm_{r.id}': r.permissions for r in Role.objects.all()}
        data[f'perm_{admin_role.id}'] = ['document.view']
        self.client.post('/access/matrix/', data)
        admin_role.refresh_from_db()
        self.assertIn('role.edit', admin_role.permissions)

    def test_disabled_role_removes_permissions_and_clone(self):
        user = self.make_user('officer', 'OFFICER', self.loan)
        self.login(User.objects.create_superuser('root', 'root@example.com', PASSWORD))
        officer_role = Role.objects.get(code='OFFICER')
        self.client.post(f'/roles/{officer_role.id}/toggle/')
        officer_role.refresh_from_db()
        self.assertFalse(officer_role.is_active)
        other = self.client_class()
        other.force_login(user)
        self.assertEqual(other.get('/documents/').status_code, 403)
        self.client.post(f'/roles/{officer_role.id}/clone/')
        clone = Role.objects.get(name='Records Officer (copy)')
        self.assertEqual(clone.permissions, officer_role.permissions)
        self.assertFalse(clone.is_system)


class CrudPermissionTests(ArchiveTestCase):
    """Module x View/Create/Edit/Delete permissions and per-user overrides."""

    def make_role(self, code, perms):
        return Role.objects.create(code=code, name=code.title(), permissions=perms, level=30)

    def test_legacy_codes_converted(self):
        import importlib
        mig = importlib.import_module('archive_app.migrations.0009_crud_permissions')
        out = mig.convert(['document.view', 'parameter.manage', 'user.manage', 'log.activity.view', 'log.export'])
        for code in ('dashboard.view', 'folder.view', 'department.delete', 'filetype.create', 'category.edit',
                     'user.approve', 'access.grant', 'log.activity.export'):
            self.assertIn(code, out)
        self.assertNotIn('log.login.export', out)
        self.assertNotIn('parameter.manage', out)
        # roles in the test database went through the same conversion
        self.assertIn('folder.view', Role.objects.get(code='VIEWER').permissions)

    def test_create_edit_delete_imply_view(self):
        from .permissions import normalize_permissions
        self.assertEqual(normalize_permissions(['folder.delete', 'bogus']), ['folder.view', 'folder.delete'])

    def test_view_only_master_data(self):
        self.make_role('CLERK', ['department.view'])
        clerk = self.make_user('clerk', 'CLERK', self.loan)
        self.login(clerk)
        page = self.client.get('/parameter/?submenu=department')
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, '<i class="fa-solid fa-plus"></i> Add department')
        self.assertNotContains(page, '/parameter/delete-department/')
        self.assertContains(page, 'View only')
        self.assertEqual(self.client.post('/parameter/add-department/', {'department_name': 'X'}).status_code, 403)
        self.assertEqual(self.client.post(f'/parameter/delete-department/{self.hr.id}/').status_code, 403)

    def test_create_without_delete(self):
        self.make_role('FOLDERS', ['folder.view', 'folder.create'])
        self.login(self.make_user('f', 'FOLDERS', self.loan))
        page = self.client.get('/parameter/?submenu=folder')
        self.assertContains(page, '<i class="fa-solid fa-plus"></i> Add folder')
        self.assertNotContains(page, '/parameter/delete-folder/')
        self.assertEqual(self.client.post(f'/parameter/delete-folder/{self.loan_folder.id}/').status_code, 403)

    def test_sidebar_follows_permissions(self):
        self.login(self.make_user('viewer', 'VIEWER', self.loan))
        page = self.client.get('/dashboard/')
        self.assertContains(page, 'href="/documents/"')
        self.assertNotContains(page, 'href="/parameter/"')
        self.assertNotContains(page, 'href="/users/"')
        self.assertNotContains(page, 'href="/logs/activity/"')

    def test_dashboard_hidden_redirects_to_first_module(self):
        self.make_role('DOCS', ['document.view'])
        self.login(self.make_user('d', 'DOCS', self.loan))
        self.assertRedirects(self.client.get('/dashboard/'), '/documents/', fetch_redirect_response=False)

    def test_user_override_add_and_remove(self):
        viewer = self.make_user('viewer', 'VIEWER', self.loan)
        self.login(User.objects.create_superuser('root', 'root@example.com', PASSWORD))
        role = set(Role.objects.get(code='VIEWER').permissions)
        wanted = (role | {'log.activity.view'}) - {'document.view', 'document.download'}
        self.client.post(f'/users/{viewer.id}/permissions/', {'permissions': sorted(wanted)})
        viewer.refresh_from_db()
        self.assertEqual(viewer.profile.extra_permissions, ['log.activity.view'])
        self.assertEqual(viewer.profile.revoked_permissions, ['document.download', 'document.view'])

        other = self.client_class()
        other.force_login(viewer)
        self.assertEqual(other.get('/logs/activity/').status_code, 200)
        self.assertEqual(other.get('/documents/').status_code, 403)

        self.client.post(f'/users/{viewer.id}/permissions/', {'reset': '1'})
        viewer.refresh_from_db()
        self.assertEqual((viewer.profile.extra_permissions, viewer.profile.revoked_permissions), ([], []))
        self.assertEqual(other.get('/documents/').status_code, 200)

    def test_no_privilege_escalation(self):
        self.make_role('SECOFF', ['user.view', 'role.view', 'role.edit', 'document.view'])
        sec = self.make_user('sec', 'SECOFF', self.loan)
        viewer = self.make_user('viewer', 'VIEWER', self.loan)
        self.login(sec)
        perms = Role.objects.get(code='VIEWER').permissions + ['log.login.view']
        self.client.post(f'/users/{viewer.id}/permissions/', {'permissions': perms})
        viewer.refresh_from_db()
        self.assertEqual(viewer.profile.extra_permissions, [])
        # cannot edit own permissions either
        self.client.post(f'/users/{sec.id}/permissions/', {'permissions': ['user.view']})
        sec.refresh_from_db()
        self.assertEqual(sec.profile.revoked_permissions, [])
        # and an admin without role.edit cannot change permissions at all
        self.login(self.make_user('boss', 'ADMIN'))
        self.assertEqual(self.client.post(f'/users/{viewer.id}/permissions/', {'reset': '1'}).status_code, 403)

    def test_role_editor_saves_with_dependencies(self):
        self.login(User.objects.create_superuser('root', 'root@example.com', PASSWORD))
        officer = Role.objects.get(code='OFFICER')
        self.client.post(f'/roles/{officer.id}/', {'name': officer.name, 'level': 40,
                                                   'permissions': ['dashboard.view', 'document.edit', 'category.delete']})
        officer.refresh_from_db()
        self.assertEqual(set(officer.permissions),
                         {'dashboard.view', 'document.view', 'document.edit', 'category.view', 'category.delete'})
        page = self.client.get(f'/roles/?role={officer.id}')
        self.assertContains(page, 'data-perm-grid')

    def test_new_role_copies_template(self):
        self.login(User.objects.create_superuser('root', 'root@example.com', PASSWORD))
        auditor = Role.objects.get(code='AUDITOR')
        self.client.post('/roles/new/', {'name': 'Branch Auditor', 'copy_from': auditor.id})
        self.assertEqual(set(Role.objects.get(name='Branch Auditor').permissions), set(auditor.permissions))

    def test_status_actions_need_matching_right(self):
        self.make_role('APPROVER', ['user.view', 'user.approve'])
        self.login(self.make_user('approver', 'APPROVER'))
        pending = User.objects.create_user('newbie', password=PASSWORD, is_active=False)
        active = self.make_user('viewer', 'VIEWER', self.loan)
        self.client.post(f'/users/{pending.id}/status/', {'action': 'approve'})
        pending.refresh_from_db()
        self.assertTrue(pending.is_active)
        self.assertEqual(self.client.post(f'/users/{active.id}/status/', {'action': 'deactivate'}).status_code, 403)
        self.assertEqual(self.client.post(f'/users/{active.id}/reset-password/').status_code, 403)

    def test_matrix_read_only_without_edit(self):
        self.make_role('RO', ['role.view'])
        self.login(self.make_user('ro', 'RO'))
        page = self.client.get('/access/matrix/')
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'id="saveBtn"')
        self.assertEqual(self.client.post('/access/matrix/', {}).status_code, 403)

    def test_pages_render(self):
        root = User.objects.create_superuser('root', 'root@example.com', PASSWORD)
        viewer = self.make_user('viewer', 'VIEWER', self.loan)
        self.login(root)
        for url in ('/roles/', f'/users/{viewer.id}/permissions/', f'/users/{viewer.id}/', '/access/matrix/',
                    '/settings/', '/parameter/'):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.login(viewer)
        self.assertEqual(self.client.get('/settings/').status_code, 200)
        self.assertEqual(self.client.get(f'/users/{viewer.id}/permissions/').status_code, 403)
