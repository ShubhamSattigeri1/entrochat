"""Tests for database models and schema validation."""

import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from entrochat.messaging.models import (
    Base,
    Participant,
    Conversation,
    ConversationParticipant,
    Message,
    Device,
    PreKey,
    Envelope,
    DeviceToken,
)
from entrochat.messaging.database import Database


@pytest.fixture
def db():
    """Create a test database."""
    database = Database("sqlite://")
    Base.metadata.create_all(database.engine)
    yield database
    database.dispose()


@pytest.fixture
def session(db):
    """Create a test session."""
    with db.session() as session:
        yield session


def test_participant_model(session: Session):
    """Test Participant model creation and relationships."""
    participant = Participant(display_name="Test User")
    session.add(participant)
    session.commit()
    
    assert participant.id is not None
    assert participant.display_name == "Test User"
    assert participant.created_at is not None


def test_conversation_model(session: Session):
    """Test Conversation model creation."""
    participant = Participant(display_name="Test User")
    session.add(participant)
    session.commit()
    
    conversation = Conversation()
    session.add(conversation)
    session.flush()
    
    membership = ConversationParticipant(
        conversation_id=conversation.id,
        participant_id=participant.id
    )
    session.add(membership)
    session.commit()
    
    assert conversation.id is not None
    assert len(conversation.memberships) == 1
    assert conversation.memberships[0].participant_id == participant.id


def test_message_model(session: Session):
    """Test Message model with E2EE fields."""
    participant = Participant(display_name="Test User")
    session.add(participant)
    session.commit()
    
    conversation = Conversation()
    session.add(conversation)
    session.flush()
    
    membership = ConversationParticipant(
        conversation_id=conversation.id,
        participant_id=participant.id
    )
    session.add(membership)
    session.commit()
    
    # Test plaintext message (backward compatibility)
    message = Message(
        conversation_id=conversation.id,
        sender_id=participant.id,
        client_message_id="test-msg-1",
        content="Hello world",
        is_e2ee=False,
    )
    session.add(message)
    session.commit()
    
    assert message.id is not None
    assert message.is_e2ee is False
    assert message.envelope is None
    assert message.sender_device_id is None
    assert message.recipient_device_id is None


def test_e2ee_message_model(session: Session):
    """Test Message model with E2EE fields populated."""
    participant = Participant(display_name="Test User")
    session.add(participant)
    session.commit()
    
    conversation = Conversation()
    session.add(conversation)
    session.flush()
    
    membership = ConversationParticipant(
        conversation_id=conversation.id,
        participant_id=participant.id
    )
    session.add(membership)
    session.commit()
    
    # Test E2EE message
    envelope_data = b"encrypted-ciphertext"
    message = Message(
        conversation_id=conversation.id,
        sender_id=participant.id,
        client_message_id="test-msg-e2ee",
        content="",  # Empty for E2EE
        is_e2ee=True,
        envelope=envelope_data,
        message_type="ciphertext",
        sender_device_id=1,
        recipient_device_id=2,
        server_timestamp=None,
    )
    session.add(message)
    session.commit()
    
    assert message.is_e2ee is True
    assert message.envelope == envelope_data
    assert message.sender_device_id == 1
    assert message.recipient_device_id == 2


def test_device_model(session: Session):
    """Test Device model creation and constraints."""
    participant = Participant(display_name="Test User")
    session.add(participant)
    session.commit()
    
    device = Device(
        user_id=participant.id,
        device_id=1,
        registration_id=12345,
        identity_key_b64="base64-identity-key",
        device_type="web",
        enabled=True,
    )
    session.add(device)
    session.commit()
    
    assert device.user_id == participant.id
    assert device.device_id == 1
    assert device.registration_id == 12345
    assert device.enabled is True
    assert device.device_type == "web"


def test_device_constraints(session: Session):
    """Test Device model constraints."""
    participant = Participant(display_name="Test User")
    session.add(participant)
    session.commit()
    
    # Test device_id range constraint (1-5)
    device = Device(
        user_id=participant.id,
        device_id=6,  # Invalid - should be 1-5
        registration_id=12345,
        identity_key_b64="base64-identity-key",
    )
    session.add(device)
    with pytest.raises(Exception):
        session.commit()
    
    session.rollback()
    
    # Test registration_id range constraint (1-16383)
    device = Device(
        user_id=participant.id,
        device_id=1,
        registration_id=20000,  # Invalid - should be 1-16383
        identity_key_b64="base64-identity-key",
    )
    session.add(device)
    with pytest.raises(Exception):
        session.commit()


def test_prekey_model(session: Session):
    """Test PreKey model creation."""
    participant = Participant(display_name="Test User")
    session.add(participant)
    session.commit()
    
    device = Device(
        user_id=participant.id,
        device_id=1,
        registration_id=12345,
        identity_key_b64="base64-identity-key",
    )
    session.add(device)
    session.commit()
    
    prekey = PreKey(
        user_id=participant.id,
        device_id=1,
        key_type="ecPreKey",
        key_id=1,
        public_key_b64="base64-public-key",
        signature_b64=None,
        expires_at=__import__('datetime').datetime.now(__import__('datetime').timezone.utc) + __import__('datetime').timedelta(days=30),
    )
    session.add(prekey)
    session.commit()
    
    assert prekey.key_type == "ecPreKey"
    assert prekey.consumed is False
    assert prekey.signature_b64 is None


def test_envelope_model(session: Session):
    """Test Envelope model creation."""
    from datetime import datetime, timezone, timedelta
    
    participant = Participant(display_name="Test User")
    session.add(participant)
    session.commit()
    
    conversation = Conversation()
    session.add(conversation)
    session.flush()
    
    membership = ConversationParticipant(
        conversation_id=conversation.id,
        participant_id=participant.id
    )
    session.add(membership)
    session.commit()
    
    envelope = Envelope(
        conversation_id=conversation.id,
        sender_user_id=participant.id,
        sender_device_id=1,
        target_user_id=participant.id,
        target_device_id=1,
        payload={"type": "test", "data": "encrypted"},
        status="pending",
        message_type="ciphertext",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    session.add(envelope)
    session.commit()
    
    assert envelope.id is not None
    assert envelope.status == "pending"
    assert envelope.payload == {"type": "test", "data": "encrypted"}


def test_device_token_model(session: Session):
    """Test DeviceToken model creation."""
    participant = Participant(display_name="Test User")
    session.add(participant)
    session.commit()
    
    device = Device(
        user_id=participant.id,
        device_id=1,
        registration_id=12345,
        identity_key_b64="base64-identity-key",
    )
    session.add(device)
    session.commit()
    
    token = DeviceToken(
        token_hash="a" * 64,  # SHA-256 hash
        user_id=participant.id,
        device_id=1,
        expires_at=__import__('datetime').datetime.now(__import__('datetime').timezone.utc) + __import__('datetime').timedelta(minutes=15),
    )
    session.add(token)
    session.commit()
    
    assert token.token_hash == "a" * 64
    assert token.revoked is False


def test_foreign_key_cascade_delete(session: Session):
    """Test cascade delete behavior for foreign keys."""
    participant = Participant(display_name="Test User")
    session.add(participant)
    session.commit()
    
    device = Device(
        user_id=participant.id,
        device_id=1,
        registration_id=12345,
        identity_key_b64="base64-identity-key",
    )
    session.add(device)
    session.commit()
    
    prekey = PreKey(
        user_id=participant.id,
        device_id=1,
        key_type="ecPreKey",
        key_id=1,
        public_key_b64="base64-public-key",
        expires_at=__import__('datetime').datetime.now(__import__('datetime').timezone.utc) + __import__('datetime').timedelta(days=30),
    )
    session.add(prekey)
    session.commit()
    
    # Delete participant should cascade delete device and prekeys
    session.delete(participant)
    session.commit()
    
    # Verify cascaded deletes
    remaining_devices = session.query(Device).filter_by(user_id=participant.id).all()
    remaining_prekeys = session.query(PreKey).filter_by(user_id=participant.id).all()
    
    assert len(remaining_devices) == 0
    assert len(remaining_prekeys) == 0


def test_database_indexes_exist():
    """Test that all expected indexes are created in the database."""
    from entrochat.messaging.database import Database
    
    database = Database("sqlite://")
    Base.metadata.create_all(database.engine)
    
    inspector = inspect(database.engine)
    
    # Check devices indexes
    devices_indexes = {idx['name'] for idx in inspector.get_indexes('devices')}
    assert 'idx_devices_user' in devices_indexes
    assert 'idx_devices_enabled' in devices_indexes
    assert 'idx_devices_last_seen' in devices_indexes
    
    # Check prekeys indexes
    prekeys_indexes = {idx['name'] for idx in inspector.get_indexes('prekeys')}
    assert 'idx_prekeys_device_type' in prekeys_indexes
    assert 'idx_prekeys_expires' in prekeys_indexes
    assert 'idx_prekeys_unconsumed' in prekeys_indexes
    
    # Check envelopes indexes
    envelopes_indexes = {idx['name'] for idx in inspector.get_indexes('envelopes')}
    assert 'idx_envelopes_target' in envelopes_indexes
    assert 'idx_envelopes_conversation' in envelopes_indexes
    assert 'idx_envelopes_client_msg_id' in envelopes_indexes
    assert 'idx_envelopes_expires' in envelopes_indexes
    
    # Check messages new indexes
    messages_indexes = {idx['name'] for idx in inspector.get_indexes('messages')}
    assert 'idx_messages_client_msg_id' in messages_indexes
    assert 'idx_messages_conv_recipient_device' in messages_indexes
    assert 'idx_messages_is_e2ee' in messages_indexes
    assert 'idx_messages_sender_device' in messages_indexes
    
    # Check device_tokens indexes
    tokens_indexes = {idx['name'] for idx in inspector.get_indexes('device_tokens')}
    assert 'idx_device_tokens_user' in tokens_indexes
    assert 'idx_device_tokens_expires' in tokens_indexes
    
    database.dispose()


def test_existing_data_preserved_after_migration():
    """Test that existing data structure is preserved."""
    from entrochat.messaging.database import Database
    
    database = Database("sqlite://")
    Base.metadata.create_all(database.engine)
    
    with database.session() as session:
        # Create participant
        participant = Participant(display_name="Existing User")
        session.add(participant)
        session.commit()
        
        # Create conversation
        conversation = Conversation()
        session.add(conversation)
        session.flush()
        
        # Add membership
        membership = ConversationParticipant(
            conversation_id=conversation.id,
            participant_id=participant.id
        )
        session.add(membership)
        session.commit()
        
        # Create plaintext message (old style)
        message = Message(
            conversation_id=conversation.id,
            sender_id=participant.id,
            client_message_id="old-msg-1",
            content="Plaintext message",
            is_e2ee=False,
        )
        session.add(message)
        session.commit()
        
        # Verify message can be read
        saved = session.query(Message).filter_by(id=message.id).first()
        assert saved is not None
        assert saved.content == "Plaintext message"
        assert saved.is_e2ee is False
        assert saved.envelope is None
        
        # Verify relationships work
        assert saved.sender.display_name == "Existing User"
        assert saved.conversation.id == conversation.id


if __name__ == "__main__":
    pytest.main([__file__, "-v"])