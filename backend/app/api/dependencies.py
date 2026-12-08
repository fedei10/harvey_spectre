from fastapi import HTTPException, Request


def get_graph(request: Request):
    return request.app.state.graph


def optional_conversation_store(request: Request):
    """The conversation index, or None when no Postgres pool is configured."""
    return getattr(request.app.state, "conversations", None)


def get_conversation_store(request: Request):
    store = optional_conversation_store(request)
    if store is None:
        raise HTTPException(503, "Conversation storage is not configured.")
    return store


def get_feedback_store(request: Request):
    store = getattr(request.app.state, "feedback", None)
    if store is None:
        raise HTTPException(503, "Feedback storage is not configured.")
    return store