from rest_framework import serializers
from .models import Invitation, Tenant

class InvitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invitation
        fields = ['id', 'name', 'email', 'tenant', 'status', 'token', 
                 'expiration_date', 'created_at', 'inviter_ip', 'note']
        read_only_fields = ['token', 'status', 'expiration_date', 'created_at']

class AcceptInvitationSerializer(serializers.Serializer):
    token = serializers.CharField()
    password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)
    
    def validate(self, data):
        if data['password'] != data['confirm_password']:
            raise serializers.ValidationError("Passwords don't match")
        return data