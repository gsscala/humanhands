"""What can go wrong for an agent, and how to tell."""


class Problem(Exception):
    """Something to tell the agent."""


def is_about_leaving(error: Exception) -> bool:
    """Whether something failed because the page changed meanwhile."""
    message = str(error)
    signs = ("context was destroyed", "Cannot find context", "was detached")
    return any(sign in message for sign in signs)
