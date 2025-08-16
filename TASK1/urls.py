from django.urls import path
from .. import views

urlpatterns = [
    path('invitations/', views.CreateInvitationView.as_view(), name='create-invitation'),
    path('invitations/accept/', views.accept_invitation, name='accept-invitation'),
    path('invitations/<int:invitation_id>/cancel/', views.cancel_invitation, name='cancel-invitation'),
]