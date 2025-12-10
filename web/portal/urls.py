from django.urls import path

from . import views


urlpatterns = [
    path("health/", views.health, name="health"),
    path("token/", views.obtain_tenant_token, name="obtain_tenant_token"),
    path("worker/bootstrap/", views.bootstrap_worker, name="bootstrap_worker"),
    path("tenant-details/", views.get_tenant_details, name="get_tenant_details")
]
