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

from coldchain import demo_control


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
    # The FYP1 demo's buttons, for a superuser and only with DEBUG on (404 on a live server)
    path('demo/', demo_control.page, name='demo-control'),
    path('demo/connection/', demo_control.connection, name='demo-connection'),
    path('demo/seal/', demo_control.seal, name='demo-seal'),
    path('demo/check/', demo_control.check, name='demo-check'),
    path('demo/tamper/<int:pk>/', demo_control.tamper, name='demo-tamper'),
    path('demo/restore/<int:pk>/', demo_control.restore, name='demo-restore'),
]
