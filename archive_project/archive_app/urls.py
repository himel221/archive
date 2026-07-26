from django.urls import path
from . import views

urlpatterns = [
    path('', views.login_view),
    path('login/', views.login_view),
    path('logout/', views.logout_view),
    path('dashboard/', views.dashboard),
    path('documents/', views.current_documents),
    path('upload/', views.upload_document),
    path('settings/', views.settings_view),
    
    # Parameter submenu URLs
    path('parameter/', views.parameter_view),
    path('parameter/add-file-type/', views.add_file_type),
    path('parameter/delete-file-type/<int:file_type_id>/', views.delete_file_type),
    path('parameter/add-department/', views.add_department),
    path('parameter/delete-department/<int:department_id>/', views.delete_department),
    path('parameter/add-category/', views.add_category),
    path('parameter/delete-category/<int:category_id>/', views.delete_category),
    path('parameter/delete-file-type/<int:file_type_id>/', views.delete_file_type),
   
   
    

    
    # API endpoints
    path('api/documents/', views.get_documents_api),
    path('api/search-documents/', views.search_documents_api, name='search_documents_api'),
    path('api/document/<int:document_id>/', views.get_document_detail),
    path('api/notification/<int:notification_id>/read/', views.mark_notification_read),
    path('api/download/<int:document_id>/', views.download_document, name='download_document'),
    path('api/document-content/<int:document_id>/', views.get_document_content, name='document_content'),

]