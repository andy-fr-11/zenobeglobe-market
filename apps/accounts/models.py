from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    email = models.EmailField("email address", unique=True)

    class Role(models.TextChoices):
        LEARNER = "learner", "Acheteur"
        INSTRUCTOR = "instructor", "Vendeur"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.LEARNER)
    email_verified = models.BooleanField(default=True)

    def __str__(self):
        return self.get_full_name() or self.username
