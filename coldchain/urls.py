from django.urls import path

from . import views

# Included under /api/v1/ in core/urls.py, next to the prototype's issue/ and verify/<hash>/.
urlpatterns = [
    path("me/", views.MeView.as_view(), name="me"),
    path("products/", views.ProductListView.as_view(), name="product-list"),
    path("dashboard/summary/", views.DashboardSummaryView.as_view(), name="dashboard-summary"),
    # Record import (UC004)
    path("records/imports/", views.RecordImportCreateView.as_view(), name="record-import-create"),
    path("records/imports/<int:pk>/", views.RecordImportDetailView.as_view(), name="record-import-detail"),
    path("records/imports/<int:pk>/start/", views.RecordImportStartView.as_view(), name="record-import-start"),
    path(
        "records/imports/<int:pk>/rejected-rows/",
        views.RejectedRowsView.as_view(),
        name="record-import-rejected-rows",
    ),
    path(
        "records/imports/<int:pk>/rejected-rows.csv",
        views.RejectedRowsCsvView.as_view(),
        name="record-import-rejected-rows-csv",
    ),
]
