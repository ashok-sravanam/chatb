"""
User Database Adapter for personalized chatbot responses.
Manages user information and service data for context-aware responses.
"""

import os
import sqlite3
from typing import Optional, Dict, List
from datetime import datetime, date
from pathlib import Path

class UserDatabase:
    """Manages user database for personalized chatbot responses."""
    
    def __init__(self, db_path: str):
        """
        Initialize user database.
        
        Args:
            db_path: Path to SQLite user database
        """
        self.db_path = db_path
        self._ensure_db_exists()
    
    def _ensure_db_exists(self):
        """Ensure database and tables exist."""
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Users table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                name TEXT,
                phone TEXT,
                email TEXT,
                dot_number TEXT,
                mc_number TEXT,
                company_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # User services table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                service_type TEXT NOT NULL,
                status TEXT NOT NULL,
                renewal_date DATE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id),
                UNIQUE(user_id, service_type)
            )
        """)
        
        # Create indexes
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_user_id ON users(user_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_user_services_user ON user_services(user_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_user_services_type ON user_services(service_type)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_user_services_renewal ON user_services(renewal_date)
        """)
        
        conn.commit()
        conn.close()
    
    def get_user_info(self, user_id: str) -> Optional[Dict]:
        """
        Retrieve user basic information and account details.
        
        Args:
            user_id: User identifier
        
        Returns:
            Dict with user info or None if not found
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM users WHERE user_id = ?
        """, (user_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return dict(row)
        return None
    
    def get_user_services(self, user_id: str) -> List[Dict]:
        """
        Get active services, renewal dates, and status for user.
        
        Args:
            user_id: User identifier
        
        Returns:
            List of service dictionaries
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT service_type, status, renewal_date, updated_at
            FROM user_services
            WHERE user_id = ?
            ORDER BY renewal_date ASC
        """, (user_id,))
        
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def create_or_update_user(
        self,
        user_id: str,
        name: Optional[str] = None,
        phone: Optional[str] = None,
        email: Optional[str] = None,
        dot_number: Optional[str] = None,
        mc_number: Optional[str] = None,
        company_name: Optional[str] = None
    ):
        """
        Create or update user information.
        
        Args:
            user_id: User identifier
            name: User's name
            phone: Phone number
            email: Email address
            dot_number: DOT number
            mc_number: MC number
            company_name: Company name
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO users (user_id, name, phone, email, dot_number, mc_number, company_name, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                name = COALESCE(excluded.name, name),
                phone = COALESCE(excluded.phone, phone),
                email = COALESCE(excluded.email, email),
                dot_number = COALESCE(excluded.dot_number, dot_number),
                mc_number = COALESCE(excluded.mc_number, mc_number),
                company_name = COALESCE(excluded.company_name, company_name),
                updated_at = CURRENT_TIMESTAMP
        """, (user_id, name, phone, email, dot_number, mc_number, company_name))
        
        conn.commit()
        conn.close()
    
    def add_or_update_service(
        self,
        user_id: str,
        service_type: str,
        status: str,
        renewal_date: Optional[date] = None
    ):
        """
        Add or update a service for a user.
        
        Args:
            user_id: User identifier
            service_type: Type of service ('dot', 'ifta', 'irp', 'carb', etc.)
            status: Service status ('active', 'pending', 'expired')
            renewal_date: Next renewal date (optional)
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        renewal_str = renewal_date.isoformat() if renewal_date else None
        
        cursor.execute("""
            INSERT INTO user_services (user_id, service_type, status, renewal_date, updated_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, service_type) DO UPDATE SET
                status = excluded.status,
                renewal_date = excluded.renewal_date,
                updated_at = CURRENT_TIMESTAMP
        """, (user_id, service_type, status, renewal_str))
        
        conn.commit()
        conn.close()
    
    def get_upcoming_renewals(self, user_id: str, days_ahead: int = 30) -> List[Dict]:
        """
        Get services with upcoming renewals.
        
        Args:
            user_id: User identifier
            days_ahead: Number of days to look ahead for renewals
        
        Returns:
            List of services with upcoming renewals
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        today = date.today()
        future_date = date.fromordinal(today.toordinal() + days_ahead)
        
        cursor.execute("""
            SELECT service_type, status, renewal_date
            FROM user_services
            WHERE user_id = ?
            AND status = 'active'
            AND renewal_date IS NOT NULL
            AND renewal_date BETWEEN ? AND ?
            ORDER BY renewal_date ASC
        """, (user_id, today.isoformat(), future_date.isoformat()))
        
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def enhance_context_with_user_data(self, context: str, user_id: Optional[str]) -> str:
        """
        Inject user-specific information into context for personalized responses.
        
        Args:
            context: Original context
            user_id: User identifier (optional)
        
        Returns:
            Enhanced context with user-specific information
        """
        if not user_id:
            return context
        
        user_info = self.get_user_info(user_id)
        if not user_info:
            return context
        
        user_context_parts = []
        
        # Add user basic info
        if user_info.get("name"):
            user_context_parts.append(f"User's name: {user_info['name']}")
        
        if user_info.get("company_name"):
            user_context_parts.append(f"Company: {user_info['company_name']}")
        
        # Add DOT/MC numbers
        if user_info.get("dot_number"):
            user_context_parts.append(f"User's DOT number: {user_info['dot_number']}")
        
        if user_info.get("mc_number"):
            user_context_parts.append(f"User's MC number: {user_info['mc_number']}")
        
        # Add active services
        services = self.get_user_services(user_id)
        if services:
            active_services = [s["service_type"] for s in services if s["status"] == "active"]
            if active_services:
                user_context_parts.append(f"Active services: {', '.join(active_services)}")
        
        # Add upcoming renewals
        renewals = self.get_upcoming_renewals(user_id)
        if renewals:
            renewal_info = []
            for renewal in renewals:
                days_left = (date.fromisoformat(renewal["renewal_date"]) - date.today()).days
                renewal_info.append(f"{renewal['service_type']} renewal in {days_left} days")
            user_context_parts.append(f"Upcoming renewals: {'; '.join(renewal_info)}")
        
        if user_context_parts:
            user_context = "\nUser Information:\n" + "\n".join(f"- {part}" for part in user_context_parts)
            return user_context + "\n\n" + context
        
        return context

# Singleton instance
_user_db_instance = None

def get_user_db(db_path: str = None) -> UserDatabase:
    """Get or create singleton user database instance."""
    global _user_db_instance
    
    if db_path is None:
        script_dir = Path(__file__).parent.parent
        db_path = str(script_dir / "cache" / "users.db")
    
    if _user_db_instance is None or _user_db_instance.db_path != db_path:
        _user_db_instance = UserDatabase(db_path)
    
    return _user_db_instance

