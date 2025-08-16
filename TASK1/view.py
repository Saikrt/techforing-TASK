from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login
from django.core.mail import send_mail
from django.conf import settings
from .models import Invitation
from .serializers import InvitationSerializer, AcceptInvitationSerializer

class CreateInvitationView(generics.CreateAPIView):
    queryset = Invitation.objects.all()
    serializer_class = InvitationSerializer
    permission_classes = [IsAuthenticated]
    
    def perform_create(self, serializer):
        # Get client IP
        x_forwarded_for = self.request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = self.request.META.get('REMOTE_ADDR')
        
        invitation = serializer.save(inviter_ip=ip)
        
        # Send invitation email
        self.send_invitation_email(invitation)
    
    def send_invitation_email(self, invitation):
        subject = f"Invitation to join {invitation.tenant.name}"
        message = f"""
        Hi {invitation.name},
        
        You've been invited to join {invitation.tenant.name}.
        Please click the link below to accept your invitation:
        
        {settings.FRONTEND_URL}/accept-invitation?token={invitation.token}
        
        This invitation will expire on {invitation.expiration_date.strftime('%Y-%m-%d %H:%M:%S')}.
        
        Best regards,
        The Team
        """
        
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [invitation.email],
            fail_silently=False,
        )

@api_view(['POST'])
@permission_classes([AllowAny])
def accept_invitation(request):
    serializer = AcceptInvitationSerializer(data=request.data)
    if serializer.is_valid():
        token = serializer.validated_data['token']
        password = serializer.validated_data['password']
        
        try:
            invitation = Invitation.objects.get(token=token, status='PENDING')
        except Invitation.DoesNotExist:
            return Response({'error': 'Invalid invitation token'}, 
                          status=status.HTTP_400_BAD_REQUEST)
        
        if invitation.is_expired():
            invitation.status = 'EXPIRED'
            invitation.save()
            return Response({'error': 'Invitation has expired'}, 
                          status=status.HTTP_400_BAD_REQUEST)
        
        # Create user
        user, created = User.objects.get_or_create(
            email=invitation.email,
            defaults={
                'username': invitation.email,
                'first_name': invitation.name.split()[0] if invitation.name else '',
                'last_name': ' '.join(invitation.name.split()[1:]) if len(invitation.name.split()) > 1 else '',
            }
        )
        
        if created:
            user.set_password(password)
            user.save()
        
        # Update invitation status
        invitation.status = 'ACCEPTED'
        invitation.save()
        
        return Response({'message': 'Invitation accepted successfully'}, 
                       status=status.HTTP_200_OK)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def cancel_invitation(request, invitation_id):
    try:
        invitation = Invitation.objects.get(id=invitation_id, status='PENDING')
        invitation.status = 'CANCELLED'
        invitation.save()
        return Response({'message': 'Invitation cancelled successfully'})
    except Invitation.DoesNotExist:
        return Response({'error': 'Invitation not found or already processed'}, 
                       status=status.HTTP_404_NOT_FOUND)

# management/commands/expire_invitations.py
from django.core.management.base import BaseCommand
from django.utils import timezone
from myapp.models import Invitation

class Command(BaseCommand):
    help = 'Mark expired invitations as expired'
    
    def handle(self, *args, **options):
        expired_invitations = Invitation.objects.filter(
            status='PENDING',
            expiration_date__lt=timezone.now()
        )
        
        count = expired_invitations.update(status='EXPIRED')
        self.stdout.write(
            self.style.SUCCESS(f'Successfully marked {count} invitations as expired')
        )

# Celery task alternative (tasks.py)
from celery import shared_task
from django.utils import timezone
from .models import Invitation

@shared_task
def expire_invitations():
    expired_invitations = Invitation.objects.filter(
        status='PENDING',
        expiration_date__lt=timezone.now()
    )
    
    count = expired_invitations.update(status='EXPIRED')
    return f'Marked {count} invitations as expired'