"""
Streamlit Frontend for Sky Transport Solutions Chatbot.
Calls FastAPI backend instead of direct LLM for faster, cached responses.
"""

import os
import streamlit as st
import requests
import websockets
import json
import asyncio
import time
from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage

load_dotenv()

# API Configuration
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
API_ENABLED = os.getenv("USE_API", "true").lower() == "true"

def make_contact_info_clickable(text):
    """Convert phone numbers and email addresses to clickable links in markdown format."""
    import re
    
    # Pattern to match phone numbers
    phone_pattern = r'(\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4})'
    def format_phone(match):
        phone = match.group(1)
        phone_clean = re.sub(r'[^\d]', '', phone)
        if len(phone_clean) == 10:
            phone_clean = '1' + phone_clean
        return f'[{phone}](tel:+{phone_clean})'
    
    text = re.sub(phone_pattern, format_phone, text)
    
    # Pattern to match email addresses
    email_pattern = r'\b([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b'
    def format_email(match):
        email = match.group(1)
        return f'[{email}](mailto:{email})'
    
    # Only replace emails not already in markdown links
    def replace_email_safe(match):
        email = match.group(1)
        start_pos = match.start()
        if start_pos > 0:
            lookback_start = max(0, start_pos - 100)
            lookback_text = text[lookback_start:start_pos]
            if '](mailto:' in lookback_text:
                return match.group(0)
        return format_email(match)
    
    text = re.sub(email_pattern, replace_email_safe, text)
    return text

async def call_websocket_chat(message: str, user_id: str = None, session_id: str = None, placeholder=None):
    """
    Call WebSocket chat endpoint for real-time streaming.
    
    Args:
        message: User's question
        user_id: Optional user ID for personalization
        session_id: Optional session ID
        placeholder: Streamlit placeholder for updating UI
    
    Returns:
        Dict with answer, simplified_answer, cached, response_time_ms, sources
    """
    # Convert HTTP URL to WebSocket URL
    ws_url = API_BASE_URL.replace("http://", "ws://").replace("https://", "wss://") + "/ws/chat"
    
    try:
        async with websockets.connect(ws_url) as websocket:
            # Send message
            await websocket.send(json.dumps({
                "message": message,
                "user_id": user_id,
                "session_id": session_id
            }))
            
            accumulated_answer = ""
            accumulated_simplified = ""
            status_message = ""
            final_response = {}
            start_wait_time = time.time()
            max_wait_time = 300  # 5 minutes max wait time
            
            # Receive messages in real-time
            while True:
                # Check timeout
                if time.time() - start_wait_time > max_wait_time:
                    return {
                        "answer": "Request timed out. Please try again or contact Sky Transport Solutions at (800) 498-9820.",
                        "simplified_answer": "Timeout. Please try again.",
                        "cached": False,
                        "response_time_ms": 0,
                        "sources": [],
                        "cache_type": None
                    }
                
                try:
                    # Add timeout to receive (60 seconds per message)
                    try:
                        raw_message = await asyncio.wait_for(websocket.recv(), timeout=60.0)
                    except asyncio.TimeoutError:
                        # If we have accumulated answer, return it
                        if accumulated_answer:
                            return {
                                "answer": accumulated_answer,
                                "simplified_answer": accumulated_simplified,
                                "cached": False,
                                "response_time_ms": 0,
                                "sources": [],
                                "cache_type": None
                            }
                        return {
                            "answer": "Connection timeout. Please try again or contact Sky Transport Solutions at (800) 498-9820.",
                            "simplified_answer": "Timeout. Please try again.",
                            "cached": False,
                            "response_time_ms": 0,
                            "sources": [],
                            "cache_type": None
                        }
                except websockets.exceptions.ConnectionClosed:
                    # If we have accumulated answer, return it
                    if accumulated_answer:
                        return {
                            "answer": accumulated_answer,
                            "simplified_answer": accumulated_simplified,
                            "cached": False,
                            "response_time_ms": 0,
                            "sources": [],
                            "cache_type": None
                        }
                    break
                except Exception as recv_error:
                    # If connection error but we have partial answer, return it
                    if accumulated_answer:
                        return {
                            "answer": accumulated_answer,
                            "simplified_answer": accumulated_simplified,
                            "cached": False,
                            "response_time_ms": 0,
                            "sources": [],
                            "cache_type": None
                        }
                    return {
                        "answer": f"Connection error: {str(recv_error)}. Please try again or contact Sky Transport Solutions at (800) 498-9820.",
                        "simplified_answer": "Connection error. Try again.",
                        "cached": False,
                        "response_time_ms": 0,
                        "sources": [],
                        "cache_type": None
                    }
                try:
                    data = json.loads(raw_message)
                    msg_type = data.get("type")
                    
                    if msg_type == "status":
                        # Update status message
                        status_message = data.get("message", "")
                        if placeholder:
                            placeholder.info(f"⏳ {status_message}")
                    
                    elif msg_type == "stream_start":
                        # Start streaming
                        if placeholder:
                            placeholder.empty()
                    
                    elif msg_type == "chunk":
                        # Stream chunk of answer
                        chunk = data.get("content", "")
                        accumulated_answer += chunk
                        accumulated_simplified += chunk
                        if placeholder:
                            # Display streaming text with cursor
                            placeholder.markdown(accumulated_answer + "▌")
                    
                    elif msg_type == "complete":
                        # Final response received
                        final_response = {
                            "answer": data.get("answer", accumulated_answer),
                            "simplified_answer": data.get("simplified_answer", accumulated_simplified),
                            "cached": data.get("cached", False),
                            "response_time_ms": data.get("response_time_ms", 0),
                            "sources": data.get("sources", []),
                            "cache_type": data.get("cache_type")
                        }
                        break
                    
                    elif msg_type == "error":
                        return {
                            "answer": data.get("message", "An error occurred."),
                            "simplified_answer": data.get("message", "Error occurred."),
                            "cached": False,
                            "response_time_ms": 0,
                            "sources": [],
                            "cache_type": None
                        }
                
                except json.JSONDecodeError:
                    continue
                except Exception as e:
                    return {
                        "answer": f"Error processing response: {str(e)}",
                        "simplified_answer": "Error occurred.",
                        "cached": False,
                        "response_time_ms": 0,
                        "sources": [],
                        "cache_type": None
                    }
            
            return final_response if final_response else {
                "answer": accumulated_answer if accumulated_answer else "No response received. Please try again or contact Sky Transport Solutions at (800) 498-9820.",
                "simplified_answer": accumulated_simplified if accumulated_simplified else "No response. Try again.",
                "cached": False,
                "response_time_ms": 0,
                "sources": [],
                "cache_type": None
            }
    
    except websockets.exceptions.ConnectionClosed:
        return {
            "answer": "Connection closed. Please try again or contact Sky Transport Solutions at (800) 498-9820.",
            "simplified_answer": "Connection closed. Try again or call (800) 498-9820.",
            "cached": False,
            "response_time_ms": 0,
            "sources": [],
            "cache_type": None
        }
    except Exception as e:
        return {
            "answer": f"Cannot connect to WebSocket: {str(e)}. Please make sure the API server is running.",
            "simplified_answer": "Connection error. Check if server is running.",
            "cached": False,
            "response_time_ms": 0,
            "sources": [],
            "cache_type": None
        }

def call_rest_api(message: str, user_id: str = None, session_id: str = None):
    """
    Call REST API chat endpoint (more reliable than WebSocket).
    
    Args:
        message: User's question
        user_id: Optional user ID for personalization
        session_id: Optional session ID
    
    Returns:
        Dict with answer, simplified_answer, cached, response_time_ms, sources
    """
    try:
        response = requests.post(
            f"{API_BASE_URL}/api/chat",
            json={
                "message": message,
                "user_id": user_id,
                "session_id": session_id
            },
            timeout=300  # 5 minutes timeout
        )
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        return {
            "answer": "Request timed out. Please try again or contact Sky Transport Solutions at (800) 498-9820.",
            "simplified_answer": "Timeout. Please try again.",
            "cached": False,
            "response_time_ms": 300000,
            "sources": [],
            "cache_type": None
        }
    except requests.exceptions.ConnectionError:
        return {
            "answer": "Cannot connect to the API. Please make sure the API server is running.",
            "simplified_answer": "API not connected. Check if server is running.",
            "cached": False,
            "response_time_ms": 0,
            "sources": [],
            "cache_type": None
        }
    except requests.exceptions.RequestException as e:
        return {
            "answer": f"API Error: {str(e)}. Please contact Sky Transport Solutions at (800) 498-9820.",
            "simplified_answer": "Error occurred. Call (800) 498-9820.",
            "cached": False,
            "response_time_ms": 0,
            "sources": [],
            "cache_type": None
        }

def call_chat_api_sync(message: str, user_id: str = None, session_id: str = None, placeholder=None, use_websocket: bool = False):
    """
    Call chat API - tries WebSocket first, falls back to REST API if it fails.
    
    Args:
        message: User's question
        user_id: Optional user ID for personalization
        session_id: Optional session ID
        placeholder: Streamlit placeholder for updating UI
        use_websocket: Whether to prefer WebSocket (default: False, uses REST API)
    """
    # Use REST API by default (more reliable)
    if not use_websocket:
        return call_rest_api(message, user_id, session_id)
    
    # Try WebSocket first, fallback to REST if it fails
    try:
        # Run async function in event loop
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(call_websocket_chat(message, user_id, session_id, placeholder))
            # Check if we got a valid response
            if result and result.get("answer") and result.get("answer") != "No response received. Please try again or contact Sky Transport Solutions at (800) 498-9820.":
                loop.close()
                return result
            # If WebSocket gave no response, fall back to REST
        except Exception:
            pass  # Will fall through to REST API
        finally:
            loop.close()
    except Exception:
        pass  # Will fall through to REST API
    
    # Fallback to REST API
    if placeholder:
        placeholder.info("🔄 Using REST API...")
    return call_rest_api(message, user_id, session_id)

# Streamlit app configuration
st.set_page_config(page_title="Sky Transport Solutions ", page_icon="🚛")
st.title("🚛 Sky Transport Solutions ")
st.markdown("Ask me anything about our trucking compliance services, DOT regulations, IFTA, IRP, and more!")

# Sidebar for settings
with st.sidebar:
    st.header("Settings")
    user_id_input = st.text_input("User ID (optional)", help="Enter your user ID for personalized responses")
    use_simplified = st.checkbox("Use Simple English", value=True, help="Automatically simplifies responses for easier understanding")
    
    st.divider()
    
    if st.button("🗑️ Clear Conversation History", help="Start a new conversation (clears chat history)"):
        # Clear frontend messages and generate new session_id
        st.session_state.messages = []
        import uuid
        st.session_state.session_id = str(uuid.uuid4())
        st.success("✅ Conversation history cleared! You can start a new conversation.")
        st.rerun()
    
    st.divider()
    
    if st.button("Check API Status"):
        try:
            response = requests.get(f"{API_BASE_URL}/api/health", timeout=5)
            if response.status_code == 200:
                st.success("✅ API is running")
            else:
                st.error("❌ API returned error")
        except:
            st.error("❌ Cannot connect to API")
            st.info(f"Make sure API is running at: {API_BASE_URL}")
            st.info("Run: `uvicorn api.chatbot_api:app --host 0.0.0.0 --port 8000`")

# Initialize chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

if "session_id" not in st.session_state:
    import uuid
    st.session_state.session_id = str(uuid.uuid4())

# Display chat messages from history
for message in st.session_state.messages:
    if isinstance(message, HumanMessage):
        with st.chat_message("user"):
            st.markdown(message.content)
    elif isinstance(message, AIMessage):
        with st.chat_message("assistant"):
            st.markdown(message.content)

# Chat input
user_question = st.chat_input("Ask about DOT compliance, IFTA filing, IRP registration, or other services...")

# Process user question
if user_question:
    # Add user message
    with st.chat_message("user"):
        st.markdown(user_question)
    st.session_state.messages.append(HumanMessage(user_question))

    # Get response from WebSocket API (real-time streaming)
    with st.chat_message("assistant"):
        # Create placeholder for streaming updates
        placeholder = st.empty()
        
        api_response = call_chat_api_sync(
            message=user_question,
            user_id=user_id_input if user_id_input else None,
            session_id=st.session_state.session_id,
            placeholder=placeholder
        )
        
        if api_response:
            # Clear placeholder and show final answer
            placeholder.empty()
            
            # Choose simplified or full answer
            answer = api_response.get("simplified_answer") if use_simplified else api_response.get("answer", "")
            
            if not answer:
                answer = api_response.get("answer", "I apologize, but I couldn't generate a response.")
            
            # Make contact info clickable
            answer = make_contact_info_clickable(answer)
            
            # Display final answer
            st.markdown(answer)
            
            # Show metadata in expander
            with st.expander("Response Info"):
                col1, col2, col3 = st.columns(3)
                with col1:
                    response_time = api_response.get('response_time_ms', 0)
                    st.metric("Response Time", f"{response_time} ms")
                with col2:
                    cached = api_response.get('cached', False)
                    cache_type = api_response.get('cache_type', 'unknown')
                    st.metric("Cached", "✅ Yes" if cached else "❌ No")
                    if cached:
                        st.caption(f"Type: {cache_type}")
                with col3:
                    sources = api_response.get('sources', [])
                    st.metric("Sources", len(sources))
                
                if sources:
                    st.write("**Sources:**")
                    for source in sources[:5]:  # Show max 5 sources
                        st.write(f"- {source}")
            
            # Add to chat history
            st.session_state.messages.append(AIMessage(answer))
        else:
            # Fallback error message
            error_msg = "I apologize, but I encountered an error. Please try again or contact Sky Transport Solutions at (800) 498-9820 or visit https://skytransportsolutions.com/contact.html"
            st.error(error_msg)
            st.session_state.messages.append(AIMessage(error_msg))
            
            st.info("💡 **Troubleshooting:**")
            st.info("1. Make sure the API is running: `uvicorn api.chatbot_api:app --host 0.0.0.0 --port 8000`")
            st.info(f"2. Check API URL: {API_BASE_URL}")
            st.info("3. Check if Ollama is running: `ollama list`")
            st.info("4. Check the API logs for errors")
