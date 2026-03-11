from django.db import models
from django.contrib.auth.models import User


class Product(models.Model):
    user        = models.ForeignKey(User, on_delete=models.CASCADE, related_name="products")
    name        = models.CharField(max_length=255)
    url         = models.URLField(blank=True, default="")
    image       = models.ImageField(upload_to="product_images/", blank=True, null=True)
    created_at  = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.user.username})"


class SearchHistory(models.Model):
    """Tracks every product search a user performs (PRD §10 - History)."""
    user         = models.ForeignKey(User, on_delete=models.CASCADE, related_name="search_history")
    query        = models.CharField(max_length=512)          # normalized query string
    input_type   = models.CharField(max_length=16, default="text")  # 'text' | 'url' | 'image'
    total_results= models.IntegerField(default=0)
    searched_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-searched_at"]

    def __str__(self):
        return f"{self.user.username}: {self.query}"


class PriceAlert(models.Model):
    """User-defined price alert for a product (PRD §9 - Price Alert System)."""
    user          = models.ForeignKey(User, on_delete=models.CASCADE, related_name="price_alerts")
    product_name  = models.CharField(max_length=512)
    product_url   = models.URLField(blank=True, default="")
    platform      = models.CharField(max_length=64, blank=True, default="")
    target_price  = models.DecimalField(max_digits=10, decimal_places=2)
    current_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    is_triggered  = models.BooleanField(default=False)
    created_at    = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username}: alert for {self.product_name} @ ₹{self.target_price}"
