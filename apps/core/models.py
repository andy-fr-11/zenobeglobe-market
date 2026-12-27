import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .storage import PrivateVercelBlobStorage, PublicVercelBlobStorage


class Course(models.Model):
    class Category(models.TextChoices):
        DEVELOPMENT = "development", "Informatique et d\u00e9veloppement"
        AI = "ai", "Intelligence artificielle"
        CYBERSECURITY = "cybersecurity", "R\u00e9seaux et cybers\u00e9curit\u00e9"
        DATA = "data", "Data et analyse"
        DESIGN = "design", "Design et cr\u00e9ation num\u00e9rique"
        MARKETING = "marketing", "Marketing et communication"
        OFFICE = "office", "Bureautique et productivit\u00e9"
        BUSINESS = "business", "Business et entrepreneuriat"
        PROJECT_MANAGEMENT = "project_management", "Gestion de projets"
        PROFESSIONAL = "professional", "D\u00e9veloppement professionnel"

    class Level(models.TextChoices):
        BEGINNER = "beginner", "D\u00e9butant"
        INTERMEDIATE = "intermediate", "Interm\u00e9diaire"
        ADVANCED = "advanced", "Avanc\u00e9"

    class Format(models.TextChoices):
        ONLINE = "online", "En ligne"
        IN_PERSON = "in_person", "En pr\u00e9sentiel"
        HYBRID = "hybrid", "Hybride"

    class LearningMode(models.TextChoices):
        SELF_PACED = "self_paced", "En autonomie"
        INSTRUCTOR_LED = "instructor_led", "Avec un formateur"

    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    category = models.CharField(max_length=24, choices=Category.choices)
    short_description = models.CharField(max_length=280)
    description = models.TextField()
    level = models.CharField(max_length=16, choices=Level.choices, default=Level.BEGINNER)
    duration_weeks = models.PositiveSmallIntegerField(default=1)
    delivery_format = models.CharField(max_length=16, choices=Format.choices, default=Format.ONLINE)
    learning_mode = models.CharField(max_length=20, choices=LearningMode.choices, default=LearningMode.SELF_PACED)
    prerequisites = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="required_for_courses")
    price_fcfa = models.PositiveIntegerField(default=0, help_text="Laisser 0 pour une formation gratuite.")
    instructor_name = models.CharField(max_length=150, blank=True)
    instructor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="teaching_courses")
    project_description = models.TextField(blank=True)
    image_url = models.URLField(blank=True)
    is_new = models.BooleanField(default=False, help_text="Afficher dans les nouveautés de l’accueil.")
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "title")

    def __str__(self):
        return self.title

class DigitalProduct(models.Model):
    class ReviewStatus(models.TextChoices):
        DRAFT = "draft", "Brouillon"
        SUBMITTED = "submitted", "Soumis"
        UNDER_REVIEW = "under_review", "En vérification"
        APPROVED = "approved", "Approuvé"
        PUBLISHED = "published", "Publié"
        REJECTED = "rejected", "Rejeté"
        SUSPENDED = "suspended", "Suspendu"
        ARCHIVED = "archived", "Archivé"

    class ProductType(models.TextChoices):
        EBOOK = "ebook", "E-book / guide"
        BOOK = "book", "Livre recommandé"
        TEMPLATE = "template", "Modèle / template"
        TOOL = "tool", "Outil numérique"
        RESOURCE = "resource", "Ressource / document"
        PACK = "pack", "Pack de ressources"
        SERVICE = "service", "Service / accompagnement"
        OTHER = "other", "Autre produit numérique"

    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    product_type = models.CharField(max_length=16, choices=ProductType.choices)
    category = models.CharField(max_length=24, choices=Course.Category.choices)
    short_description = models.CharField(max_length=280)
    description = models.TextField()
    price_fcfa = models.PositiveIntegerField(default=0)
    image_url = models.URLField(blank=True)
    cover_image = models.FileField(upload_to="marketplace_covers/%Y/%m/", storage=PublicVercelBlobStorage(), blank=True)
    file = models.FileField(upload_to="marketplace_products/%Y/%m/", storage=PrivateVercelBlobStorage(), blank=True)
    access_conditions = models.TextField(blank=True, help_text="Précisez comment l'acheteur ou le lecteur accède au contenu.")
    external_url = models.URLField(blank=True, help_text="Lien vers l’aperçu ou la page du partenaire, pour les livres externes.")
    is_external = models.BooleanField(default=False)
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="marketplace_products")
    is_featured = models.BooleanField(default=False)
    is_new = models.BooleanField(default=False, help_text="Afficher dans les nouveautés de l’accueil.")
    views_count = models.PositiveIntegerField(default=0, editable=False)
    is_published = models.BooleanField(default=False)
    review_status = models.CharField(max_length=16, choices=ReviewStatus.choices, default=ReviewStatus.DRAFT)
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-is_featured", "-created_at", "title")

    def __str__(self):
        return self.title

    @property
    def is_pdf(self):
        return bool(self.file and self.file.name.lower().endswith(".pdf"))


class DigitalProductStatusHistory(models.Model):
    product = models.ForeignKey(DigitalProduct, on_delete=models.CASCADE, related_name="status_history")
    status = models.CharField(max_length=16, choices=DigitalProduct.ReviewStatus.choices)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="product_status_changes")
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")

    def __str__(self):
        return f"{self.product.title} — {self.get_status_display()}"


class PromoCode(models.Model):
    code = models.CharField(max_length=40, unique=True)
    discount_percent = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Pourcentage de remise, de 1 \u00e0 100.")
    discount_fcfa = models.PositiveIntegerField(null=True, blank=True, help_text="Ou montant fixe de r\u00e9duction en FCFA.")
    minimum_subtotal_fcfa = models.PositiveIntegerField(default=0)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    max_uses = models.PositiveIntegerField(null=True, blank=True)
    use_count = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("code",)

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if bool(self.discount_percent) == bool(self.discount_fcfa):
            raise ValidationError("Renseignez soit un pourcentage, soit un montant de remise.")
        if self.discount_percent and self.discount_percent > 100:
            raise ValidationError({"discount_percent": "Le pourcentage ne peut pas d\u00e9passer 100 %."})
        if self.ends_at and self.starts_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "La date de fin doit \u00eatre apr\u00e8s la date de d\u00e9but."})

    def is_valid_for(self, subtotal, at=None):
        at = at or timezone.now()
        return bool(
            self.is_active
            and subtotal >= self.minimum_subtotal_fcfa
            and (self.starts_at is None or self.starts_at <= at)
            and (self.ends_at is None or self.ends_at >= at)
            and (self.max_uses is None or self.use_count < self.max_uses)
        )

    def discount_for(self, subtotal):
        if self.discount_percent:
            return subtotal * self.discount_percent // 100
        return min(self.discount_fcfa or 0, subtotal)

    def __str__(self):
        return self.code


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "pending_payment", "Paiement en attente"
        CONFIRMED = "confirmed", "Confirm\u00e9e"
        CANCELLED = "cancelled", "Annul\u00e9e"

    class PaymentStatus(models.TextChoices):
        NOT_REQUIRED = "not_required", "Aucun paiement requis"
        PENDING = "pending", "En attente"
        PAID = "paid", "Pay\u00e9"
        FAILED = "failed", "\u00c9chou\u00e9"
        REFUNDED = "refunded", "Rembours\u00e9"

    number = models.CharField(max_length=20, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="marketplace_orders")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_PAYMENT)
    payment_status = models.CharField(max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.PENDING)
    subtotal_fcfa = models.PositiveIntegerField(default=0)
    discount_fcfa = models.PositiveIntegerField(default=0)
    total_fcfa = models.PositiveIntegerField(default=0)
    promo_code = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.number} \u2014 {self.user}"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(DigitalProduct, on_delete=models.PROTECT, null=True, blank=True, related_name="order_items")
    course = models.ForeignKey(Course, on_delete=models.PROTECT, null=True, blank=True, related_name="order_items")
    product_title = models.CharField(max_length=180)
    unit_price_fcfa = models.PositiveIntegerField(default=0)
    quantity = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ("id",)
        constraints = [models.CheckConstraint(condition=(Q(product__isnull=False, course__isnull=True) | Q(product__isnull=True, course__isnull=False)), name="order_item_exactly_one_offer_type")]

    @property
    def line_total_fcfa(self):
        return self.unit_price_fcfa * self.quantity

    def __str__(self):
        return self.product_title


class PaymentTransaction(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        PROCESSING = "processing", "En cours"
        SUCCEEDED = "succeeded", "R\u00e9ussi"
        FAILED = "failed", "\u00c9chou\u00e9"
        CANCELLED = "cancelled", "Annul\u00e9"
        REFUNDED = "refunded", "Rembours\u00e9"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, null=True, blank=True, related_name="payment_transactions")
    event_reservation = models.ForeignKey("EventReservation", on_delete=models.PROTECT, null=True, blank=True, related_name="payment_transactions")
    provider = models.CharField(max_length=40)
    reference = models.CharField(max_length=80, unique=True)
    provider_transaction_id = models.CharField(max_length=100, blank=True, db_index=True)
    amount_fcfa = models.PositiveIntegerField()
    currency = models.CharField(max_length=3, default="XAF")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    checkout_url = models.URLField(blank=True)
    failure_reason = models.CharField(max_length=240, blank=True)
    request_data = models.JSONField(default=dict, blank=True)
    response_data = models.JSONField(default=dict, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [models.CheckConstraint(
            condition=(Q(order__isnull=False, event_reservation__isnull=True) | Q(order__isnull=True, event_reservation__isnull=False)),
            name="payment_transaction_one_parent",
        )]

    def __str__(self):
        return f"{self.reference} - {self.get_status_display()}"


class PaymentWebhookEvent(models.Model):
    class ProcessingStatus(models.TextChoices):
        RECEIVED = "received", "Re\u00e7u"
        PROCESSED = "processed", "Trait\u00e9"
        IGNORED = "ignored", "Ignor\u00e9"
        FAILED = "failed", "Erreur de traitement"

    provider = models.CharField(max_length=40)
    idempotency_key = models.CharField(max_length=160)
    transaction = models.ForeignKey(PaymentTransaction, on_delete=models.SET_NULL, null=True, blank=True, related_name="webhook_events")
    processing_status = models.CharField(max_length=16, choices=ProcessingStatus.choices, default=ProcessingStatus.RECEIVED)
    payload = models.JSONField(default=dict, blank=True)
    error = models.CharField(max_length=240, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-received_at",)
        constraints = [models.UniqueConstraint(fields=("provider", "idempotency_key"), name="unique_payment_webhook_event")]


class Event(models.Model):
    class EventType(models.TextChoices):
        CONCERT = "concert", "Concert"
        WORKSHOP = "workshop", "Atelier"
        WEBINAR = "webinar", "Webinaire"
        CONFERENCE = "conference", "Conférence"
        OTHER = "other", "Autre"

    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    event_type = models.CharField(max_length=16, choices=EventType.choices, default=EventType.OTHER)
    summary = models.CharField(max_length=280)
    description = models.TextField(blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    capacity = models.PositiveIntegerField(null=True, blank=True, help_text="Laisser vide pour une capacité illimitée.")
    ticket_price = models.PositiveIntegerField(default=0, help_text="Prix du billet en FCFA (0 pour gratuit).")
    payment_url = models.URLField(blank=True, help_text="Lien vers le prestataire externe de billetterie/paiement, si disponible.")
    venue = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=100, blank=True)
    image_url = models.URLField(blank=True)
    external_url = models.URLField(blank=True, help_text="Billetterie ou page officielle de l’événement.")
    is_published = models.BooleanField(default=False)
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="hosting_events")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("starts_at", "title")

    def __str__(self):
        return self.title

    @property
    def remaining_places(self):
        if self.capacity is None:
            return None
        occupied = self.reservations.filter(status__in=(EventReservation.Status.PENDING_PAYMENT, EventReservation.Status.CONFIRMED)).count()
        return max(self.capacity - occupied, 0)


class EventReservation(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "pending_payment", "Paiement en attente"
        CONFIRMED = "confirmed", "Confirmée"
        CANCELLED = "cancelled", "Annulée"

    class PaymentStatus(models.TextChoices):
        NOT_REQUIRED = "not_required", "Gratuit"
        PENDING = "pending", "En attente"
        PAID = "paid", "Payé"
        FAILED = "failed", "Échoué"
        REFUNDED = "refunded", "Remboursé"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="reservations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="event_reservations")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.CONFIRMED)
    payment_status = models.CharField(max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.NOT_REQUIRED)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [models.UniqueConstraint(fields=("event", "user"), name="unique_event_reservation_per_user")]

    def __str__(self):
        return f"{self.user} — {self.event.title}"


class SellerApplication(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "Nouvelle"
        REVIEWING = "reviewing", "En étude"
        ACCEPTED = "accepted", "Acceptée"
        DECLINED = "declined", "Refusée"

    full_name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=40, blank=True)
    expertise = models.CharField(max_length=180)
    portfolio_url = models.URLField(blank=True)
    message = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.NEW)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-submitted_at",)

    def __str__(self):
        return f"{self.full_name} — {self.expertise}"


class CommissionRule(models.Model):
    class OfferType(models.TextChoices):
        ALL = "all", "Toutes les offres"
        PRODUCT = "product", "Produits numériques"
        COURSE = "course", "Formations"
        EVENT = "event", "Événements"

    name = models.CharField(max_length=120)
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="commission_rules")
    offer_type = models.CharField(max_length=12, choices=OfferType.choices, default=OfferType.ALL)
    commission_bps = models.PositiveSmallIntegerField(help_text="Taux en points de base : 1500 = 15 %.")
    settlement_days = models.PositiveSmallIntegerField(default=0, help_text="Délai de disponibilité des revenus, en jours.")
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-starts_at", "name")
        constraints = [
            models.CheckConstraint(condition=Q(commission_bps__lte=10000), name="commission_rate_at_most_100_percent"),
            models.CheckConstraint(condition=Q(ends_at__isnull=True) | Q(ends_at__gt=models.F("starts_at")), name="commission_rule_valid_period"),
        ]

    def __str__(self):
        scope = self.creator.get_full_name() or self.creator.username if self.creator_id else "Générale"
        return f"{self.name} · {self.commission_bps / 100:g}% · {scope}"


class SellerPayoutRequest(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Demandée"
        REVIEWING = "reviewing", "En vérification"
        APPROVED = "approved", "Approuvée"
        PROCESSING = "processing", "Reversement en cours"
        PAID = "paid", "Payée"
        REJECTED = "rejected", "Refusée"
        FAILED = "failed", "Échec du reversement"

    class Channel(models.TextChoices):
        MTN = "cm.mtn", "MTN Mobile Money"
        ORANGE = "cm.orange", "Orange Money"

    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payout_requests")
    amount_xaf = models.PositiveIntegerField()
    recipient_name = models.CharField(max_length=150)
    phone_number = models.CharField(max_length=24)
    channel = models.CharField(max_length=16, choices=Channel.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.REQUESTED)
    transfer_reference = models.CharField(max_length=80, unique=True, null=True, blank=True)
    provider_transfer_id = models.CharField(max_length=100, blank=True, db_index=True)
    provider_response = models.JSONField(default=dict, blank=True)
    failure_reason = models.CharField(max_length=240, blank=True)
    admin_note = models.CharField(max_length=500, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_payout_requests")
    requested_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-requested_at",)

    def __str__(self):
        return f"{self.creator} · {self.amount_xaf} XAF · {self.get_status_display()}"


class CreatorEarning(models.Model):
    class Status(models.TextChoices):
        POLICY_PENDING = "policy_pending", "Taux de commission à définir"
        SELLER_REVIEW = "seller_review", "Vendeur à vérifier"
        CLEARING = "clearing", "En délai de règlement"
        AVAILABLE = "available", "Disponible"
        PAYOUT_PENDING = "payout_pending", "Retrait en vérification"
        PAID = "paid", "Reversée"
        HELD = "held", "Bloquée pour vérification"

    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="creator_earnings")
    payment_transaction = models.ForeignKey(PaymentTransaction, on_delete=models.PROTECT, related_name="creator_earnings")
    order_item = models.ForeignKey(OrderItem, on_delete=models.PROTECT, null=True, blank=True, related_name="creator_earnings")
    event_reservation = models.ForeignKey(EventReservation, on_delete=models.PROTECT, null=True, blank=True, related_name="creator_earnings")
    payout_request = models.ForeignKey(SellerPayoutRequest, on_delete=models.PROTECT, null=True, blank=True, related_name="earnings")
    commission_rule = models.ForeignKey(CommissionRule, on_delete=models.SET_NULL, null=True, blank=True, related_name="earnings")
    offer_type = models.CharField(max_length=12, choices=CommissionRule.OfferType.choices)
    offer_title = models.CharField(max_length=180)
    gross_amount_xaf = models.PositiveIntegerField()
    commission_bps = models.PositiveSmallIntegerField(null=True, blank=True)
    commission_amount_xaf = models.PositiveIntegerField(null=True, blank=True)
    net_amount_xaf = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices)
    hold_reason = models.CharField(max_length=160, blank=True)
    available_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(condition=(Q(order_item__isnull=False, event_reservation__isnull=True) | Q(order_item__isnull=True, event_reservation__isnull=False)), name="creator_earning_one_sale_source"),
            models.UniqueConstraint(fields=("order_item",), condition=Q(order_item__isnull=False), name="unique_creator_earning_order_item"),
            models.UniqueConstraint(fields=("event_reservation",), condition=Q(event_reservation__isnull=False), name="unique_creator_earning_event_reservation"),
        ]

    def __str__(self):
        return f"{self.offer_title} · {self.creator} · {self.get_status_display()}"
class CourseModule(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="modules")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    position = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ("position", "id")
        constraints = [models.UniqueConstraint(fields=("course", "position"), name="unique_course_module_position")]

    def __str__(self):
        return f"{self.course.title} — {self.title}"


class Lesson(models.Model):
    class ContentType(models.TextChoices):
        VIDEO = "video", "Vid\u00e9o"
        TEXT = "text", "Texte / tutoriel"
        EXERCISE = "exercise", "Exercice"
        PROJECT = "project", "Projet"

    module = models.ForeignKey(CourseModule, on_delete=models.CASCADE, related_name="lessons")
    title = models.CharField(max_length=180)
    content_type = models.CharField(max_length=16, choices=ContentType.choices, default=ContentType.TEXT)
    body = models.TextField(blank=True, help_text="Texte de la le\u00e7on, consignes ou instructions.")
    video_url = models.URLField(blank=True, help_text="URL de la vid\u00e9o h\u00e9berg\u00e9e sur un service vid\u00e9o.")
    duration_minutes = models.PositiveSmallIntegerField(default=0)
    position = models.PositiveSmallIntegerField(default=1)
    is_preview = models.BooleanField(default=False, help_text="Le\u00e7on accessible en aper\u00e7u avant inscription.")

    class Meta:
        ordering = ("position", "id")
        constraints = [models.UniqueConstraint(fields=("module", "position"), name="unique_module_lesson_position")]

    def __str__(self):
        return self.title


class LessonResource(models.Model):
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="resources")
    title = models.CharField(max_length=180)
    file = models.FileField(upload_to="course_resources/%Y/%m/", storage=PrivateVercelBlobStorage(), blank=True)
    external_url = models.URLField(blank=True, help_text="Utiliser une URL externe si le fichier n’est pas t\u00e9l\u00e9vers\u00e9.")
    position = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ("position", "id")

    def __str__(self):
        return self.title
class Assessment(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="assessments")
    module = models.ForeignKey(CourseModule, on_delete=models.SET_NULL, null=True, blank=True, related_name="assessments")
    title = models.CharField(max_length=180)
    instructions = models.TextField(blank=True)
    passing_score = models.PositiveSmallIntegerField(default=70, help_text="Pourcentage minimum de réussite.")
    position = models.PositiveSmallIntegerField(default=1)
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("position", "id")

    def __str__(self):
        return f"{self.course.title} — {self.title}"

    def clean(self):
        if self.passing_score > 100:
            raise ValidationError({"passing_score": "Le seuil doit être compris entre 0 et 100 %."})


class AssessmentQuestion(models.Model):
    class Option(models.TextChoices):
        A = "A", "A"
        B = "B", "B"
        C = "C", "C"
        D = "D", "D"

    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="questions")
    prompt = models.TextField()
    choice_a = models.CharField(max_length=500)
    choice_b = models.CharField(max_length=500)
    choice_c = models.CharField(max_length=500, blank=True)
    choice_d = models.CharField(max_length=500, blank=True)
    correct_option = models.CharField(max_length=1, choices=Option.choices)
    points = models.PositiveSmallIntegerField(default=1)
    position = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ("position", "id")

    def __str__(self):
        return self.prompt[:100]

    def clean(self):
        if self.points < 1:
            raise ValidationError({"points": "Une question doit valoir au moins un point."})
        if self.correct_option and not getattr(self, f"choice_{self.correct_option.lower()}", ""):
            raise ValidationError({"correct_option": "La bonne réponse doit correspondre à une option renseignée."})

    @property
    def choices(self):
        return [(value, getattr(self, f"choice_{value.lower()}")) for value in self.Option.values if getattr(self, f"choice_{value.lower()}")]


class AssessmentAttempt(models.Model):
    enrollment = models.ForeignKey("Enrollment", on_delete=models.CASCADE, related_name="assessment_attempts")
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="attempts")
    answers = models.JSONField(default=dict)
    score = models.PositiveSmallIntegerField(default=0)
    passed = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-submitted_at", "-id")

    def __str__(self):
        return f"{self.enrollment.user} — {self.assessment.title} ({self.score}%)"


class Enrollment(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="course_enrollments")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="enrollments")
    enrolled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-enrolled_at",)
        constraints = [models.UniqueConstraint(fields=("user", "course"), name="unique_user_course_enrollment")]

    def __str__(self):
        return f"{self.user} — {self.course}"

    @property
    def progress_percent(self):
        total = Lesson.objects.filter(module__course=self.course).count()
        if not total:
            return 0
        completed = LessonProgress.objects.filter(enrollment=self, is_completed=True).count()
        return round(completed * 100 / total)


class LessonProgress(models.Model):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name="lesson_progress")
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="learner_progress")
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("enrollment", "lesson"), name="unique_enrollment_lesson_progress")]

    def __str__(self):
        return f"{self.enrollment.user} — {self.lesson}"

class ProjectSubmission(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Soumis"
        REVIEWED = "reviewed", "Corrige"

    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name="project_submissions")
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="project_submissions")
    project_url = models.URLField(max_length=500, blank=True)
    notes = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SUBMITTED)
    feedback = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-submitted_at",)
        constraints = [
            models.UniqueConstraint(fields=("enrollment", "lesson"), name="unique_enrollment_project_submission")
        ]

    def __str__(self):
        return f"{self.enrollment.user} - {self.lesson}"


def generate_certificate_number():
    return f"ZGA-{timezone.localdate():%Y}-{secrets.token_hex(4).upper()}"


class Certificate(models.Model):
    enrollment = models.OneToOneField(Enrollment, on_delete=models.CASCADE, related_name="certificate")
    number = models.CharField(max_length=24, unique=True, default=generate_certificate_number, editable=False)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-issued_at",)

    def __str__(self):
        return f"{self.number} - {self.enrollment.course.title}"
