"""Immutal's REST endpoints under /api/v1/ (SRS endpoint groups me, products, dashboard and
records)."""

from pathlib import Path

from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils.http import content_disposition_header
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .dashboard import dashboard_summary, parse_date, parse_product
from .models import Product, RecordImport
from .permissions import BelongsToCompany, CanImportRecords, IsOperator, profile_of
from .record_import import (
    cancel_import,
    create_import,
    import_as_json,
    mark_if_stalled,
    rejected_rows_csv,
    rejected_rows_page,
    start_import,
)
from .spreadsheets import FileProblem


class MeView(APIView):
    """GET /api/v1/me/: who is logged in. The web app will use it to replace its mock user (UC002)."""

    permission_classes = [IsAuthenticated, BelongsToCompany]

    def get(self, request):
        profile = profile_of(request.user)
        return Response(
            {
                "name": request.user.get_full_name() or request.user.username,
                "role": profile.role,
                "company": profile.company.name,
            }
        )


class ProductListView(APIView):
    """GET /api/v1/products/: the products of the user's company, for any role there."""

    permission_classes = [IsAuthenticated, BelongsToCompany]

    def get(self, request):
        products = Product.objects.filter(company=profile_of(request.user).company).order_by("code")
        return Response([{"code": product.code, "name": product.name} for product in products])


class DashboardSummaryView(APIView):
    """GET /api/v1/dashboard/summary/?date=YYYY-MM-DD&product=CODE (UC022, REQ_F702).

    Operators only, and only their own company's figures (REQ_NF04).
    """

    permission_classes = [IsAuthenticated, IsOperator]

    def get(self, request):
        company = profile_of(request.user).company
        day = parse_date(request.query_params.get("date"))
        product = parse_product(company, request.query_params.get("product"))
        return Response(dashboard_summary(company, day, product))


# ---------- Record import (UC004) ----------


def _own_import(request, pk: int) -> RecordImport:
    """REQ_NF04: an import of the user's own company only. Any other answers 404, the same as an
    import that doesn't exist, so no other company's imports can be found."""
    return get_object_or_404(
        RecordImport.objects.select_related("company", "uploaded_by"),
        pk=pk,
        company=profile_of(request.user).company,
    )


class RecordImportCreateView(APIView):
    """POST /api/v1/records/imports/ with a .csv or .xlsx file in the form field "file" (UC004).

    REQ_F201: checks the file's type, size and columns, and answers with its first 10 rows.
    Nothing is saved as a record until the import is started.
    """

    permission_classes = [IsAuthenticated, CanImportRecords]
    parser_classes = [MultiPartParser]

    def post(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": ["Choose a .csv or .xlsx file."]})
        try:
            record_import = create_import(upload, profile_of(request.user).company, request.user)
        except FileProblem as problem:
            raise ValidationError({"file": [str(problem)]}) from None
        return Response(import_as_json(record_import), status=status.HTTP_201_CREATED)


class RecordImportDetailView(APIView):
    """GET /api/v1/records/imports/<id>/: an import's status, progress and counts.

    DELETE removes an import that hasn't started, with its file. One that has started can't be
    removed: its readings are saved for good (REQ_F206).
    """

    permission_classes = [IsAuthenticated, CanImportRecords]

    def get(self, request, pk):
        record_import = mark_if_stalled(_own_import(request, pk))
        return Response(import_as_json(record_import))

    def delete(self, request, pk):
        if not cancel_import(_own_import(request, pk)):
            return Response(
                {"detail": "This import has started, so it can't be removed. Its readings are saved for good."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class RecordImportStartView(APIView):
    """POST /api/v1/records/imports/<id>/start/: saves the file's rows as readings, in the
    background (REQ_NF02). Poll the import to follow its progress."""

    permission_classes = [IsAuthenticated, CanImportRecords]

    def post(self, request, pk):
        record_import = _own_import(request, pk)
        if not start_import(record_import):
            return Response(
                {"detail": "This import has already started."}, status=status.HTTP_409_CONFLICT
            )
        record_import.refresh_from_db()
        return Response(import_as_json(record_import), status=status.HTTP_202_ACCEPTED)


class RejectedRowsView(APIView):
    """GET /api/v1/records/imports/<id>/rejected-rows/?page=1: the rows that weren't saved, each
    with its reason, 25 to a page (REQ_F202)."""

    permission_classes = [IsAuthenticated, CanImportRecords]

    def get(self, request, pk):
        record_import = _own_import(request, pk)
        page = request.query_params.get("page", "1")
        if not page.isdigit() or int(page) < 1:
            raise ValidationError({"page": ["Enter a page number: 1, 2, 3 and so on."]})
        return Response(rejected_rows_page(record_import, int(page)))


class RejectedRowsCsvView(APIView):
    """GET /api/v1/records/imports/<id>/rejected-rows.csv: every rejected row with its reason, as
    a CSV file to fix and import again (REQ_F202)."""

    permission_classes = [IsAuthenticated, CanImportRecords]

    def get(self, request, pk):
        record_import = _own_import(request, pk)
        response = StreamingHttpResponse(rejected_rows_csv(record_import), content_type="text/csv; charset=utf-8")
        file_name = f"{Path(record_import.file_name).stem} rejected rows.csv"
        response["Content-Disposition"] = content_disposition_header(True, file_name)
        return response
