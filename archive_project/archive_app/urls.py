from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    # Authentication
    path('', RedirectView.as_view(url='/dashboard/', permanent=False)),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('register/', views.register_view, name='register'),

    # Workspace
    path('dashboard/', views.dashboard, name='dashboard'),
    path('documents/', views.current_documents, name='current_documents'),
    path('documents/<int:doc_id>/', views.document_detail, name='document_detail'),
    path('documents/<int:doc_id>/edit/', views.document_edit, name='document_edit'),
    path('documents/<int:doc_id>/delete/', views.document_delete, name='document_delete'),
    path('upload/', views.upload_document, name='upload_document'),
    path('upload/complete/', views.upload_complete, name='upload_complete'),
    path('folders/', views.folder_list, name='folder_list'),
    path('folders/<int:folder_id>/', views.folder_detail, name='folder_detail'),

    # Master data (parameters)
    path('parameter/', views.parameter_view, name='parameter'),
    path('parameter/add-file-type/', views.add_file_type, name='add_file_type'),
    path('parameter/edit-file-type/<int:file_type_id>/', views.edit_file_type, name='edit_file_type'),
    path('parameter/delete-file-type/<int:file_type_id>/', views.delete_file_type, name='delete_file_type'),
    path('parameter/add-department/', views.add_department, name='add_department'),
    path('parameter/edit-department/<int:department_id>/', views.edit_department, name='edit_department'),
    path('parameter/delete-department/<int:department_id>/', views.delete_department, name='delete_department'),
    path('parameter/add-category/', views.add_category, name='add_category'),
    path('parameter/edit-category/<int:category_id>/', views.edit_category, name='edit_category'),
    path('parameter/delete-category/<int:category_id>/', views.delete_category, name='delete_category'),
    path('parameter/add-folder/', views.add_folder, name='add_folder'),
    path('parameter/edit-folder/<int:folder_id>/', views.edit_folder, name='edit_folder'),
    path('parameter/delete-folder/<int:folder_id>/', views.delete_folder, name='delete_folder'),

    # My account
    path('settings/', views.settings_view, name='settings'),
    path('settings/update/', views.update_profile, name='update_profile'),
    path('settings/password/', views.change_password, name='change_password'),
    path('settings/upload-picture/', views.upload_profile_picture, name='upload_profile_picture'),
    path('settings/remove-picture/', views.remove_profile_picture, name='remove_profile_picture'),
    path('notifications/', views.notifications_view, name='notifications'),
    path('notifications/read-all/', views.mark_all_notifications_read, name='notifications_read_all'),

    # Administration
    path('users/', views.user_list, name='user_list'),
    path('users/new/', views.user_create, name='user_create'),
    path('users/<int:user_id>/', views.user_detail, name='user_detail'),
    path('users/<int:user_id>/status/', views.user_set_status, name='user_set_status'),
    path('users/<int:user_id>/reset-password/', views.user_reset_password, name='user_reset_password'),
    path('users/<int:user_id>/permissions/', views.user_permissions, name='user_permissions'),
    path('roles/', views.role_list, name='role_list'),
    path('roles/new/', views.role_save, name='role_create'),
    path('roles/<int:role_id>/', views.role_save, name='role_save'),
    path('roles/<int:role_id>/delete/', views.role_delete, name='role_delete'),
    path('roles/<int:role_id>/clone/', views.role_clone, name='role_clone'),
    path('roles/<int:role_id>/toggle/', views.role_toggle, name='role_toggle'),

    # Access Control module
    path('access/', views.access_overview, name='access_overview'),
    path('access/matrix/', views.permission_matrix, name='permission_matrix'),
    path('access/grants/', views.grant_list, name='grant_list'),
    path('access/grants/new/', views.grant_create, name='grant_create'),
    path('access/grants/<int:grant_id>/revoke/', views.grant_revoke, name='grant_revoke'),
    path('access/review/', views.access_review, name='access_review'),

    # Audit & compliance
    path('logs/activity/', views.activity_log, name='activity_log'),
    path('logs/login/', views.login_log, name='login_log'),

    # JSON API
    path('api/documents/', views.get_documents_api, name='api_documents'),
    path('api/search-documents/', views.search_documents_api, name='search_documents_api'),
    path('api/document/<int:document_id>/', views.get_document_detail, name='api_document_detail'),
    path('api/document-content/<int:document_id>/', views.get_document_content, name='document_content'),
    path('api/download/<int:document_id>/', views.download_document, name='download_document'),
    path('api/notification/<int:notification_id>/read/', views.mark_notification_read, name='notification_read'),
]
