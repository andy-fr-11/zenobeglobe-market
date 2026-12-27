from django.urls import path

from . import views

app_name = "accounts"
urlpatterns = [
    path("inscription/", views.signup, name="signup"),
    path("connexion/", views.user_login, name="login"),
    path("deconnexion/", views.user_logout, name="logout"),
    path("verification-email/<str:token>/", views.verify_email, name="verify_email"),
    path("renvoyer-verification/", views.resend_verification, name="resend_verification"),
    path("profil/", views.profile, name="profile"),
    path("sessions/", views.user_sessions, name="sessions"),
    path("mot-de-passe/oublie/", views.AccountPasswordResetView.as_view(), name="password_reset"),
    path("mot-de-passe/envoye/", views.AccountPasswordResetDoneView.as_view(), name="password_reset_done"),
    path("mot-de-passe/reinitialiser/<uidb64>/<token>/", views.AccountPasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("mot-de-passe/reinitialise/", views.AccountPasswordResetCompleteView.as_view(), name="password_reset_complete"),
    path("mot-de-passe/modifier/", views.AccountPasswordChangeView.as_view(), name="password_change"),
    path("mot-de-passe/modifie/", views.AccountPasswordChangeDoneView.as_view(), name="password_change_done"),
]
