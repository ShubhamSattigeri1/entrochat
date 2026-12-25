from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from .models import (
    Conversation,
    ConversationParticipant,
    Message,
    Participant,
)


class ChatRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_participant(self, participant_id: str) -> Participant | None:
        return self.session.get(Participant, participant_id)

    def get_participant_by_display_name(self, display_name: str) -> Participant | None:
        from sqlalchemy import select
        statement = (
            select(Participant)
            .where(Participant.display_name == display_name)
            .order_by(Participant.created_at, Participant.id)
        )
        return self.session.scalar(statement)

    def get_or_create_conversation_between(
        self,
        participant_id_a: str,
        participant_id_b: str,
    ) -> Conversation:
        """Find existing conversation with exactly these two participants, or create one."""
        # Find conversations that have BOTH participants
        # Use a subquery to count memberships per conversation
        from sqlalchemy import func
        
        subquery = (
            select(ConversationParticipant.conversation_id)
            .where(ConversationParticipant.participant_id.in_([participant_id_a, participant_id_b]))
            .group_by(ConversationParticipant.conversation_id)
            .having(func.count(ConversationParticipant.participant_id) == 2)
            .subquery()
        )
        
        statement = (
            select(Conversation)
            .options(
                selectinload(Conversation.memberships)
                .selectinload(ConversationParticipant.participant)
            )
            .where(Conversation.id.in_(select(subquery.c.conversation_id)))
        )
        existing = self.session.scalar(statement)
        if existing:
            return existing
        
        # Create new conversation with both participants
        conversation = Conversation()
        self.session.add(conversation)
        self.session.flush()
        
        self.add_membership(conversation.id, participant_id_a)
        self.add_membership(conversation.id, participant_id_b)
        
        self.session.commit()
        self.session.refresh(conversation)
        return conversation

    def get_conversation(self, conversation_id: str) -> Conversation | None:
        statement = (
            select(Conversation)
            .options(
                selectinload(Conversation.memberships)
                .selectinload(ConversationParticipant.participant)
            )
            .where(Conversation.id == conversation_id)
        )
        return self.session.scalar(statement)

    def is_member(self, conversation_id: str, participant_id: str) -> bool:
        statement = select(ConversationParticipant.conversation_id).where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.participant_id == participant_id,
        )
        return self.session.scalar(statement) is not None

    def get_membership(
        self,
        conversation_id: str,
        participant_id: str,
    ) -> ConversationParticipant | None:
        return self.session.get(
            ConversationParticipant,
            (conversation_id, participant_id),
        )

    def list_conversations(self) -> list[Conversation]:
        statement = (
            select(Conversation)
            .options(
                selectinload(Conversation.memberships)
                .selectinload(ConversationParticipant.participant)
            )
            .order_by(Conversation.created_at.desc(), Conversation.id.desc())
        )
        return list(self.session.scalars(statement).all())

    def list_conversations_for_participant(self, participant_id: str) -> list[Conversation]:
        statement = (
            select(Conversation)
            .join(
                ConversationParticipant,
                ConversationParticipant.conversation_id == Conversation.id,
            )
            .where(ConversationParticipant.participant_id == participant_id)
            .options(
                selectinload(Conversation.memberships)
                .selectinload(ConversationParticipant.participant)
            )
            .order_by(Conversation.created_at.desc(), Conversation.id.desc())
        )
        return list(self.session.scalars(statement).all())

    def add_membership(
        self,
        conversation_id: str,
        participant_id: str,
    ) -> ConversationParticipant:
        membership = ConversationParticipant(
            conversation_id=conversation_id,
            participant_id=participant_id,
        )
        self.session.add(membership)
        return membership

    def remove_membership(self, membership: ConversationParticipant) -> None:
        self.session.delete(membership)

    def find_message_by_client_id(
        self,
        conversation_id: str,
        sender_id: str,
        client_message_id: str,
    ) -> Message | None:
        statement = (
            select(Message)
            .options(selectinload(Message.sender))
            .where(
                Message.conversation_id == conversation_id,
                Message.sender_id == sender_id,
                Message.client_message_id == client_message_id,
            )
        )
        return self.session.scalar(statement)

    def add_message(self, message: Message) -> None:
        self.session.add(message)

    def history(self, conversation_id: str, limit: int) -> list[Message]:
        statement = (
            select(Message)
            .options(selectinload(Message.sender))
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
        )
        return list(reversed(self.session.scalars(statement).all()))

    def delete_memberships_for_participant(
        self,
        conversation_id: str,
        participant_id: str,
    ) -> None:
        self.session.execute(
            delete(ConversationParticipant).where(
                ConversationParticipant.conversation_id == conversation_id,
                ConversationParticipant.participant_id == participant_id,
            )
        )
