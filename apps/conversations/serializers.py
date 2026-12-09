from rest_framework import serializers

from apps.conversations.models import Conversation, Message


class MessageSerializer(serializers.ModelSerializer):
    """Serializer for conversation messages."""

    class Meta:
        model = Message
        fields = ('id', 'role', 'content', 'created_at')
        read_only_fields = fields


class ConversationListSerializer(serializers.ModelSerializer):
    """Summary serializer for listing user conversations."""

    message_count = serializers.IntegerField(source='messages.count', read_only=True)

    class Meta:
        model = Conversation
        fields = ('id', 'title', 'message_count', 'created_at', 'updated_at')
        read_only_fields = ('id', 'message_count', 'created_at', 'updated_at')


class ConversationDetailSerializer(serializers.ModelSerializer):
    """Detailed serializer including ordered messages."""

    messages = MessageSerializer(many=True, read_only=True)

    class Meta:
        model = Conversation
        fields = ('id', 'title', 'created_at', 'updated_at', 'messages')
        read_only_fields = ('id', 'created_at', 'updated_at', 'messages')


class ConversationCreateSerializer(serializers.Serializer):
    """Validate conversation creation payload."""

    title = serializers.CharField(max_length=255, required=False, default='New Analysis')
