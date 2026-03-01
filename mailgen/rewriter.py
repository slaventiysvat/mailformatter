from typing import Literal
from .tone import rewrite_rules_with_ask

Rewriter = Literal["rules", "local_model"]

def rewrite(text: str, rewriter: Rewriter = "rules") -> str:
    if rewriter == "rules":
        return rewrite_rules_with_ask(text)

    # placeholder: local_model not enabled
    # You can implement later using a small 1.5B model runner.
    return rewrite_rules_with_ask(text)