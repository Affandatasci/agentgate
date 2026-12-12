"""The one shape every door uses. An adapter turns a channel message into Incoming
and turns the agent's Result back into a channel action."""
from dataclasses import dataclass, field


@dataclass
class Incoming:
    channel: str            # "whatsapp" or "email"
    customer_id: str
    text: str
    message_id: str
    subject: str = ""


@dataclass
class Result:
    replies: list = field(default_factory=list)      # texts sent back to the customer
    tool_calls: list = field(default_factory=list)   # [{"name","args","result"}]
    steps: list = field(default_factory=list)        # short human readable trace lines
    duplicate: bool = False
    error: str = ""
