from django.urls import path

from . import views

# Included under /api/v1/ in core/urls.py, next to the prototype's issue/ and verify/<hash>/.
urlpatterns = [
    path("me/", views.MeView.as_view(), name="me"),
    path("products/", views.ProductListView.as_view(), name="product-list"),
    path("dashboard/summary/", views.DashboardSummaryView.as_view(), name="dashboard-summary"),
]
