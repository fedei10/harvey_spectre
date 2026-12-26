from langgraph.graph import MessagesState


class AgentState(MessagesState):
    """Conversation messages, accumulated across turns."""
    summary: str = None
    model: str | None = None
    # "research" plans the turn first; sent with every turn.
    mode: str | None = None
    # Text of the user's attached document; kept for the whole conversation.
    document: str | None = None
