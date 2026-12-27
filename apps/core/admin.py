from django.contrib import admin
from django import forms
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils.html import format_html

from .models import Assessment, AssessmentAttempt, AssessmentQuestion, Certificate, Course, CourseModule, DigitalProduct, DigitalProductStatusHistory, Enrollment, Event, EventReservation, Lesson, LessonProgress, LessonResource, Order, OrderItem, PaymentTransaction, PaymentWebhookEvent, PromoCode, ProjectSubmission, CommissionRule, CreatorEarning, SellerPayoutRequest, SellerApplication


from apps.accounts.models import User


class InstructorScopedAdmin(admin.ModelAdmin):
    def is_scoped_instructor(self, request):
        return not request.user.is_superuser and getattr(request.user, "role", None) == User.Role.INSTRUCTOR

    def has_module_permission(self, request):
        if self.is_scoped_instructor(request):
            return True
        return super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        if self.is_scoped_instructor(request):
            return obj is None or self.object_is_owned(request, obj)
        return super().has_view_permission(request, obj)

    def has_add_permission(self, request):
        if self.is_scoped_instructor(request):
            return True
        return super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        if self.is_scoped_instructor(request):
            return obj is None or self.object_is_owned(request, obj)
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if self.is_scoped_instructor(request):
            return obj is None or self.object_is_owned(request, obj)
        return super().has_delete_permission(request, obj)

    def object_is_owned(self, request, obj):
        return False


class CourseModuleInline(admin.StackedInline):
    model = CourseModule
    extra = 0
    show_change_link = True

    def _owned(self, request, obj):
        return request.user.is_superuser or (obj is not None and getattr(request.user, "role", None) == User.Role.INSTRUCTOR and obj.instructor_id == request.user.id)

    def has_view_permission(self, request, obj=None):
        return self._owned(request, obj)

    def has_add_permission(self, request, obj=None):
        return self._owned(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._owned(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._owned(request, obj)


class LessonInline(admin.StackedInline):
    model = Lesson
    extra = 0
    show_change_link = True

    def _owned(self, request, obj):
        return request.user.is_superuser or (obj is not None and getattr(request.user, "role", None) == User.Role.INSTRUCTOR and obj.course.instructor_id == request.user.id)

    def has_view_permission(self, request, obj=None):
        return self._owned(request, obj)

    def has_add_permission(self, request, obj=None):
        return self._owned(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._owned(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._owned(request, obj)


class LessonResourceInline(admin.TabularInline):
    model = LessonResource
    extra = 0
    readonly_fields = ("protected_download",)
    fields = ("title", "file", "external_url", "position", "protected_download")

    def _owned(self, request, obj):
        return request.user.is_superuser or (obj is not None and getattr(request.user, "role", None) == User.Role.INSTRUCTOR and obj.module.course.instructor_id == request.user.id)

    def has_view_permission(self, request, obj=None):
        return self._owned(request, obj)

    def has_add_permission(self, request, obj=None):
        return self._owned(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._owned(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._owned(request, obj)

    @admin.display(description="Accès protégé au fichier")
    def protected_download(self, obj):
        if not obj or not obj.pk or not obj.file:
            return "—"
        url = reverse("download_lesson_resource", kwargs={"resource_id": obj.pk})
        return format_html('<a href="{}">Télécharger le document</a>', url)


@admin.register(Course)
class CourseAdmin(InstructorScopedAdmin):
    class CourseAdminForm(forms.ModelForm):
        class Meta:
            model = Course
            fields = "__all__"

        def clean(self):
            cleaned = super().clean()
            if cleaned.get("learning_mode") == Course.LearningMode.INSTRUCTOR_LED and not cleaned.get("instructor"):
                self.add_error("instructor", "Choisissez le formateur qui accompagnera ce parcours.")
            return cleaned

        def clean_prerequisites(self):
            prerequisites = self.cleaned_data["prerequisites"]
            course = self.instance
            if course.pk and prerequisites.filter(pk=course.pk).exists():
                raise forms.ValidationError("Une formation ne peut pas être son propre prérequis.")
            return prerequisites

    form = CourseAdminForm

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.filter(instructor=request.user) if self.is_scoped_instructor(request) else qs

    def object_is_owned(self, request, obj):
        return obj.instructor_id == request.user.id

    def save_model(self, request, obj, form, change):
        if self.is_scoped_instructor(request):
            obj.instructor = request.user
        super().save_model(request, obj, form, change)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "instructor":
            kwargs["queryset"] = User.objects.filter(role=User.Role.INSTRUCTOR)
            if self.is_scoped_instructor(request):
                kwargs["queryset"] = kwargs["queryset"].filter(pk=request.user.pk)
                kwargs["initial"] = request.user.pk
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "prerequisites":
            kwargs["queryset"] = Course.objects.filter(is_published=True)
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    list_display = ("title", "category", "level", "price_fcfa", "is_new", "is_published", "updated_at")
    list_filter = ("category", "level", "delivery_format", "is_published")
    search_fields = ("title", "short_description", "description", "instructor_name")
    prepopulated_fields = {"slug": ("title",)}
    list_editable = ("is_new", "is_published")
    inlines = (CourseModuleInline,)
    fieldsets = (
        ("Présentation", {"fields": ("title", "slug", "category", "short_description", "description", "image_url")} ),
        ("Déroulement", {"fields": ("level", "duration_weeks", "delivery_format", "learning_mode", "instructor", "instructor_name", "project_description")}),
        ("Prérequis", {"fields": ("prerequisites",)}),
        ("Tarif et publication", {"fields": ("price_fcfa", "is_new", "is_published")}),
    )


@admin.register(DigitalProduct)
class DigitalProductAdmin(InstructorScopedAdmin):
    class StatusHistoryInline(admin.TabularInline):
        model = DigitalProductStatusHistory
        extra = 0
        can_delete = False
        fields = ("status", "changed_by", "note", "created_at")
        readonly_fields = fields

        def has_add_permission(self, request, obj=None):
            return False

        def has_change_permission(self, request, obj=None):
            return False

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.filter(creator=request.user) if self.is_scoped_instructor(request) else qs

    def object_is_owned(self, request, obj):
        return obj.creator_id == request.user.id

    def save_model(self, request, obj, form, change):
        previous_status = DigitalProduct.objects.filter(pk=obj.pk).values_list("review_status", flat=True).first() if change else None
        if self.is_scoped_instructor(request):
            obj.creator = request.user
            obj.is_published = False
            obj.review_status = DigitalProduct.ReviewStatus.DRAFT
        else:
            obj.is_published = obj.review_status == DigitalProduct.ReviewStatus.PUBLISHED
        super().save_model(request, obj, form, change)
        if previous_status != obj.review_status:
            DigitalProductStatusHistory.objects.create(
                product=obj,
                status=obj.review_status,
                changed_by=request.user,
                note="État modifié par l'équipe autorisée." if not self.is_scoped_instructor(request) else "Brouillon modifié par le créateur.",
            )

    class ProductAdminForm(forms.ModelForm):
        class Meta:
            model = DigitalProduct
            fields = "__all__"

        def clean(self):
            cleaned = super().clean()
            if cleaned.get("review_status") == DigitalProduct.ReviewStatus.PUBLISHED:
                if not self.instance.pk:
                    raise ValidationError("Approuvez d'abord l'offre avant de la publier.")
                current_status = DigitalProduct.objects.filter(pk=self.instance.pk).values_list("review_status", flat=True).first()
                if current_status not in {DigitalProduct.ReviewStatus.APPROVED, DigitalProduct.ReviewStatus.PUBLISHED}:
                    raise ValidationError("Seule une offre déjà approuvée peut être publiée.")
            return cleaned

    form = ProductAdminForm

    def get_fieldsets(self, request, obj=None):
        if self.is_scoped_instructor(request):
            return (("Presentation", {"fields": ("title", "slug", "product_type", "category", "short_description", "description", "cover_image", "image_url", "file", "access_conditions", "price_fcfa")}),)
        return super().get_fieldsets(request, obj)

    def get_list_editable(self, request):
        return () if self.is_scoped_instructor(request) else super().get_list_editable(request)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "creator":
            kwargs["queryset"] = User.objects.filter(role=User.Role.INSTRUCTOR)
            if self.is_scoped_instructor(request):
                kwargs["queryset"] = kwargs["queryset"].filter(pk=request.user.pk)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    list_display = ("title", "product_type", "category", "price_fcfa", "creator", "review_status", "views_count", "is_featured", "is_new", "is_published", "updated_at")
    list_filter = ("product_type", "category", "review_status", "is_featured", "is_published")
    search_fields = ("title", "short_description", "description")
    prepopulated_fields = {"slug": ("title",)}
    list_editable = ("is_featured", "is_new")
    fieldsets = (
        ("Présentation", {"fields": ("title", "slug", "product_type", "category", "short_description", "description", "cover_image", "image_url", "file")} ),
        ("Livre externe", {"fields": ("is_external", "external_url")} ),
        ("Tarif et validation", {"fields": ("price_fcfa", "creator", "access_conditions", "review_status", "submitted_at", "is_featured", "is_new")}),
    )
    inlines = (StatusHistoryInline,)


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "event_type", "starts_at", "city", "is_published")
    list_filter = ("event_type", "is_published", "city")
    search_fields = ("title", "summary", "venue", "city")
    prepopulated_fields = {"slug": ("title",)}
    date_hierarchy = "starts_at"
    fieldsets = (
        ("Informations", {"fields": ("title", "slug", "event_type", "summary", "description", "image_url")} ),
        ("Date et lieu", {"fields": ("starts_at", "venue", "city")} ),
        ("Lien et publication", {"fields": ("external_url", "is_published")} ),
    )


@admin.register(SellerApplication)
class SellerApplicationAdmin(admin.ModelAdmin):
    list_display = ("full_name", "expertise", "email", "status", "submitted_at")
    list_filter = ("status", "submitted_at")
    search_fields = ("full_name", "email", "expertise", "message")
    readonly_fields = ("submitted_at",)
    fields = ("full_name", "email", "phone", "expertise", "portfolio_url", "message", "status", "submitted_at")


@admin.register(CourseModule)
class CourseModuleAdmin(InstructorScopedAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.filter(course__instructor=request.user) if self.is_scoped_instructor(request) else qs

    def object_is_owned(self, request, obj):
        return obj.course.instructor_id == request.user.id

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "course" and self.is_scoped_instructor(request):
            kwargs["queryset"] = Course.objects.filter(instructor=request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    list_display = ("title", "course", "position")
    list_filter = ("course",)
    search_fields = ("title", "course__title")
    inlines = (LessonInline,)


@admin.register(Lesson)
class LessonAdmin(InstructorScopedAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.filter(module__course__instructor=request.user) if self.is_scoped_instructor(request) else qs

    def object_is_owned(self, request, obj):
        return obj.module.course.instructor_id == request.user.id

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "module" and self.is_scoped_instructor(request):
            kwargs["queryset"] = CourseModule.objects.filter(course__instructor=request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    list_display = ("title", "module", "content_type", "position", "is_preview")
    list_filter = ("content_type", "is_preview", "module__course")
    search_fields = ("title", "body", "module__title", "module__course__title")
    inlines = (LessonResourceInline,)


@admin.register(LessonResource)
class LessonResourceAdmin(InstructorScopedAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.filter(lesson__module__course__instructor=request.user) if self.is_scoped_instructor(request) else qs

    def object_is_owned(self, request, obj):
        return obj.lesson.module.course.instructor_id == request.user.id

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "lesson" and self.is_scoped_instructor(request):
            kwargs["queryset"] = Lesson.objects.filter(module__course__instructor=request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    list_display = ("title", "lesson", "position")
    list_filter = ("lesson__module__course",)
    search_fields = ("title", "lesson__title")
    readonly_fields = ("protected_download",)
    fields = ("lesson", "title", "file", "external_url", "position", "protected_download")

    @admin.display(description="Accès protégé au fichier")
    def protected_download(self, obj):
        if not obj or not obj.pk or not obj.file:
            return "—"
        url = reverse("download_lesson_resource", kwargs={"resource_id": obj.pk})
        return format_html('<a href="{}">Télécharger le document</a>', url)


@admin.register(Enrollment)
class EnrollmentAdmin(InstructorScopedAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.filter(course__instructor=request.user) if self.is_scoped_instructor(request) else qs

    def object_is_owned(self, request, obj):
        return obj.course.instructor_id == request.user.id

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "course" and self.is_scoped_instructor(request):
            kwargs["queryset"] = Course.objects.filter(instructor=request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    list_display = ("user", "course", "enrolled_at")
    list_filter = ("course", "enrolled_at")
    search_fields = ("user__username", "user__email", "course__title")
    readonly_fields = ("enrolled_at",)


@admin.register(LessonProgress)
class LessonProgressAdmin(InstructorScopedAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.filter(enrollment__course__instructor=request.user) if self.is_scoped_instructor(request) else qs

    def object_is_owned(self, request, obj):
        return obj.enrollment.course.instructor_id == request.user.id

    list_display = ("enrollment", "lesson", "is_completed", "completed_at")
    list_filter = ("is_completed", "lesson__module__course")
    search_fields = ("enrollment__user__username", "lesson__title")

@admin.register(ProjectSubmission)
class ProjectSubmissionAdmin(InstructorScopedAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.filter(enrollment__course__instructor=request.user) if self.is_scoped_instructor(request) else qs

    def object_is_owned(self, request, obj):
        return obj.enrollment.course.instructor_id == request.user.id

    list_display = ("lesson", "enrollment", "status", "submitted_at")
    list_filter = ("status", "lesson__module__course")
    search_fields = ("lesson__title", "enrollment__user__username", "enrollment__user__email", "notes")
    readonly_fields = ("enrollment", "lesson", "project_url", "notes", "submitted_at")
    fields = ("enrollment", "lesson", "project_url", "notes", "status", "feedback", "submitted_at")


@admin.register(Certificate)
class CertificateAdmin(InstructorScopedAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.filter(enrollment__course__instructor=request.user) if self.is_scoped_instructor(request) else qs

    def object_is_owned(self, request, obj):
        return obj.enrollment.course.instructor_id == request.user.id

    list_display = ("number", "enrollment", "issued_at")
    search_fields = ("number", "enrollment__user__username", "enrollment__course__title")
    list_filter = ("issued_at",)
    readonly_fields = ("enrollment", "number", "issued_at")


class AssessmentQuestionInline(admin.StackedInline):
    model = AssessmentQuestion
    extra = 0
    fields = ("prompt", "choice_a", "choice_b", "choice_c", "choice_d", "correct_option", "points", "position")


@admin.register(Assessment)
class AssessmentAdmin(InstructorScopedAdmin):
    class AssessmentAdminForm(forms.ModelForm):
        class Meta:
            model = Assessment
            fields = "__all__"

        def clean(self):
            cleaned = super().clean()
            module = cleaned.get("module")
            course = cleaned.get("course")
            if module and course and module.course_id != course.pk:
                self.add_error("module", "Choisissez un module de la formation sélectionnée.")
            return cleaned

    form = AssessmentAdminForm
    inlines = (AssessmentQuestionInline,)
    list_display = ("title", "course", "module", "passing_score", "is_published", "position")
    list_filter = ("is_published", "course")
    search_fields = ("title", "course__title")
    list_editable = ("is_published", "position")

    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related("course", "module")
        return qs.filter(course__instructor=request.user) if self.is_scoped_instructor(request) else qs

    def object_is_owned(self, request, obj):
        return obj.course.instructor_id == request.user.id

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if self.is_scoped_instructor(request):
            if db_field.name == "course":
                kwargs["queryset"] = Course.objects.filter(instructor=request.user)
            elif db_field.name == "module":
                kwargs["queryset"] = CourseModule.objects.filter(course__instructor=request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(AssessmentAttempt)
class AssessmentAttemptAdmin(InstructorScopedAdmin):
    list_display = ("assessment", "enrollment", "score", "passed", "submitted_at")
    list_filter = ("passed", "assessment__course")
    search_fields = ("assessment__title", "enrollment__user__username", "enrollment__user__email")
    readonly_fields = ("enrollment", "assessment", "answers", "score", "passed", "submitted_at")
    fields = readonly_fields

    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related("assessment__course", "enrollment__user")
        return qs.filter(assessment__course__instructor=request.user) if self.is_scoped_instructor(request) else qs

    def object_is_owned(self, request, obj):
        return obj.assessment.course.instructor_id == request.user.id

    def has_add_permission(self, request):
        return False


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "course", "product_title", "unit_price_fcfa", "quantity")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("number", "user", "status", "payment_status", "total_fcfa", "created_at")
    list_filter = ("status", "payment_status", "created_at")
    search_fields = ("number", "user__username", "user__email")
    readonly_fields = ("number", "user", "status", "payment_status", "subtotal_fcfa", "discount_fcfa", "total_fcfa", "promo_code", "created_at", "updated_at")
    inlines = (OrderItemInline,)


@admin.register(PromoCode)
class PromoCodeAdmin(admin.ModelAdmin):
    list_display = ("code", "discount_percent", "discount_fcfa", "use_count", "max_uses", "is_active", "starts_at", "ends_at")
    list_filter = ("is_active",)
    search_fields = ("code",)


@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(admin.ModelAdmin):
    list_display = ("reference", "order", "event_reservation", "provider", "status", "amount_fcfa", "currency", "created_at", "verified_at")
    list_filter = ("provider", "status", "currency", "created_at")
    search_fields = ("reference", "provider_transaction_id", "order__number", "order__user__email", "event_reservation__event__title", "event_reservation__user__email")
    readonly_fields = tuple(field.name for field in PaymentTransaction._meta.fields)


@admin.register(PaymentWebhookEvent)
class PaymentWebhookEventAdmin(admin.ModelAdmin):
    list_display = ("provider", "idempotency_key", "processing_status", "transaction", "received_at", "processed_at")
    list_filter = ("provider", "processing_status", "received_at")
    search_fields = ("idempotency_key", "transaction__reference", "transaction__order__number")
    readonly_fields = tuple(field.name for field in PaymentWebhookEvent._meta.fields)


@admin.register(EventReservation)
class EventReservationAdmin(admin.ModelAdmin):
    list_display = ("event", "user", "status", "payment_status", "checked_in_at", "created_at")
    list_filter = ("status", "payment_status")
    search_fields = ("event__title", "user__username", "user__email")
    readonly_fields = ("status", "payment_status")


@admin.register(CommissionRule)
class CommissionRuleAdmin(admin.ModelAdmin):
    list_display = ("name", "creator", "offer_type", "commission_bps", "settlement_days", "starts_at", "ends_at", "is_active")
    list_filter = ("is_active", "offer_type")
    search_fields = ("name", "creator__username", "creator__email")


@admin.register(CreatorEarning)
class CreatorEarningAdmin(admin.ModelAdmin):
    list_display = ("creator", "offer_title", "gross_amount_xaf", "commission_amount_xaf", "net_amount_xaf", "status", "created_at")
    list_filter = ("status", "offer_type", "created_at")
    search_fields = ("creator__username", "creator__email", "offer_title", "payment_transaction__reference")
    readonly_fields = tuple(field.name for field in CreatorEarning._meta.fields)
    def has_add_permission(self, request): return False


@admin.register(SellerPayoutRequest)
class SellerPayoutRequestAdmin(admin.ModelAdmin):
    list_display = ("creator", "amount_xaf", "channel", "status", "transfer_reference", "requested_at", "paid_at")
    list_filter = ("status", "channel", "requested_at")
    search_fields = ("creator__username", "creator__email", "phone_number", "transfer_reference")
    readonly_fields = tuple(field.name for field in SellerPayoutRequest._meta.fields)
    def has_add_permission(self, request): return False
