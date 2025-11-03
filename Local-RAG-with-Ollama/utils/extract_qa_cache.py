"""
Extract Q&A pairs from chat logs JSON and prepare for caching.
Parses conversations to extract user questions and assistant answers with metadata.
"""

import json
import os
import sqlite3
import hashlib
import re
from typing import List, Dict, Tuple, Optional
from datetime import datetime
from pathlib import Path

def normalize_question(question: str) -> str:
    """
    Clean and standardize questions for better matching.
    - Lowercase
    - Remove extra whitespace
    - Remove punctuation (optional, keep for now)
    - Remove common greetings
    """
    # Convert to lowercase
    normalized = question.lower().strip()
    
    # Remove common greetings/salutations
    greetings = ["hello", "hi", "hey", "good morning", "good afternoon", "good evening"]
    for greeting in greetings:
        if normalized.startswith(greeting):
            normalized = normalized[len(greeting):].strip()
            # Remove comma or colon if present
            if normalized.startswith(("," or ":" or "!")):
                normalized = normalized[1:].strip()
    
    # Remove extra whitespace
    normalized = re.sub(r'\s+', ' ', normalized)
    
    return normalized.strip()

def calculate_question_hash(question: str) -> str:
    """Calculate hash for normalized question for exact matching."""
    normalized = normalize_question(question)
    return hashlib.md5(normalized.encode('utf-8')).hexdigest()

def extract_sources(matched_sources: List[Dict]) -> str:
    """Extract and format source URLs from matchedSources."""
    if not matched_sources:
        return ""
    
    sources = []
    for source in matched_sources:
        if isinstance(source, dict) and "name" in source:
            sources.append(source["name"])
    
    return "|".join(sources)  # Pipe-separated for storage

def determine_topic(question: str, answer: str) -> str:
    """Determine topic/category based on keywords in question and answer."""
    question_lower = question.lower()
    answer_lower = answer.lower()
    
    # Topic keywords mapping
    topics = {
        "dot": ["dot", "usdot", "dot number"],
        "mc": ["mc authority", "mc number", "motor carrier"],
        "ifta": ["ifta", "fuel tax", "quarterly filing"],
        "irp": ["irp", "apportioned", "apportionment", "registration plan"],
        "soi": ["soi", "statement of information", "entity number"],
        "carb": ["carb", "clean truck check", "emissions", "smog"],
        "drug": ["drug", "alcohol", "testing", "clearinghouse"],
        "dq": ["driver qualification", "dq file", "driver file"],
        "audit": ["audit", "safety audit", "new entrant"],
        "permit": ["permit", "state permit", "california permit"],
        "ein": ["ein", "tax id", "employer identification"],
        "formation": ["formation", "incorporate", "llc", "corporation"]
    }
    
    # Check question first
    for topic, keywords in topics.items():
        if any(keyword in question_lower for keyword in keywords):
            return topic
    
    # Check answer if question didn't match
    for topic, keywords in topics.items():
        if any(keyword in answer_lower for keyword in keywords):
            return topic
    
    return "general"

def extract_qa_pairs(chat_log_path: str) -> List[Dict]:
    """
    Parse chat logs JSON and extract Q&A pairs.
    Returns list of dictionaries with question, answer, and metadata.
    """
    qa_pairs = []
    
    with open(chat_log_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    conversations = data.get("conversations", [])
    
    for conv in conversations:
        messages = conv.get("messages", [])
        
        # Track conversation context
        user_question = None
        conversation_topic = conv.get("title", "")
        
        # Process messages sequentially
        for i, msg in enumerate(messages):
            role = msg.get("role", "")
            content = msg.get("content", "")
            
            if role == "user":
                # Store user question
                user_question = content.strip()
            
            elif role == "assistant" and user_question:
                # We have a Q&A pair
                answer = content.strip()
                score = msg.get("score", 0.0)
                matched_sources = msg.get("matchedSources", [])
                sources = extract_sources(matched_sources)
                
                # Skip generic greetings
                if user_question.lower().strip() in ["hello", "hi", "hey"]:
                    user_question = None
                    continue
                
                # Skip greeting responses
                if answer.lower().startswith("hi") or answer.lower().startswith("hello"):
                    user_question = None
                    continue
                
                # Normalize question
                normalized_q = normalize_question(user_question)
                question_hash = calculate_question_hash(user_question)
                
                # Determine topic
                topic = determine_topic(user_question, answer)
                
                qa_pair = {
                    "question": user_question,
                    "normalized_question": normalized_q,
                    "question_hash": question_hash,
                    "answer": answer,
                    "sources": sources,
                    "topic": topic,
                    "score": score,
                    "conversation_id": conv.get("id", ""),
                    "conversation_title": conversation_topic,
                    "created_at": conv.get("created_at", ""),
                }
                
                qa_pairs.append(qa_pair)
                user_question = None  # Reset for next pair
        
        # Handle any remaining user question without answer
        user_question = None
    
    return qa_pairs

def save_to_sqlite(qa_pairs: List[Dict], db_path: str):
    """
    Save Q&A pairs to SQLite database for caching.
    Creates tables if they don't exist.
    """
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Create qa_cache table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS qa_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question_hash TEXT UNIQUE NOT NULL,
            question TEXT NOT NULL,
            normalized_question TEXT NOT NULL,
            answer TEXT NOT NULL,
            simplified_answer TEXT,
            sources TEXT,
            topic TEXT,
            score REAL,
            hit_count INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Create similar_questions table for fuzzy matching
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS similar_questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question_hash TEXT NOT NULL,
            similar_hash TEXT NOT NULL,
            similarity_score REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(question_hash, similar_hash)
        )
    """)
    
    # Create index for faster lookups
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_question_hash ON qa_cache(question_hash)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_normalized ON qa_cache(normalized_question)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_topic ON qa_cache(topic)
    """)
    
    # Insert or update Q&A pairs
    inserted = 0
    updated = 0
    
    for qa in qa_pairs:
        try:
            cursor.execute("""
                INSERT INTO qa_cache 
                (question_hash, question, normalized_question, answer, sources, topic, score, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                qa["question_hash"],
                qa["question"],
                qa["normalized_question"],
                qa["answer"],
                qa["sources"],
                qa["topic"],
                qa["score"],
                qa.get("created_at", datetime.now().isoformat())
            ))
            inserted += 1
        except sqlite3.IntegrityError:
            # Question already exists, update answer if score is higher
            cursor.execute("""
                UPDATE qa_cache 
                SET answer = ?,
                    score = ?,
                    sources = ?,
                    topic = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE question_hash = ? AND score < ?
            """, (
                qa["answer"],
                qa["score"],
                qa["sources"],
                qa["topic"],
                qa["question_hash"],
                qa["score"]
            ))
            if cursor.rowcount > 0:
                updated += 1
    
    conn.commit()
    conn.close()
    
    return inserted, updated

def main():
    """Main function to extract Q&A pairs and save to cache."""
    # Get paths from environment or use defaults
    script_dir = Path(__file__).parent.parent
    chat_log_path = script_dir / "chats_-axIPuDMOj7l1k3LYouMw_2025-10-01~2025-11-02.json"
    cache_dir = script_dir / "cache"
    cache_dir.mkdir(exist_ok=True)
    db_path = cache_dir / "qa_cache.db"
    
    print("=" * 80)
    print("Extracting Q&A Pairs from Chat Logs")
    print("=" * 80)
    print(f"Chat log: {chat_log_path}")
    print(f"Cache database: {db_path}")
    print()
    
    if not chat_log_path.exists():
        print(f"ERROR: Chat log file not found: {chat_log_path}")
        return
    
    # Extract Q&A pairs
    print("Extracting Q&A pairs...")
    qa_pairs = extract_qa_pairs(str(chat_log_path))
    print(f"Found {len(qa_pairs)} Q&A pairs")
    
    # Show sample
    if qa_pairs:
        print("\nSample Q&A pair:")
        sample = qa_pairs[0]
        print(f"  Question: {sample['question'][:80]}...")
        print(f"  Topic: {sample['topic']}")
        print(f"  Answer length: {len(sample['answer'])} chars")
    
    # Save to database
    print(f"\nSaving to database: {db_path}")
    inserted, updated = save_to_sqlite(qa_pairs, str(db_path))
    print(f"  Inserted: {inserted} new Q&A pairs")
    print(f"  Updated: {updated} existing Q&A pairs")
    
    # Statistics
    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM qa_cache")
    total = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(DISTINCT topic) FROM qa_cache")
    topics = cursor.fetchone()[0]
    conn.close()
    
    print(f"\nDatabase Statistics:")
    print(f"  Total Q&A pairs: {total}")
    print(f"  Unique topics: {topics}")
    print(f"\nDone! Cache ready for use.")

if __name__ == "__main__":
    main()

