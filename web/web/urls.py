"""
URL configuration for web project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
import os

from django.contrib import admin
from django.urls import path, include

from portal.admin_views import generate_blob_sas

urlpatterns = [
    path(
        "admin/azure/uploads/sign/",
        admin.site.admin_view(generate_blob_sas),
        name="portal_generate_blob_sas",
    ),
    path('admin/', admin.site.urls),
    path("api/", include("portal.urls")),
]

admin.site.index_title = os.getenv("UNFOLD_SITE_TITLE", "littpad") 
