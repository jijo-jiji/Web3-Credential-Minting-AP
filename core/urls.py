"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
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
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health(request):
    # Public liveness probe for the landing page. Deliberately touches no DB,
    # RPC, or wallet so spamming it costs nothing beyond a trivial response.
    response = JsonResponse({"status": "ok"})
    response["Access-Control-Allow-Origin"] = "*"
    response["Cache-Control"] = "no-store"
    return response


urlpatterns = [
    path('api/health/', health, name='health'),
    path('admin/', admin.site.urls),
    path('api/v1/', include('credential_api.urls')), # This routes to your new file
    # Immutal's FYP endpoints: dashboard/summary/, products/, me/ and records/imports/
    path('api/v1/', include('coldchain.urls')),
    # Django's session login and log out, used by the web app's login screen (UC002) and Log out
    path('api-auth/', include('rest_framework.urls')),
    
]
