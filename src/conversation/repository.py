from __future__ import annotations
from abc import ABC, abstractmethod
from copy import deepcopy
from threading import RLock
from src.schemas.conversation import PropertyConversationState


class ConversationStateRepository(ABC):
    @abstractmethod
    def save(self, state: PropertyConversationState) -> None: ...
    @abstractmethod
    def get(self, conversation_id: str, *, session_id: str | None = None) -> PropertyConversationState | None: ...


class InMemoryConversationStateRepository(ConversationStateRepository):
    def __init__(self):
        self._states = {}; self._lock = RLock()
    def save(self, state):
        with self._lock: self._states[state.conversation_id] = deepcopy(state)
    def get(self, conversation_id, *, session_id=None):
        with self._lock: state = self._states.get(conversation_id)
        if state is None or (session_id is not None and state.session_id != session_id): return None
        return deepcopy(state)


class SessionConversationStateRepository(ConversationStateRepository):
    """Repository backed by a stable mapping owned by one Streamlit session."""

    def __init__(self, backing_store):
        self._states = backing_store
        self._lock = RLock()

    def save(self, state):
        with self._lock:
            self._states[state.conversation_id] = state.model_dump(mode="json")

    def get(self, conversation_id, *, session_id=None):
        with self._lock:
            payload = self._states.get(conversation_id)
        if payload is None:
            return None
        state = PropertyConversationState.model_validate(payload)
        if session_id is not None and state.session_id != session_id:
            return None
        return state


DEFAULT_CONVERSATION_REPOSITORY = InMemoryConversationStateRepository()
