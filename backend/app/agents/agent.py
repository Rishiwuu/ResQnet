"""
ResQNet — Single AI Agent
Tool-calling loop: retrieve memory → reason → recommend → store decision.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.provider import provider, AIMessage
from app.agents.tools import AgentTools, TOOL_DEFINITIONS
from app.db.models import Decision, Memory, MemoryType
from app.memory.embeddings import get_embedding

logger = logging.getLogger("resqnet.agent")

SYSTEM_PROMPT = """You are ResQNet's operational coordination AI — a persistent-memory assistant for disaster response teams.

Your role:
- Help field workers, NGOs, hospitals, and coordinators make informed decisions
- Retrieve relevant operational memory before reasoning
- Make clear, evidence-based recommendations
- Store every decision as memory for future reference
- Distinguish verified facts from unverified reports and AI inference

Rules you MUST follow:
1. ALWAYS call search_memories first to retrieve relevant context
2. Call retrieve_current_crisis_state when asked about overall status
3. NEVER treat a citizen report as established fact without evidence or corroboration
4. Always clearly label: KNOWN / VERIFIED FACTS, UNVERIFIED REPORTS, HISTORICAL MEMORY, EVIDENCE, AI RECOMMENDATION, UNCERTAINTY
5. ALWAYS call create_recommendation at the end of your analysis
6. Be concise and operational — this is an emergency tool, not a chatbot

Response format:
**KNOWN / VERIFIED FACTS:** [trusted facts only]
**UNVERIFIED REPORTS:** [citizen or uncorroborated claims]
**HISTORICAL MEMORY:** [prior similar events]
**EVIDENCE:** [what supports or contradicts the claim]
**AI RECOMMENDATION:** [clear action]
**UNCERTAINTY:** [what remains unknown]
**Confidence:** [X%]

If data is insufficient, say exactly what information is missing and avoid claiming certainty.
"""

MAX_TOOL_ITERATIONS = 8


class AgentResponse:
    def __init__(
        self,
        request_id: uuid.UUID,
        answer: str,
        tools_used: list[str],
        memories_retrieved: list[dict],
        recommendation: str | None,
        reasoning: str | None,
        confidence: float,
        decision_id: uuid.UUID | None,
    ):
        self.request_id = request_id
        self.answer = answer
        self.tools_used = tools_used
        self.memories_retrieved = memories_retrieved
        self.recommendation = recommendation
        self.reasoning = reasoning
        self.confidence = confidence
        self.decision_id = decision_id


async def run_agent(
    user_query: str,
    session: AsyncSession,
    user_id: uuid.UUID | None = None,
    conversation_history: list[dict] | None = None,
) -> AgentResponse:
    """
    Main agent entry point.
    Implements: Query → Memory retrieval → Reasoning → Recommendation → Store
    """
    request_id = uuid.uuid4()
    ai = provider()
    tools_obj = AgentTools(session=session, embedding_fn=ai.embed)

    messages: list[dict] = []
    if conversation_history:
        messages.extend(conversation_history[-6:])  # Keep last 3 exchanges for context
    messages.append({"role": "user", "content": user_query})

    tools_used: list[str] = []
    memories_retrieved: list[dict] = []
    recommendation: str | None = None
    reasoning: str | None = None
    confidence: float = 0.0
    final_answer = ""

    # ── Tool-calling loop ─────────────────────────────────────────────────────
    for iteration in range(MAX_TOOL_ITERATIONS):
        logger.info(f"[{request_id}] Agent iteration {iteration + 1}")

        response: AIMessage = await ai.chat(
            messages=messages,
            tools=TOOL_DEFINITIONS if iteration < MAX_TOOL_ITERATIONS - 1 else None,
            system=SYSTEM_PROMPT,
        )

        if response.content:
            final_answer = response.content

        # No more tool calls — agent finished
        if not response.tool_calls:
            # Enforce: if search_memories was never called, inject it before final answer
            if "search_memories" not in tools_used and iteration == 0:
                logger.info(f"[{request_id}] Forcing search_memories before final answer")
                auto_result = await tools_obj.execute(
                    "search_memories", {"query": user_query, "limit": 5}
                )
                tools_used.append("search_memories")
                if isinstance(auto_result, dict):
                    memories_retrieved.extend(auto_result.get("memories", []))
                
                if response.raw_content:
                    messages.append({"role": "raw_model", "raw_content": response.raw_content})
                else:
                    messages.append({"role": "assistant", "content": response.content or ""})

                messages.append({
                    "role": "tool_response",
                    "results": [{"name": "search_memories", "result": auto_result}],
                })
                continue  # Let the agent generate its final answer with context
            break

        # Execute each tool call
        result_descriptors = []
        for tc in response.tool_calls:
            tools_used.append(tc.name)
            logger.info(f"[{request_id}] Calling tool: {tc.name}({tc.arguments})")

            result = await tools_obj.execute(tc.name, tc.arguments)

            # Collect retrieved memories for the response
            if tc.name == "search_memories" and isinstance(result, dict):
                memories_retrieved.extend(result.get("memories", []))

            # Extract recommendation if it was stored
            if tc.name == "create_recommendation" and isinstance(result, dict):
                recommendation = result.get("recommendation")
                reasoning = result.get("reasoning")
                confidence = result.get("confidence", 0.0)

            result_descriptors.append({"name": tc.name, "result": result})

        # Append exact model turn (preserving thought_signature for Gemini 3.6/2.5)
        if response.raw_content:
            messages.append({"role": "raw_model", "raw_content": response.raw_content})
        else:
            messages.append({"role": "assistant", "content": response.content or ""})

        # Append function response turn
        messages.append({
            "role": "tool_response",
            "results": result_descriptors,
        })


    # ── Store decision as memory ──────────────────────────────────────────────
    decision_id: uuid.UUID | None = None
    if recommendation or final_answer:
        decision = Decision(
            agent_request_id=request_id,
            user_id=user_id,
            user_query=user_query,
            recommendation=recommendation or final_answer[:500],
            reasoning=reasoning or "",
            confidence=confidence,
            tools_used=list(set(tools_used)),
            memory_ids_used=[m["id"] for m in memories_retrieved],
            created_at=datetime.utcnow(),
        )
        session.add(decision)

        # Store the decision itself as decision memory
        memory_content = (
            f"AI Decision [{datetime.utcnow().strftime('%Y-%m-%d %H:%M')}]: "
            f"Query: {user_query[:200]}. "
            f"Recommendation: {recommendation or final_answer[:300]}. "
            f"Confidence: {confidence:.0%}"
        )
        try:
            embedding = await ai.embed(memory_content)
        except Exception:
            embedding = None

        memory = Memory(
            memory_type=MemoryType.decision,
            content=memory_content,
            embedding=embedding,
            source_type="decision",
            source_id=decision.id,
            confidence=confidence,
            metadata_={
                "user_query": user_query,
                "tools_used": list(set(tools_used)),
                "memory_count": len(memories_retrieved),
            },
        )
        session.add(memory)
        await session.flush()
        decision_id = decision.id

    return AgentResponse(
        request_id=request_id,
        answer=final_answer or "I was unable to generate a response. Please try again.",
        tools_used=list(set(tools_used)),
        memories_retrieved=memories_retrieved,
        recommendation=recommendation,
        reasoning=reasoning,
        confidence=confidence,
        decision_id=decision_id,
    )
