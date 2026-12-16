"""Immutal's REST endpoints under /api/v1/ (SRS endpoint groups me, products and dashboard)."""

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .dashboard import dashboard_summary, parse_date, parse_product
from .models import Product
from .permissions import BelongsToCompany, IsOperator, profile_of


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
