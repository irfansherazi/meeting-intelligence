"""Composition root: the one place that knows which concrete classes are in use."""

from dataclasses import dataclass

from app.chat.service import ChatService
from app.chat.tools import ChatTools
from app.config import Settings
from app.db import Database
from app.ingest.service import IngestService
from app.llm.base import ChatModel, InsightExtractor
from app.retrieval.embedder import Embedder
from app.retrieval.search import HybridRetriever


@dataclass
class Container:
    settings: Settings
    db: Database
    retriever: HybridRetriever
    ingest: IngestService
    chat: ChatService | None  # None when no model is configured

    @classmethod
    def build(
        cls,
        settings: Settings,
        db: Database,
        embedder: Embedder,
        chat_model: ChatModel | None,
        extractor: InsightExtractor | None,
    ) -> "Container":
        retriever = HybridRetriever(db, embedder, settings.retrieval_candidates, settings.rrf_k)
        ingest = IngestService(db, embedder, extractor, settings.chunk_target_words, settings.chunk_overlap_utterances)
        chat = None
        if chat_model is not None:
            tools = ChatTools(db, retriever, settings.retrieval_top_k)
            chat = ChatService(chat_model, tools, db, settings.max_tool_iterations, settings.max_history_messages)
        return cls(settings, db, retriever, ingest, chat)


def build_production_container(settings: Settings) -> Container:
    from app.retrieval.embedder import FastEmbedEmbedder

    chat_model = extractor = None
    chat_name, extraction_name = settings.resolved_chat_model, settings.resolved_extraction_model
    if settings.provider == "anthropic" and chat_name and extraction_name:
        import anthropic

        from app.llm.anthropic_client import AnthropicChatModel, AnthropicInsightExtractor

        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        chat_model = AnthropicChatModel(client, chat_name, settings.chat_effort, settings.enable_refusal_fallback)
        extractor = AnthropicInsightExtractor(client, extraction_name, settings.extraction_effort)
    elif settings.provider == "openai" and chat_name and extraction_name:
        import openai

        from app.llm.openai_client import OpenAIChatModel, OpenAIInsightExtractor

        openai_client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
        chat_model = OpenAIChatModel(openai_client, chat_name)
        extractor = OpenAIInsightExtractor(openai_client, extraction_name, settings.extraction_effort)

    return Container.build(
        settings,
        Database(settings.database_url),
        FastEmbedEmbedder(settings.embedding_model, settings.embedding_dimensions),
        chat_model,
        extractor,
    )
