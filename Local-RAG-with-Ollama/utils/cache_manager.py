"""
Hybrid Cache Manager for Q&A responses.
Combines in-memory cache (fast) with SQLite persistence (durable).
"""

import os
import sqlite3
import hashlib
import functools
from typing import Optional, Dict, Tuple, List
from datetime import datetime
from pathlib import Path
import re

class HybridCacheManager:
    """Manages hybrid caching with in-memory and SQLite storage."""
    
    def __init__(self, db_path: str):
        """
        Initialize cache manager.
        
        Args:
            db_path: Path to SQLite cache database
        """
        self.db_path = db_path
        self.in_memory_cache = {}  # Dictionary for instant lookups
        self.max_in_memory = 100  # Store top 100 most common questions
        self._ensure_db_exists()
        self._load_top_questions()
    
    def _ensure_db_exists(self):
        """Ensure database and tables exist."""
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Ensure tables exist (same schema as extract_qa_cache.py)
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
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_question_hash ON qa_cache(question_hash)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_normalized ON qa_cache(normalized_question)
        """)
        
        conn.commit()
        conn.close()
    
    def _load_top_questions(self):
        """Load top questions by hit_count into memory for fastest access."""
        if not os.path.exists(self.db_path):
            return
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT question_hash, answer, simplified_answer, sources
            FROM qa_cache
            ORDER BY hit_count DESC
            LIMIT ?
        """, (self.max_in_memory,))
        
        for row in cursor.fetchall():
            question_hash, answer, simplified_answer, sources = row
            self.in_memory_cache[question_hash] = {
                "answer": answer,
                "simplified_answer": simplified_answer or answer,
                "sources": sources.split("|") if sources else []
            }
        
        conn.close()
    
    def _normalize_question(self, question: str) -> str:
        """Normalize question for matching."""
        normalized = question.lower().strip()
        normalized = re.sub(r'\s+', ' ', normalized)
        return normalized
    
    def _calculate_hash(self, question: str) -> str:
        """Calculate hash for question."""
        normalized = self._normalize_question(question)
        return hashlib.md5(normalized.encode('utf-8')).hexdigest()
    
    def get_cached_answer(
        self, 
        question: str, 
        similarity_threshold: float = 0.8
    ) -> Optional[Dict]:
        """
        Get cached answer for question.
        Checks in-memory first, then SQLite (exact match), then similarity.
        
        Args:
            question: User's question
            similarity_threshold: Minimum similarity for fuzzy matching (not implemented yet)
        
        Returns:
            Dict with 'answer', 'simplified_answer', 'sources', 'cached' or None
        """
        question_hash = self._calculate_hash(question)
        
        # Step 1: Check in-memory cache (fastest)
        if question_hash in self.in_memory_cache:
            result = self.in_memory_cache[question_hash].copy()
            result["cached"] = True
            result["cache_type"] = "memory"
            self._increment_hit_count(question_hash)
            return result
        
        # Step 2: Check SQLite for exact match
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT answer, simplified_answer, sources, hit_count
            FROM qa_cache
            WHERE question_hash = ?
        """, (question_hash,))
        
        row = cursor.fetchone()
        if row:
            answer, simplified_answer, sources, hit_count = row
            result = {
                "answer": answer,
                "simplified_answer": simplified_answer or answer,
                "sources": sources.split("|") if sources else [],
                "cached": True,
                "cache_type": "database",
                "hit_count": hit_count
            }
            
            # Update in-memory cache if this question is popular
            if hit_count >= 5:  # If hit 5+ times, add to memory
                self.in_memory_cache[question_hash] = {
                    "answer": answer,
                    "simplified_answer": simplified_answer or answer,
                    "sources": sources.split("|") if sources else []
                }
                # Evict least used if at capacity
                if len(self.in_memory_cache) > self.max_in_memory:
                    self._evict_least_used()
            
            self._increment_hit_count(question_hash)
            conn.close()
            return result
        
        # Step 3: Try normalized question match (case-insensitive)
        normalized = self._normalize_question(question)
        cursor.execute("""
            SELECT question_hash, answer, simplified_answer, sources
            FROM qa_cache
            WHERE normalized_question = ?
            LIMIT 1
        """, (normalized,))
        
        row = cursor.fetchone()
        if row:
            q_hash, answer, simplified_answer, sources = row
            result = {
                "answer": answer,
                "simplified_answer": simplified_answer or answer,
                "sources": sources.split("|") if sources else [],
                "cached": True,
                "cache_type": "database_normalized"
            }
            self._increment_hit_count(q_hash)
            conn.close()
            return result
        
        conn.close()
        return None  # No cache hit
    
    def _increment_hit_count(self, question_hash: str):
        """Increment hit count for a question."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE qa_cache
            SET hit_count = hit_count + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE question_hash = ?
        """, (question_hash,))
        
        conn.commit()
        conn.close()
    
    def _evict_least_used(self):
        """Evict least used entry from in-memory cache."""
        # Simple eviction: remove a random entry (could be improved with LRU)
        if self.in_memory_cache:
            # Remove first entry (could use LRU but keeping simple for now)
            first_key = next(iter(self.in_memory_cache))
            del self.in_memory_cache[first_key]
    
    def save_to_cache(
        self,
        question: str,
        answer: str,
        simplified_answer: Optional[str] = None,
        sources: List[str] = None,
        topic: str = "general",
        score: float = 0.0
    ):
        """
        Save Q&A pair to cache.
        
        Args:
            question: Original question
            answer: Full answer
            simplified_answer: Simplified version (optional)
            sources: List of source URLs
            topic: Topic category
            score: Relevance score
        """
        question_hash = self._calculate_hash(question)
        normalized = self._normalize_question(question)
        sources_str = "|".join(sources) if sources else ""
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Insert or update
        cursor.execute("""
            INSERT INTO qa_cache 
            (question_hash, question, normalized_question, answer, simplified_answer, sources, topic, score)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(question_hash) DO UPDATE SET
                answer = excluded.answer,
                simplified_answer = COALESCE(excluded.simplified_answer, simplified_answer),
                sources = excluded.sources,
                topic = excluded.topic,
                score = excluded.score,
                updated_at = CURRENT_TIMESTAMP
        """, (
            question_hash,
            question,
            normalized,
            answer,
            simplified_answer,
            sources_str,
            topic,
            score
        ))
        
        conn.commit()
        conn.close()
        
        # Optionally add to in-memory cache if it's likely to be asked again
        # For now, we'll let hit_count determine this
    
    def get_cache_stats(self) -> Dict:
        """Get cache statistics."""
        if not os.path.exists(self.db_path):
            return {
                "total_entries": 0,
                "in_memory_entries": 0,
                "total_hits": 0
            }
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM qa_cache")
        total_entries = cursor.fetchone()[0]
        
        cursor.execute("SELECT SUM(hit_count) FROM qa_cache")
        total_hits = cursor.fetchone()[0] or 0
        
        conn.close()
        
        return {
            "total_entries": total_entries,
            "in_memory_entries": len(self.in_memory_cache),
            "total_hits": total_hits
        }

# Singleton instance (optional, can be instantiated per use)
_cache_instance = None

def get_cache_manager(db_path: str = None) -> HybridCacheManager:
    """Get or create singleton cache manager instance."""
    global _cache_instance
    
    if db_path is None:
        # Default path
        script_dir = Path(__file__).parent.parent
        db_path = str(script_dir / "cache" / "qa_cache.db")
    
    if _cache_instance is None or _cache_instance.db_path != db_path:
        _cache_instance = HybridCacheManager(db_path)
    
    return _cache_instance

