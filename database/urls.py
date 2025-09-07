from django.urls import path
from . import views

urlpatterns = [
    path('project/<int:project_id>/create-db/', views.create_db, name='create_db'),
    path('project/<int:project_id>/migration/', views.project_migration, name='project_migration'),
    path('project/<int:project_id>/download/<str:filename>/', views.download_export, name='download_export'),
    path('project/<int:project_id>/show_tables/', views.show_tables, name='show_tables'),
    path('project/<int:project_id>/delete_db/<int:db_id>/', views.delete_db, name='delete_db'),
]