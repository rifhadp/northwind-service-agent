"""Model gateway: one interface, two providers. Switch at request time."""
import os

MODELS = {
    "gpt-4o": {"provider": "openai", "model": "gpt-4o"},
    "claude-sonnet": {"provider": "anthropic", "model": "claude-sonnet-4-5"},
}
DEFAULT_MODEL = "gpt-4o"


def get_chat_model(name: str, temperature: float = 0.1):
    """Return a LangChain chat model for the chosen provider.

    Both providers expose the same bind_tools/invoke interface, so the agent
    graph is model-agnostic — the only thing that changes is this factory.
    """
    cfg = MODELS.get(name, MODELS[DEFAULT_MODEL])
    if cfg["provider"] == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=cfg["model"], temperature=temperature,
                          api_key=os.environ.get("OPENAI_API_KEY"))
    elif cfg["provider"] == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model=cfg["model"], temperature=temperature,
                             api_key=os.environ.get("ANTHROPIC_API_KEY"))
    raise ValueError(f"Unknown provider for model {name}")
