from django.urls import path
from . import views

urlpatterns = [
    path('user/projects/', views.projects, name='projects'),
    path('create_project/', views.create_project, name='create_project'),
    path('user/projects/check-subdomain/', views.check_subdomain, name='check_subdomain'),
    path('project/<int:project_id>/file-manager/', views.file_manager, name='file_manager'),
    path('project/<int:project_id>/file-edit/', views.file_edit, name='file_edit'),
    path('project/<int:project_id>/download-files/', views.download_files, name='download_files'),
    path('project/<int:project_id>/compress-files/', views.compress_files, name='compress_files'),
    path('project/<int:project_id>/manage/', views.manage_project, name='manage_project'),
    path('project/<int:project_id>/start/', views.start_project, name='start_project'),
    path('project/<int:project_id>/stop/', views.stop_project, name='stop_project'),
    path('project/<int:project_id>/install-packages/', views.install_requirements, name='install_requirements'),
    path('project/<int:project_id>/add_custom_domain/', views.add_custom_domain, name='add_custom_domain'),
    path('project/<int:project_id>/refresh_custom_domain/<int:domain_id>/', views.refresh_custom_domain, name='refresh_custom_domain'),
    path('project/<int:project_id>/edit_custom_domain/<int:domain_id>/', views.edit_custom_domain, name='edit_custom_domain'),
    path('project/<int:project_id>/connect_info/<int:domain_id>/', views.connect_info, name='connect_info'),
    path('project/<int:project_id>/terminal/', views.project_terminal, name='project_terminal'),
]
