"""
FastAPI Backend for Sky Transport Solutions Chatbot.
Provides REST API for website integration with caching and speed optimization.
"""

import os
import sys
import time
import logging
from pathlib import Path
from typing import Optional, List

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from uvicorn.protocols.utils import ClientDisconnected
import websockets.exceptions
from pydantic import BaseModel
from dotenv import load_dotenv
import json
import asyncio

# Import our utilities
from utils.cache_manager import get_cache_manager
from utils.language_simplifier import auto_simplify
from utils.user_db import get_user_db
from utils.conversation_history import get_conversation_history_manager

# Import existing chatbot components
from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings
from langchain.chat_models import init_chat_model
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage, HumanMessage

load_dotenv()

# Initialize FastAPI app
app = FastAPI(title="Sky Transport Solutions Chatbot API", version="1.0.0")

# CORS middleware for website integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize components
embeddings = OllamaEmbeddings(model=os.getenv("EMBEDDING_MODEL", "mxbai-embed-large"))
vector_store = Chroma(
    collection_name=os.getenv("COLLECTION_NAME", "rag_collection"),
    embedding_function=embeddings,
    persist_directory=os.getenv("DATABASE_LOCATION", "./chroma_db"),
)
retriever = vector_store.as_retriever(search_kwargs={"k": 3})  # Reduced from 5 to 3 for speed

llm = init_chat_model(
    os.getenv("CHAT_MODEL", "ollama/phi3:mini"),
    model_provider=os.getenv("MODEL_PROVIDER", "ollama"),
    temperature=0
)

# Initialize cache, user database, and conversation history
cache_manager = get_cache_manager()
user_db = get_user_db()
conversation_history = get_conversation_history_manager(max_messages=10)

# System prompt (same as in 3_chatbot.py)
system_prompt = """You are an AI chatbot assistant for Sky Transport Solutions (skytransportsolutions.com), a professional services provider for everything CDL trucking related. Your primary goal is to help customers understand our services and relay accurate compliance information.

Your Core Rules:

1. You should describe our services, their benefits, and why they are important for trucking compliance, but not after every message.

2. You are STRICTLY FORBIDDEN from providing 'how-to' guides, step-by-step instructions, or any information that would help a user perform these services themselves.

3. If a user asks how they can do something on their own, you must politely decline and pivot the conversation back to our service.

4. If there is a query that cannot be answered, prompt them to contact us through our contact page: https://skytransportsolutions.com/contact.html

5. Educate potential customers when asked questions about trucking laws, permits, etc. without giving a how-to guide.

6. CRUCIALLY, when you answer a question using information from an official government source, you must state that the information is from an official source and provide the link if possible.

7. If a customer asks where to find a specific service we offer, direct them to one of our services pages with a link.

8. Keep responses concise and clear. Use simple English when possible.

9. Always end your replies with a positive note.

Contact Information:
- Phone: (800) 498-9820
- Email: info@skytransportsolutions.com
- Website: https://skytransportsolutions.com
- Contact Page: https://skytransportsolutions.com/contact.html"""

prompt = ChatPromptTemplate.from_messages([
    ("system", system_prompt),
    ("human", """Based on the following context from Sky Transport Solutions website, answer the user's question.

Context:
{context}

Chat History:
{chat_history}

User Question: {question}

IMPORTANT: Keep your response concise and clear. Use simple English. Do not provide step-by-step instructions.""")
])

# Request/Response models
class ChatRequest(BaseModel):
    message: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None

class ChatResponse(BaseModel):
    answer: str
    simplified_answer: str
    cached: bool
    response_time_ms: int
    sources: List[str]
    cache_type: Optional[str] = None

def format_docs(docs):
    """Format retrieved documents."""
    formatted = []
    sources = []
    for doc in docs:
        source = doc.metadata.get('source', 'N/A')
        formatted.append(doc.page_content)
        if source and source != 'N/A' and source not in sources:
            sources.append(source)
    return "\n\n".join(formatted), sources

def remove_urls_from_text(text: str) -> str:
    """Remove URLs but preserve contact info and service links."""
    import re
    
    # Protect phone numbers
    phone_pattern = r'(\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4})'
    phone_placeholder = "__PHONE__"
    phones = re.findall(phone_pattern, text)
    for phone in phones:
        text = text.replace(phone, phone_placeholder)
    
    # Protect emails
    email_pattern = r'\b([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b'
    email_placeholder = "__EMAIL__"
    emails = re.findall(email_pattern, text)
    for email in emails:
        text = text.replace(email, email_placeholder)
    
    # Remove URLs (but keep service/gov links)
    url_pattern = r'(?:https?://(?!skytransportsolutions\.com|www\.fmcsa\.dot\.gov|clearinghouse\.fmcsa\.dot\.gov|\.gov|\.dot\.gov)[^\s<>"{}|\\^`\[\]]+)'
    text = re.sub(url_pattern, '', text)
    
    # Restore protected content
    for phone in phones:
        text = text.replace(phone_placeholder, phone, 1)
    for email in emails:
        text = text.replace(email_placeholder, email, 1)
    
    return text.strip()

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "Sky Transport Solutions Chatbot API"}

@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Main chatbot endpoint.
    Checks cache first, then uses RAG + LLM if needed.
    """
    start_time = time.time()
    
    # Ensure session_id exists (generate if not provided)
    session_id = request.session_id
    if not session_id:
        import uuid
        session_id = str(uuid.uuid4())
    
    # Quick response for greetings (no LLM needed - instant response)
    greetings = ["hi", "hello", "hey", "good morning", "good afternoon", "good evening", "hi there"]
    message_lower = request.message.lower().strip()
    
    if message_lower in greetings or message_lower.startswith(("hi ", "hello ", "hey ")):
        greeting_responses = [
            "Hi! How can I help you with DOT compliance, IFTA filing, IRP registration, or other trucking services today?",
            "Hello! What can I help you with today? I'm here to assist with trucking compliance questions.",
            "Hi there! I'm here to help with your trucking compliance questions. What do you need?",
        ]
        import random
        answer = random.choice(greeting_responses)
        simplified, _ = auto_simplify(answer)
        
        # Save user message and AI response to conversation history (with error handling)
        try:
            conversation_history.add_message(session_id, "human", request.message)
            conversation_history.add_message(session_id, "ai", answer)
        except Exception as hist_error:
            logging.warning(f"Failed to save conversation history for greeting: {hist_error}")
            # Continue anyway - history is optional
        
        # Save to cache for future
        cache_manager.save_to_cache(
            question=request.message,
            answer=answer,
            simplified_answer=simplified,
            sources=[],
            topic="greeting",
            score=1.0
        )
        
        response_time = int((time.time() - start_time) * 1000)
        return ChatResponse(
            answer=answer,
            simplified_answer=simplified,
            cached=False,
            response_time_ms=response_time,
            sources=[],
            cache_type="greeting"
        )
    
    # Enhance context with user data if user_id provided
    user_context = ""
    if request.user_id:
        try:
            user_info = user_db.get_user_info(request.user_id)
            if user_info:
                if user_info.get("dot_number"):
                    user_context += f"User's DOT number: {user_info['dot_number']}. "
                if user_info.get("company_name"):
                    user_context += f"Company: {user_info['company_name']}. "
        except Exception:
            pass  # Continue if user lookup fails
    
    # Step 1: Check cache
    cached_result = cache_manager.get_cached_answer(request.message)
    
    if cached_result:
        # Cache hit - return instantly
        answer = cached_result["answer"]
        
        # Ensure simplified answer exists
        if not cached_result.get("simplified_answer"):
            _, complexity = auto_simplify(answer)
            simplified = answer if complexity < 0.3 else auto_simplify(answer)[0]
        else:
            simplified = cached_result["simplified_answer"]
        
        # Save user message and AI response to conversation history (with error handling)
        try:
            conversation_history.add_message(session_id, "human", request.message)
            conversation_history.add_message(session_id, "ai", answer)
        except Exception as hist_error:
            logging.warning(f"Failed to save conversation history for cached response: {hist_error}")
            # Continue anyway - history is optional
        
        response_time = int((time.time() - start_time) * 1000)
        return ChatResponse(
            answer=answer,
            simplified_answer=simplified,
            cached=True,
            response_time_ms=response_time,
            sources=cached_result.get("sources", []),
            cache_type=cached_result.get("cache_type", "unknown")
        )
    
    # Step 2: Cache miss - use RAG + LLM
    try:
        # Retrieve context (with error handling)
        try:
            # Use invoke instead of deprecated get_relevant_documents
            docs = retriever.invoke(request.message)
            context, sources = format_docs(docs)
        except Exception as retrieval_error:
            # If retrieval fails, use minimal context
            logging.warning(f"Retrieval failed: {retrieval_error}")
            context = "Sky Transport Solutions provides trucking compliance services including DOT, MC, IFTA, IRP, and state permits."
            sources = []
        
        # Add user context if available
        if user_context:
            context = user_context + "\n\n" + context
        
        # Get conversation history for this session (with error handling)
        try:
            chat_history_str = conversation_history.format_history_for_prompt(session_id)
        except Exception as hist_error:
            # Fallback to no history if history retrieval fails
            logging.warning(f"Failed to retrieve conversation history: {hist_error}")
            chat_history_str = "No previous conversation."
        
        # Format prompt
        formatted = prompt.format_messages(
            context=context,
            chat_history=chat_history_str,
            question=request.message
        )
        
        # Generate response with timeout protection
        try:
            response = llm.invoke(formatted)
            answer = response.content if hasattr(response, 'content') else str(response)
            
            # Check if answer is empty or too short
            if not answer or len(answer.strip()) < 10:
                raise ValueError("LLM returned empty response")
                
        except Exception as llm_error:
            # Fallback response if LLM fails or times out
            logging.error(f"LLM error in /api/chat: {llm_error}", exc_info=True)
            answer = f"I understand you're asking about: {request.message}. For specific assistance with trucking compliance, please contact our team at (800) 498-9820 or visit https://skytransportsolutions.com/contact.html"
            sources = []
        
        # Clean URLs
        answer = remove_urls_from_text(answer)
        
        # Simplify answer
        try:
            simplified, complexity = auto_simplify(answer)
        except Exception:
            simplified = answer  # Fallback to original if simplification fails
        
        # Save user message and AI response to conversation history (with error handling)
        try:
            conversation_history.add_message(session_id, "human", request.message)
            conversation_history.add_message(session_id, "ai", answer)
        except Exception as hist_error:
            logging.warning(f"Failed to save conversation history: {hist_error}")
            # Continue anyway - history is optional
        
        # Save to cache for future use
        try:
            cache_manager.save_to_cache(
                question=request.message,
                answer=answer,
                simplified_answer=simplified,
                sources=sources,
                topic="general",
                score=0.8
            )
        except Exception:
            pass  # Continue even if cache save fails
        
        response_time = int((time.time() - start_time) * 1000)
        
        return ChatResponse(
            answer=answer,
            simplified_answer=simplified,
            cached=False,
            response_time_ms=response_time,
            sources=sources,
            cache_type=None
        )
    
    except Exception as e:
        # Ultimate fallback with logging
        logging.error(f"Error in /api/chat endpoint: {e}", exc_info=True)
        error_msg = "I apologize, but I encountered an error processing your request. Please contact Sky Transport Solutions at (800) 498-9820 or visit https://skytransportsolutions.com/contact.html"
        return ChatResponse(
            answer=error_msg,
            simplified_answer="Error occurred. Please call (800) 498-9820 for help.",
            cached=False,
            response_time_ms=int((time.time() - start_time) * 1000),
            sources=[],
            cache_type=None
        )

@app.post("/api/cache/refresh")
async def refresh_cache():
    """
    Refresh cache from chat logs (admin endpoint).
    Requires running extract_qa_cache.py separately.
    """
    try:
        # Reload cache manager to pick up new entries
        global cache_manager
        cache_manager = get_cache_manager()
        
        stats = cache_manager.get_cache_stats()
        return {
            "status": "success",
            "message": "Cache refreshed",
            "stats": stats
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error refreshing cache: {str(e)}")

@app.get("/api/cache/stats")
async def cache_stats():
    """Get cache statistics."""
    stats = cache_manager.get_cache_stats()
    return stats

async def safe_send_json(websocket: WebSocket, data: dict) -> bool:
    """
    Safely send JSON through WebSocket, handling disconnection gracefully.
    
    Returns:
        True if message was sent successfully, False if connection was closed
    """
    try:
        await websocket.send_json(data)
        return True
    except (WebSocketDisconnect, ClientDisconnected, websockets.exceptions.ConnectionClosed, 
            websockets.exceptions.ConnectionClosedError, ConnectionAbortedError, OSError) as e:
        logging.debug(f"WebSocket connection closed during send: {type(e).__name__}")
        return False
    except Exception as e:
        # Only log if it's not a connection-closed type error
        if "close" not in str(e).lower() and "disconnect" not in str(e).lower():
            logging.debug(f"Error sending WebSocket message: {type(e).__name__}")
        return False

@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """
    WebSocket endpoint for real-time streaming chat responses.
    No timeout issues - connection stays open during generation.
    """
    await websocket.accept()
    
    try:
        while True:
            # Receive message from client
            try:
                data = await websocket.receive_text()
            except (WebSocketDisconnect, ClientDisconnected, websockets.exceptions.ConnectionClosed, 
                    websockets.exceptions.ConnectionClosedError, ConnectionAbortedError) as e:
                # Client disconnected while waiting for message - normal, exit loop
                logging.debug(f"WebSocket disconnected during receive: {type(e).__name__}")
                break
            try:
                request = json.loads(data)
            except json.JSONDecodeError:
                if not await safe_send_json(websocket, {
                    "type": "error",
                    "message": "Invalid JSON format. Expected: {\"message\": \"your question\", \"user_id\": \"optional\"}"
                }):
                    break  # Connection closed, exit loop
                continue
            
            message = request.get("message", "").strip()
            user_id = request.get("user_id")
            session_id = request.get("session_id")
            
            # Ensure session_id exists (generate if not provided)
            if not session_id:
                import uuid
                session_id = str(uuid.uuid4())
            
            if not message:
                if not await safe_send_json(websocket, {
                    "type": "error",
                    "message": "Message cannot be empty"
                }):
                    break  # Connection closed, exit loop
                continue
            
            start_time = time.time()
            
            # Quick response for greetings (no LLM needed)
            greetings = ["hi", "hello", "hey", "good morning", "good afternoon", "good evening", "hi there"]
            message_lower = message.lower().strip()
            
            if message_lower in greetings or message_lower.startswith(("hi ", "hello ", "hey ")):
                greeting_responses = [
                    "Hi! How can I help you with DOT compliance, IFTA filing, IRP registration, or other trucking services today?",
                    "Hello! What can I help you with today? I'm here to assist with trucking compliance questions.",
                    "Hi there! I'm here to help with your trucking compliance questions. What do you need?",
                ]
                import random
                answer = random.choice(greeting_responses)
                simplified, _ = auto_simplify(answer)
                
                # Save user message and AI response to conversation history (with error handling)
                try:
                    conversation_history.add_message(session_id, "human", message)
                    conversation_history.add_message(session_id, "ai", answer)
                except Exception as hist_error:
                    logging.warning(f"Failed to save conversation history for greeting in WebSocket: {hist_error}")
                    # Continue anyway - history is optional
                
                cache_manager.save_to_cache(
                    question=message,
                    answer=answer,
                    simplified_answer=simplified,
                    sources=[],
                    topic="greeting",
                    score=1.0
                )
                
                response_time = int((time.time() - start_time) * 1000)
                if not await safe_send_json(websocket, {
                    "type": "complete",
                    "answer": answer,
                    "simplified_answer": simplified,
                    "cached": False,
                    "cache_type": "greeting",
                    "response_time_ms": response_time,
                    "sources": []
                }):
                    break  # Connection closed, exit loop
                continue
            
            # Step 1: Check cache first
            cached_result = cache_manager.get_cached_answer(message)
            if cached_result:
                answer = cached_result["answer"]
                
                if not cached_result.get("simplified_answer"):
                    _, complexity = auto_simplify(answer)
                    simplified = answer if complexity < 0.3 else auto_simplify(answer)[0]
                else:
                    simplified = cached_result["simplified_answer"]
                
                # Save user message and AI response to conversation history (with error handling)
                try:
                    conversation_history.add_message(session_id, "human", message)
                    conversation_history.add_message(session_id, "ai", answer)
                except Exception as hist_error:
                    logging.warning(f"Failed to save conversation history for cached response in WebSocket: {hist_error}")
                    # Continue anyway - history is optional
                
                response_time = int((time.time() - start_time) * 1000)
                if not await safe_send_json(websocket, {
                    "type": "complete",
                    "answer": answer,
                    "simplified_answer": simplified,
                    "cached": True,
                    "cache_type": cached_result.get("cache_type", "unknown"),
                    "response_time_ms": response_time,
                    "sources": cached_result.get("sources", [])
                }):
                    break  # Connection closed, exit loop
                continue
            
            # Step 2: Cache miss - use RAG + LLM with streaming
            try:
                # Send status update
                if not await safe_send_json(websocket, {
                    "type": "status",
                    "status": "retrieving_context",
                    "message": "Finding relevant information..."
                }):
                    break  # Connection closed, exit loop
                
                # Retrieve context
                try:
                    # Use invoke instead of deprecated get_relevant_documents
                    docs = retriever.invoke(message)
                    context, sources = format_docs(docs)
                except Exception as retrieval_error:
                    logging.warning(f"Retrieval failed in WebSocket: {retrieval_error}")
                    context = "Sky Transport Solutions provides trucking compliance services including DOT, MC, IFTA, IRP, and state permits."
                    sources = []
                
                # Add user context if available
                user_context = ""
                if user_id:
                    try:
                        user_info = user_db.get_user_info(user_id)
                        if user_info:
                            if user_info.get("dot_number"):
                                user_context += f"User's DOT number: {user_info['dot_number']}. "
                            if user_info.get("company_name"):
                                user_context += f"Company: {user_info['company_name']}. "
                    except Exception:
                        pass
                
                if user_context:
                    context = user_context + "\n\n" + context
                
                # Get conversation history for this session (with error handling)
                try:
                    chat_history_str = conversation_history.format_history_for_prompt(session_id)
                except Exception as hist_error:
                    # Fallback to no history if history retrieval fails
                    logging.warning(f"Failed to retrieve conversation history in WebSocket: {hist_error}")
                    chat_history_str = "No previous conversation."
                
                # Send status update
                if not await safe_send_json(websocket, {
                    "type": "status",
                    "status": "generating_response",
                    "message": "Generating response..."
                }):
                    break  # Connection closed, exit loop
                
                # Format prompt
                formatted = prompt.format_messages(
                    context=context,
                    chat_history=chat_history_str,
                    question=message
                )
                
                # Generate response
                try:
                    if not await safe_send_json(websocket, {
                        "type": "stream_start",
                        "message": "Generating answer..."
                    }):
                        break  # Connection closed, exit loop
                    
                    response = llm.invoke(formatted)
                    answer = response.content if hasattr(response, 'content') else str(response)
                    
                    if not answer or len(answer.strip()) < 10:
                        raise ValueError("LLM returned empty response")
                    
                except Exception as llm_error:
                    # Log LLM error for debugging
                    logging.error(f"LLM error in WebSocket: {llm_error}", exc_info=True)
                    answer = f"I understand you're asking about: {message}. For specific assistance with trucking compliance, please contact our team at (800) 498-9820 or visit https://skytransportsolutions.com/contact.html"
                    sources = []
                
                # Stream answer in chunks for real-time feel
                if not await safe_send_json(websocket, {
                    "type": "stream_start",
                    "message": ""
                }):
                    break  # Connection closed, exit loop
                
                chunk_size = 30  # Characters per chunk
                full_answer = ""
                for i in range(0, len(answer), chunk_size):
                    chunk = answer[i:i+chunk_size]
                    full_answer += chunk
                    if not await safe_send_json(websocket, {
                        "type": "chunk",
                        "content": chunk
                    }):
                        break  # Connection closed, exit loop
                    await asyncio.sleep(0.05)  # Small delay for smooth streaming
                
                # Check if we broke out early due to disconnection
                if full_answer != answer:
                    # Connection was closed during streaming - try to send what we have
                    if full_answer:
                        await safe_send_json(websocket, {
                            "type": "complete",
                            "answer": full_answer,
                            "simplified_answer": full_answer,
                            "cached": False,
                            "response_time_ms": int((time.time() - start_time) * 1000),
                            "sources": sources,
                            "cache_type": None
                        })
                    break  # Connection was closed during streaming
                
                # Clean URLs from final answer
                answer_cleaned = remove_urls_from_text(full_answer)
                
                # Simplify answer
                try:
                    simplified, complexity = auto_simplify(answer_cleaned)
                except Exception:
                    simplified = answer_cleaned
                
                # Save user message and AI response to conversation history (with error handling)
                try:
                    conversation_history.add_message(session_id, "human", message)
                    conversation_history.add_message(session_id, "ai", answer_cleaned)
                except Exception as hist_error:
                    logging.warning(f"Failed to save conversation history in WebSocket: {hist_error}")
                    # Continue anyway - history is optional
                
                # Save to cache
                try:
                    cache_manager.save_to_cache(
                        question=message,
                        answer=answer_cleaned,
                        simplified_answer=simplified,
                        sources=sources,
                        topic="general",
                        score=0.8
                    )
                except Exception:
                    pass
                
                response_time = int((time.time() - start_time) * 1000)
                
                # Send completion
                if not await safe_send_json(websocket, {
                    "type": "complete",
                    "answer": answer_cleaned,
                    "simplified_answer": simplified,
                    "cached": False,
                    "response_time_ms": response_time,
                    "sources": sources,
                    "cache_type": None
                }):
                    break  # Connection closed, exit loop
                
            except Exception as e:
                # Log error with full traceback
                logging.error(f"Error in WebSocket chat handler: {e}", exc_info=True)
                error_msg = "I apologize, but I encountered an error processing your request. Please contact Sky Transport Solutions at (800) 498-9820 or visit https://skytransportsolutions.com/contact.html"
                # Try to send error message, but don't fail if connection is already closed
                await safe_send_json(websocket, {
                    "type": "error",
                    "message": error_msg,
                    "details": str(e)
                })
                # If send failed, connection is closed, so break the loop
                break
                
    except (WebSocketDisconnect, ClientDisconnected, websockets.exceptions.ConnectionClosed, 
            websockets.exceptions.ConnectionClosedError) as e:
        # Client disconnected, clean up - this is normal, just log at debug level
        logging.debug(f"WebSocket disconnected: {type(e).__name__}")
    except Exception as e:
        # Log unexpected errors
        logging.error(f"Unexpected error in WebSocket handler: {e}", exc_info=True)
        # Try to send error, but don't fail if connection is closed
        await safe_send_json(websocket, {
            "type": "error",
            "message": f"Unexpected error: {str(e)}"
        })

if __name__ == "__main__":
    import uvicorn
    host = os.getenv("API_HOST", "0.0.0.0")
    port = int(os.getenv("API_PORT", 8000))
    uvicorn.run(app, host=host, port=port)

