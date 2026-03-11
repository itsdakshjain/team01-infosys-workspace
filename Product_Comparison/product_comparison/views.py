from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, generics
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework_simplejwt.tokens import RefreshToken
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.contrib import messages
from django.conf import settings

import logging

from .serializers import RegisterSerializer, ProductSerializer
from .models import Product, SearchHistory, PriceAlert
from .agent import run_search

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# TEMPLATE VIEWS  (session-based auth)
# ─────────────────────────────────────────────────────────────

def login_page(request):
    if request.user.is_authenticated:
        return redirect("dashboard_page")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            return redirect("dashboard_page")
        else:
            messages.error(request, "Invalid username or password.")

    return render(request, "product_comparison/login.html")


def signup_page(request):
    if request.user.is_authenticated:
        return redirect("dashboard_page")

    if request.method == "POST":
        username  = request.POST.get("username", "").strip()
        email     = request.POST.get("email", "").strip()
        password  = request.POST.get("password", "")
        password2 = request.POST.get("password2", "")

        if not username or not password:
            messages.error(request, "Username and password are required.")
        elif password != password2:
            messages.error(request, "Passwords do not match.")
        elif User.objects.filter(username=username).exists():
            messages.error(request, "Username already taken.")
        else:
            user = User.objects.create_user(username=username, email=email, password=password)
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            return redirect("dashboard_page")

    return render(request, "product_comparison/signup.html")


@login_required(login_url="login_page")
def dashboard_page(request):
    return render(request, "product_comparison/dashboard.html")


def comparator_page(request):
    """Renders the product comparison UI."""
    return render(request, "product_comparison/dashboard.html")


def logout_view(request):
    logout(request)
    return redirect("login_page")


@login_required(login_url="login_page")
def profile_page(request):
    """User profile page (PRD §10 - Profile)."""
    user = request.user
    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        user.email = email
        user.first_name = first_name
        user.last_name = last_name
        user.save()
        messages.success(request, "Profile updated successfully!")
        return redirect("profile_page")
    return render(request, "product_comparison/profile.html", {"user": user})


@login_required(login_url="login_page")
def history_page(request):
    """Search history page (PRD §10 - History)."""
    searches = SearchHistory.objects.filter(user=request.user).order_by("-searched_at")[:50]
    return render(request, "product_comparison/history.html", {"searches": searches})


def about_page(request):
    """About DealHunt (PRD §10 - About Us)."""
    return render(request, "product_comparison/about.html")


# ─────────────────────────────────────────────────────────────
# AUTH VIEWS  (JWT / DRF — used by API clients)
# ─────────────────────────────────────────────────────────────

class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = RegisterSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            return Response(
                {"id": user.id, "username": user.username, "email": user.email},
                status=status.HTTP_201_CREATED
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        username = request.data.get("username")
        password = request.data.get("password")

        user = authenticate(username=username, password=password)

        if user is not None:
            refresh = RefreshToken.for_user(user)
            return Response({
                "refresh": str(refresh),
                "access":  str(refresh.access_token),
                "user": {
                    "id":       user.id,
                    "username": user.username,
                    "email":    user.email,
                }
            })
        return Response(
            {"message": "Invalid credentials"},
            status=status.HTTP_400_BAD_REQUEST
        )


# ─────────────────────────────────────────────────────────────
# DASHBOARD
# ─────────────────────────────────────────────────────────────

class DashboardDataView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            "product_count": request.user.products.count() if hasattr(request.user, "products") else 0,
            "alert_count":   PriceAlert.objects.filter(user=request.user).count(),
            "message":       "Connected to Backend API Successfully!",
            "user": {
                "id":       request.user.id,
                "username": request.user.username,
                "email":    request.user.email,
            }
        })


# ─────────────────────────────────────────────────────────────
# PRODUCT CRUD
# ─────────────────────────────────────────────────────────────

class ProductListCreateView(generics.ListCreateAPIView):
    serializer_class   = ProductSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Product.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


# ─────────────────────────────────────────────────────────────
# PRICE ALERT API
# ─────────────────────────────────────────────────────────────

@method_decorator(csrf_exempt, name='dispatch')
class SetPriceAlertView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes     = [JSONParser]

    def post(self, request):
        product_name = (request.data.get("product_name") or "").strip()
        product_url  = (request.data.get("product_url") or "").strip()
        platform     = (request.data.get("platform") or "").strip()
        target_price = request.data.get("target_price")
        current_price= request.data.get("current_price")

        if not product_name or not target_price:
            return Response(
                {"error": "product_name and target_price are required."},
                status=status.HTTP_400_BAD_REQUEST
            )
        try:
            target_price = float(target_price)
            current_price = float(current_price) if current_price else None
        except (ValueError, TypeError):
            return Response({"error": "Invalid price value."}, status=status.HTTP_400_BAD_REQUEST)

        alert = PriceAlert.objects.create(
            user=request.user,
            product_name=product_name,
            product_url=product_url,
            platform=platform,
            target_price=target_price,
            current_price=current_price,
        )
        return Response({
            "id": alert.id,
            "product_name": alert.product_name,
            "target_price": str(alert.target_price),
            "message": f"Price alert set! We'll notify you when {product_name} drops to ₹{int(target_price):,}."
        }, status=status.HTTP_201_CREATED)


# ─────────────────────────────────────────────────────────────
# PRODUCT COMPARISON AGENT — TEXT / URL INPUT
# ─────────────────────────────────────────────────────────────

@method_decorator(csrf_exempt, name='dispatch')
class CompareAPIView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes     = [JSONParser]

    def get(self, request):
        return Response({
            "message": 'Send a POST request with JSON body: {"query": "<product URL or name>"}'
        })

    def post(self, request):
        query = (request.data.get("query") or "").strip()

        if not query:
            return Response(
                {"error": "Field 'query' is required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        is_url = query.startswith("http://") or query.startswith("https://")
        input_type = "url" if is_url else "text"

        try:
            output = run_search(user_input=query)
            SearchHistory.objects.create(
                user=request.user,
                query=output.get("query", query),
                input_type=input_type,
                total_results=output.get("total_results", 0),
            )
            return Response(output, status=status.HTTP_200_OK)
        except Exception as exc:
            logger.exception("CompareAPIView pipeline error")
            return Response(
                {"error": str(exc), "results": {}, "total_results": 0},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


# ─────────────────────────────────────────────────────────────
# PRODUCT COMPARISON AGENT — IMAGE INPUT
# ─────────────────────────────────────────────────────────────

@method_decorator(csrf_exempt, name='dispatch')
class CompareImageAPIView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes     = [MultiPartParser, FormParser]

    def post(self, request):
        image_file = request.FILES.get("image")
        hint       = (request.data.get("hint") or "").strip()

        if not image_file and not hint:
            return Response(
                {"error": "Provide either an image file or a hint text field."},
                status=status.HTTP_400_BAD_REQUEST
            )

        has_image = image_file is not None
        if has_image:
            allowed_types = ("image/jpeg", "image/png", "image/webp")
            if image_file.content_type not in allowed_types:
                return Response(
                    {"error": f"Unsupported image type '{image_file.content_type}'. Use JPEG, PNG, or WEBP."},
                    status=status.HTTP_400_BAD_REQUEST
                )

        image_filename = image_file.name if image_file else ""

        # If user provided a hint, skip vision entirely and search directly
        if hint:
            user_input = hint
            use_vision = False
        elif has_image:
            user_input = image_file.read()
            use_vision = True
        else:
            user_input = ""
            use_vision = False

        try:
            output = run_search(
                user_input=user_input,
                has_image=use_vision,
                image_filename=image_filename,
            )

            # Vision could not identify — return error message to frontend
            if output.get("error") and output.get("total_results", 0) == 0:
                return Response(output, status=status.HTTP_200_OK)

            SearchHistory.objects.create(
                user=request.user,
                query=output.get("query", hint or "image search"),
                input_type="image",
                total_results=output.get("total_results", 0),
            )
            return Response(output, status=status.HTTP_200_OK)
        except Exception as exc:
            logger.exception("CompareImageAPIView pipeline error")
            return Response(
                {"error": str(exc), "results": {}, "total_results": 0},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )