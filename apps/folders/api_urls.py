from django.urls import path

from . import api_views

urlpatterns = [
    path("folders/", api_views.FolderListCreateAPI.as_view(), name="api_folders"),
    path("folders/<int:folder_id>/", api_views.FolderDetailAPI.as_view(), name="api_folder_detail"),
]
