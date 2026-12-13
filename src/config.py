import os
from pathlib import Path
from getpass import getpass

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

PROVIDERS = {
    "openai": ("OpenAI", "https://api.openai.com/v1", "gpt-4.1-mini"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-2.5-flash"),
    "groq": ("Groq", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "llama.cpp": ("llama.cpp (local)", "", "local-model"),
}


def choose_provider():
    names = list(PROVIDERS)
    print("\nTalent Market Scout | Choose an LLM connection")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {PROVIDERS[name][0]}")
    while True:
        value = input("Provider number or name (q to quit): ").strip().lower()
        if value == "q":
            raise SystemExit(0)
        if value in names:
            return value
        if value in ("1", "2", "3", "4"):
            return names[int(value) - 1]
        print("Choose one of the listed providers.")


def live_model(provider=None):
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    interactive = provider is None
    provider = provider or choose_provider()
    label, url, default = PROVIDERS[provider]
    local = provider == "llama.cpp"
    prefix = "LLAMA_CPP" if local else provider.upper()
    if local:
        port = configured_port = os.getenv("LLAMA_CPP_PORT") or "8080"
        if interactive:
            port = input(f"Local llama-server port [{port}]: ").strip() or port
        if not port.isdecimal() or not 1 <= int(port) <= 65535:
            raise ValueError("Expected a local port from 1 to 65535.")
        url = f"http://127.0.0.1:{port}/v1"
    model = os.getenv(prefix + "_MODEL") or default
    if interactive:
        model = input(f"Model ID [{model}]: ").strip() or model
    key_name = prefix + "_API_KEY"
    key = os.getenv(key_name)
    if local:
        if port != configured_port:
            key = None
        key = key or "local-no-key"
    elif not key and interactive:
        key = getpass(f"{label} API key (this run only): ").strip()
    if not key:
        raise ValueError(f"Set {key_name} in .env.")
    print(f"Using {label} / {model} at {url}")
    return ChatOpenAI(model=model, base_url=url, api_key=key, use_responses_api=False,
                      temperature=0, timeout=120 if local else 45, max_retries=2)
