"""LLM configuration service for QueryMind."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

DEFAULT_GEMINI_MODEL = 'gemini-3.5-flash-lite'


def get_llm(temperature: float = 0.0) -> ChatGoogleGenerativeAI:
    """Return a configured ChatGoogleGenerativeAI instance."""
    api_key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not api_key:
        raise RuntimeError('GEMINI_API_KEY environment variable is not set.')
    model_name = os.environ.get('GEMINI_MODEL', DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    return ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        temperature=temperature,
    )
