
from django.urls import path
from rest_framework.authtoken.views import obtain_auth_token

from main import api_views

app_name = "api"

urlpatterns = [
    path("auth/token/", obtain_auth_token, name="api_token_auth"),
    path("auth/logout/", api_views.api_logout, name="api_logout"),

    # API Project — Tutorial 7
    path(
        "projects/",
        api_views.project_list,
        name="project-list",
    ),
    path(
        "projects/<int:project_id>/",
        api_views.project_detail,
        name="project-detail",
    ),
    path(
        "projects/<int:project_id>/star/",
        api_views.project_star,
        name="project-star",
    ),

    # API Experience — Tugas 6
    path(
        "experiences/",
        api_views.experience_list,
        name="experience-list",
    ),
    path(
        "experiences/<uuid:experience_id>/",
        api_views.experience_detail,
        name="experience-detail",
    ),
    path(
        "experiences/<uuid:experience_id>/star/",
        api_views.experience_star,
        name="experience-star",
    ),
]
