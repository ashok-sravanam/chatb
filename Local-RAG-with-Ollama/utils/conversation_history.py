"""
Conversation History Manager for maintaining chat context across sessions.
Stores conversation history per session_id for follow-up questions.
"""

from typing import List, Tuple, Optional
from collections import defaultdict
from datetime import datetime
import threading


class ConversationHistoryManager:
    """Manages conversation history per session."""
    
    def __init__(self, max_messages: int = 10):
        """
        Initialize conversation history manager.
        
        Args:
            max_messages: Maximum number of messages to keep per session (default: 10, i.e., 5 turns)
        """
        self.max_messages = max_messages
        self._history: dict[str, List[Tuple[str, str, datetime]]] = defaultdict(list)
        self._lock = threading.Lock()  # Thread-safe access
    
    def add_message(self, session_id: str, message_type: str, content: str) -> None:
        """
        Add a message to conversation history.
        
        Args:
            session_id: Unique session identifier
            message_type: Either "human" or "ai"
            content: Message content
        """
        if not session_id:
            return
        
        with self._lock:
            messages = self._history[session_id]
            
            # Add new message
            messages.append((message_type.lower(), content, datetime.now()))
            
            # Keep only last N messages
            if len(messages) > self.max_messages:
                self._history[session_id] = messages[-self.max_messages:]
    
    def get_history(self, session_id: str, max_messages: Optional[int] = None) -> List[Tuple[str, str]]:
        """
        Get conversation history for a session.
        
        Args:
            session_id: Unique session identifier
            max_messages: Optional override for max messages (defaults to instance max)
        
        Returns:
            List of (message_type, content) tuples
        """
        if not session_id:
            return []
        
        with self._lock:
            messages = self._history.get(session_id, [])
            
            # Return last N messages if limit specified
            limit = max_messages if max_messages is not None else self.max_messages
            if len(messages) > limit:
                messages = messages[-limit:]
            
            # Return only message_type and content (without timestamp)
            return [(msg_type, content) for msg_type, content, _ in messages]
    
    def format_history_for_prompt(self, session_id: str, max_messages: Optional[int] = None) -> str:
        """
        Format conversation history as a string for inclusion in prompts.
        
        Args:
            session_id: Unique session identifier
            max_messages: Optional override for max messages
        
        Returns:
            Formatted history string or "No previous conversation." if empty
        """
        messages = self.get_history(session_id, max_messages)
        
        if not messages:
            return "No previous conversation."
        
        # Format as "Human: ...\nAI: ..." pairs
        formatted_parts = []
        for msg_type, content in messages:
            role = "Human" if msg_type == "human" else "AI"
            formatted_parts.append(f"{role}: {content}")
        
        return "\n".join(formatted_parts)
    
    def clear_history(self, session_id: str) -> None:
        """
        Clear conversation history for a session.
        
        Args:
            session_id: Unique session identifier
        """
        if not session_id:
            return
        
        with self._lock:
            if session_id in self._history:
                del self._history[session_id]
    
    def get_session_count(self) -> int:
        """Get total number of active sessions."""
        with self._lock:
            return len(self._history)
    
    def cleanup_old_sessions(self, max_age_hours: int = 24) -> int:
        """
        Remove old sessions that haven't been used recently.
        
        Args:
            max_age_hours: Maximum age in hours before session is considered old
        
        Returns:
            Number of sessions cleaned up
        """
        from datetime import timedelta
        
        cutoff = datetime.now() - timedelta(hours=max_age_hours)
        removed = 0
        
        with self._lock:
            sessions_to_remove = []
            for session_id, messages in self._history.items():
                if messages:
                    # Check timestamp of last message
                    last_message_time = messages[-1][2]
                    if last_message_time < cutoff:
                        sessions_to_remove.append(session_id)
            
            for session_id in sessions_to_remove:
                del self._history[session_id]
                removed += 1
        
        return removed


# Singleton instance
_history_manager_instance = None


def get_conversation_history_manager(max_messages: int = 10) -> ConversationHistoryManager:
    """
    Get or create singleton conversation history manager instance.
    
    Args:
        max_messages: Maximum messages per session (only used on first call)
    
    Returns:
        ConversationHistoryManager instance
    """
    global _history_manager_instance
    
    if _history_manager_instance is None:
        _history_manager_instance = ConversationHistoryManager(max_messages=max_messages)
    
    return _history_manager_instance

