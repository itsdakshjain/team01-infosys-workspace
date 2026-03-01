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
