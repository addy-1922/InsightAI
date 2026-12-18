from rest_framework import serializers
from .models import Conversation, ChatMessage


class AskQuestionSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=2000, allow_blank=False)
    top_k = serializers.IntegerField(required=False, default=4, min_value=1, max_value=10)
    conversation_id = serializers.IntegerField(required=False)


class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = ["id", "role", "content", "sources", "created_at"]


class ConversationSerializer(serializers.ModelSerializer):
    messages = ChatMessageSerializer(many=True, read_only=True)

    class Meta:
        model = Conversation
        fields = ["id", "document", "title", "created_at", "updated_at", "messages"]
