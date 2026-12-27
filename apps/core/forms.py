from django import forms
from django.forms import inlineformset_factory

from apps.accounts.models import User
from .models import Assessment, AssessmentQuestion, Course, CourseModule, DigitalProduct, Enrollment, Event, Lesson, LessonResource, ProjectSubmission, SellerApplication, SellerPayoutRequest


class SellerPayoutRequestForm(forms.ModelForm):
    class Meta:
        model = SellerPayoutRequest
        fields = ("recipient_name", "phone_number", "channel")
        labels = {"recipient_name": "Nom du titulaire Mobile Money", "phone_number": "Numéro Mobile Money", "channel": "Opérateur"}
        widgets = {"recipient_name": forms.TextInput(attrs={"autocomplete": "name"}), "phone_number": forms.TelInput(attrs={"autocomplete": "tel"})}

    def clean_phone_number(self):
        phone = self.cleaned_data["phone_number"].replace(" ", "").replace("-", "")
        if not phone.startswith("+") or not phone[1:].isdigit() or not 8 <= len(phone[1:]) <= 15:
            raise forms.ValidationError("Saisissez le numéro avec son indicatif pays, par exemple +2376…")
        return phone


class AssessmentAttemptForm(forms.Form):
    def __init__(self, *args, questions, **kwargs):
        super().__init__(*args, **kwargs)
        for question in questions:
            self.fields[f"question_{question.pk}"] = forms.ChoiceField(
                label=question.prompt,
                choices=question.choices,
                widget=forms.RadioSelect,
                required=True,
            )


class CourseStudioForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ("title", "category", "short_description", "description", "level", "duration_weeks", "delivery_format", "learning_mode", "prerequisites", "price_fcfa", "instructor_name", "project_description", "image_url", "is_new", "is_published")
        labels = {
            "title": "Nom de la formation", "category": "Domaine", "short_description": "Résumé",
            "description": "Présentation complète", "level": "Niveau", "duration_weeks": "Durée en semaines",
            "delivery_format": "Format", "learning_mode": "Accompagnement", "prerequisites": "Formations prérequises",
            "price_fcfa": "Prix en FCFA (0 pour gratuit)", "instructor_name": "Nom affiché du formateur",
            "project_description": "Projet final", "image_url": "Image de couverture (URL)",
            "is_new": "Afficher comme nouveauté", "is_published": "Publier la formation",
        }
        widgets = {
            "short_description": forms.TextInput(attrs={"maxlength": 280}),
            "description": forms.Textarea(attrs={"rows": 7}),
            "project_description": forms.Textarea(attrs={"rows": 4}),
            "prerequisites": forms.SelectMultiple(attrs={"size": 5}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["prerequisites"].queryset = Course.objects.filter(is_published=True).exclude(pk=self.instance.pk)

    def clean(self):
        cleaned = super().clean()
        instructor = cleaned.get("instructor") if "instructor" in cleaned else self.instance.instructor
        if cleaned.get("learning_mode") == Course.LearningMode.INSTRUCTOR_LED and not instructor:
            self.add_error("learning_mode", "Le mode avec formateur nécessite un formateur attribué.")
        prerequisites = cleaned.get("prerequisites")
        if self.instance.pk and prerequisites:
            frontier = list(prerequisites)
            visited = set()
            while frontier:
                prerequisite = frontier.pop()
                if prerequisite.pk == self.instance.pk:
                    self.add_error("prerequisites", "Ces prérequis créeraient une boucle entre formations.")
                    break
                if prerequisite.pk not in visited:
                    visited.add(prerequisite.pk)
                    frontier.extend(prerequisite.prerequisites.all())
        return cleaned


class StaffCourseStudioForm(CourseStudioForm):
    class Meta(CourseStudioForm.Meta):
        fields = CourseStudioForm.Meta.fields + ("instructor",)
        labels = {**CourseStudioForm.Meta.labels, "instructor": "Formateur responsable"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["instructor"].queryset = User.objects.filter(role=User.Role.INSTRUCTOR, is_active=True).order_by("username")


class CourseModuleStudioForm(forms.ModelForm):
    class Meta:
        model = CourseModule
        fields = ("title", "description", "position")
        labels = {"title": "Titre du module", "description": "Objectifs et présentation", "position": "Ordre d'affichage"}
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}


class LessonStudioForm(forms.ModelForm):
    class Meta:
        model = Lesson
        fields = ("title", "content_type", "body", "video_url", "duration_minutes", "position", "is_preview")
        labels = {"title": "Titre de la leçon", "content_type": "Type de contenu", "body": "Contenu / consignes", "video_url": "Lien vidéo", "duration_minutes": "Durée en minutes", "position": "Ordre dans le module", "is_preview": "Autoriser un aperçu public"}
        widgets = {"body": forms.Textarea(attrs={"rows": 9}), "video_url": forms.URLInput(attrs={"placeholder": "https://..."})}

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("content_type") == Lesson.ContentType.VIDEO and not cleaned.get("video_url"):
            self.add_error("video_url", "Ajoutez le lien de la vidéo hébergée pour cette leçon.")
        return cleaned


class LessonResourceStudioForm(forms.ModelForm):
    class Meta:
        model = LessonResource
        fields = ("title", "file", "external_url", "position")
        labels = {"title": "Nom de la ressource", "file": "Fichier à télécharger", "external_url": "Lien externe (facultatif)", "position": "Ordre d'affichage"}
        widgets = {"external_url": forms.URLInput(attrs={"placeholder": "https://..."})}

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("file") and not self.instance.file and not cleaned.get("external_url"):
            raise forms.ValidationError("Ajoutez un fichier ou un lien externe à cette ressource.")
        return cleaned


class AssessmentStudioForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = ("title", "module", "instructions", "passing_score", "position", "is_published")
        labels = {"title": "Nom de l'évaluation", "module": "Module associé", "instructions": "Consignes", "passing_score": "Seuil de réussite (%)", "position": "Ordre", "is_published": "Rendre l'évaluation accessible"}
        widgets = {"instructions": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, course, **kwargs):
        super().__init__(*args, **kwargs)
        self.course = course
        self.fields["module"].queryset = CourseModule.objects.filter(course=course)


class AssessmentQuestionStudioForm(forms.ModelForm):
    class Meta:
        model = AssessmentQuestion
        fields = ("prompt", "choice_a", "choice_b", "choice_c", "choice_d", "correct_option", "points", "position")
        labels = {"prompt": "Question", "choice_a": "Option A", "choice_b": "Option B", "choice_c": "Option C", "choice_d": "Option D", "correct_option": "Bonne réponse", "points": "Points", "position": "Ordre"}
        widgets = {"prompt": forms.Textarea(attrs={"rows": 3})}


AssessmentQuestionFormSet = inlineformset_factory(
    Assessment,
    AssessmentQuestion,
    form=AssessmentQuestionStudioForm,
    extra=1,
    can_delete=True,
)


class EventStudioForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ("title", "event_type", "summary", "description", "starts_at", "ends_at", "capacity", "ticket_price", "venue", "city", "image_url", "external_url", "is_published")
        labels = {"starts_at": "Date et heure de début", "ends_at": "Date et heure de fin", "capacity": "Nombre de places (vide = illimité)", "ticket_price": "Prix du billet (FCFA)", "external_url": "Lien officiel / informations de l'événement", "is_published": "Publier l'événement"}
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def clean(self):
        cleaned = super().clean()
        starts_at, ends_at = cleaned.get("starts_at"), cleaned.get("ends_at")
        if starts_at and ends_at and ends_at <= starts_at:
            self.add_error("ends_at", "La fin doit se situer après le début.")
        return cleaned


class CreatorEventStudioForm(EventStudioForm):
    class Meta(EventStudioForm.Meta):
        fields = ("title", "event_type", "summary", "description", "starts_at", "ends_at", "capacity", "ticket_price", "venue", "city", "image_url", "external_url")


class SellerApplicationReviewForm(forms.ModelForm):
    class Meta:
        model = SellerApplication
        fields = ("status",)


class UserManagementForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("role", "is_active", "email_verified")
        labels = {"role": "Rôle marketplace", "is_active": "Compte actif", "email_verified": "Adresse vérifiée"}


class EnrollmentStudioForm(forms.ModelForm):
    class Meta:
        model = Enrollment
        fields = ("user", "course")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["user"].queryset = User.objects.filter(is_active=True).order_by("username")
        self.fields["course"].queryset = Course.objects.filter(is_published=True).order_by("title")

    def clean(self):
        cleaned = super().clean()
        user, course = cleaned.get("user"), cleaned.get("course")
        if user and course and Enrollment.objects.filter(user=user, course=course).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Cet apprenant est déjà inscrit à cette formation.")
        return cleaned


class ProjectReviewForm(forms.ModelForm):
    class Meta:
        model = ProjectSubmission
        fields = ("status", "feedback")
        labels = {"status": "État du projet", "feedback": "Retour au apprenant"}
        widgets = {"feedback": forms.Textarea(attrs={"rows": 5})}


class DigitalProductReviewForm(forms.ModelForm):
    review_note = forms.CharField(label="Note de validation", required=False, max_length=500, widget=forms.Textarea(attrs={"rows": 2}))

    class Meta:
        model = DigitalProduct
        fields = ("review_status",)
        labels = {"review_status": "Statut de publication"}

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("review_status") == DigitalProduct.ReviewStatus.PUBLISHED and self.instance.review_status not in {DigitalProduct.ReviewStatus.APPROVED, DigitalProduct.ReviewStatus.PUBLISHED}:
            self.add_error("review_status", "L'offre doit d'abord être approuvée par l'équipe.")
        return cleaned


class DigitalProductForm(forms.ModelForm):
    class Meta:
        model = DigitalProduct
        fields = ("title", "product_type", "category", "short_description", "description", "cover_image", "image_url", "price_fcfa", "access_conditions", "file")
        labels = {
            "title": "Titre de l'offre",
            "product_type": "Type de produit",
            "category": "Domaine",
            "short_description": "Résumé",
            "description": "Description complète",
            "cover_image": "Image ou illustration",
            "image_url": "Lien d'image (facultatif)",
            "price_fcfa": "Prix en FCFA (0 pour gratuit)",
            "access_conditions": "Conditions d'accès",
            "file": "Fichier à fournir (PDF, vidéo, tutoriel, etc.)",
        }
        widgets = {
            "title": forms.TextInput(attrs={"maxlength": 180, "placeholder": "Ex. Guide pratique de cybersécurité"}),
            "short_description": forms.TextInput(attrs={"maxlength": 280, "placeholder": "En quelques mots, que propose cette offre ?"}),
            "description": forms.Textarea(attrs={"rows": 7, "placeholder": "Décrivez le contenu, le public visé et ce que la personne pourra en tirer."}),
            "access_conditions": forms.Textarea(attrs={"rows": 4, "placeholder": "Ex. Téléchargement après achat, accès à vie, lien de visionnage..."}),
            "cover_image": forms.ClearableFileInput(attrs={"accept": ".jpg,.jpeg,.png,.webp"}),
            "file": forms.ClearableFileInput(attrs={"accept": ".pdf,.mp4,.webm,.mov,.zip,.doc,.docx,.ppt,.pptx"}),
        }

    def clean_cover_image(self):
        image = self.cleaned_data.get("cover_image")
        if image and image.name.rsplit(".", 1)[-1].lower() not in {"jpg", "jpeg", "png", "webp"}:
            raise forms.ValidationError("Ajoutez une image JPG, PNG ou WebP.")
        if image and image.size > 8 * 1024 * 1024:
            raise forms.ValidationError("L'image ne doit pas dépasser 8 Mo.")
        return image

    def clean_file(self):
        uploaded = self.cleaned_data.get("file")
        allowed = {"pdf", "mp4", "webm", "mov", "zip", "doc", "docx", "ppt", "pptx"}
        if uploaded and uploaded.name.rsplit(".", 1)[-1].lower() not in allowed:
            raise forms.ValidationError("Formats acceptés : PDF, vidéo MP4/WebM/MOV, ZIP, Word ou PowerPoint.")
        if uploaded and uploaded.size > 250 * 1024 * 1024:
            raise forms.ValidationError("Le fichier ne doit pas dépasser 250 Mo.")
        return uploaded

class ProjectSubmissionForm(forms.ModelForm):
    class Meta:
        model = ProjectSubmission
        fields = ("project_url", "notes")
        labels = {
            "project_url": "Lien vers votre projet (facultatif)",
            "notes": "Presentez votre travail",
        }
        help_texts = {
            "project_url": "Lien GitHub, portfolio ou page publiee.",
            "notes": "Expliquez ce que vous avez realise et les difficultes rencontrees.",
        }
        widgets = {
            "project_url": forms.URLInput(attrs={"placeholder": "https://..."}),
            "notes": forms.Textarea(attrs={"rows": 5, "placeholder": "Decrivez votre projet..."}),
        }

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data.get("project_url") and not cleaned_data.get("notes"):
            raise forms.ValidationError("Ajoutez un lien ou une presentation de votre projet.")
        return cleaned_data


class SellerApplicationForm(forms.ModelForm):
    class Meta:
        model = SellerApplication
        fields = ("full_name", "email", "phone", "expertise", "portfolio_url", "message")
        labels = {
            "full_name": "Nom complet",
            "email": "Adresse e-mail",
            "phone": "Téléphone (facultatif)",
            "expertise": "Votre domaine d’expertise",
            "portfolio_url": "Portfolio ou exemple de travail (facultatif)",
            "message": "Que souhaitez-vous proposer sur la marketplace ?",
        }
        widgets = {
            "full_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "phone": forms.TelInput(attrs={"autocomplete": "tel"}),
            "expertise": forms.TextInput(attrs={"placeholder": "Ex. design, développement, entrepreneuriat..."}),
            "portfolio_url": forms.URLInput(attrs={"placeholder": "https://..."}),
            "message": forms.Textarea(attrs={"rows": 5, "placeholder": "Présentez votre expérience et les offres que vous souhaitez partager."}),
        }
