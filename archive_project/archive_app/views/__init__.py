from .account import (change_password, mark_all_notifications_read, mark_notification_read, notifications_view,
                      remove_profile_picture, settings_view, update_profile, upload_profile_picture)
from .administration import (role_delete, role_list, role_save, user_create, user_detail, user_list,
                             user_permissions, user_reset_password, user_set_status)
from .auth import login_view, logout_view, register_view
from .dashboard import dashboard
from .documents import (current_documents, document_delete, document_detail, document_edit, download_document,
                        folder_detail, folder_list, get_document_content, get_document_detail, get_documents_api,
                        search_documents_api, upload_complete, upload_document)
from .logs import activity_log, login_log
from .parameters import (add_category, add_department, add_file_type, add_folder, delete_category, delete_department,
                         delete_file_type, delete_folder, edit_category, edit_department, edit_file_type, edit_folder,
                         parameter_view)
from .access_control import (access_overview, access_review, grant_create, grant_list, grant_revoke,
                             permission_matrix, role_clone, role_toggle)
