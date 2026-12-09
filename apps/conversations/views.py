from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.conversations.models import Conversation
from apps.conversations.serializers import (
    ConversationCreateSerializer,
    ConversationDetailSerializer,
    ConversationListSerializer,
)


class ConversationListCreateView(APIView):
    """List user's conversations or create a new conversation."""

    permission_classes = (IsAuthenticated,)

    def get(self, request: Request) -> Response:
        queryset = Conversation.objects.filter(user=request.user).prefetch_related('messages')
        serializer = ConversationListSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request: Request) -> Response:
        serializer = ConversationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conversation = Conversation.objects.create(
            user=request.user,
            title=serializer.validated_data['title'].strip() or 'New Analysis',
        )
        return Response(
            ConversationDetailSerializer(conversation).data,
            status=status.HTTP_201_CREATED,
        )


class ConversationDetailView(APIView):
    """Retrieve or delete a single user-owned conversation."""

    permission_classes = (IsAuthenticated,)

    def get(self, request: Request, conversation_id: str) -> Response:
        conversation = get_object_or_404(
            Conversation.objects.prefetch_related('messages'),
            id=conversation_id,
            user=request.user,
        )
        return Response(
            ConversationDetailSerializer(conversation).data,
            status=status.HTTP_200_OK,
        )

    def delete(self, request: Request, conversation_id: str) -> Response:
        conversation = get_object_or_404(
            Conversation,
            id=conversation_id,
            user=request.user,
        )
        conversation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
