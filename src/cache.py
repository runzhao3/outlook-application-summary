"""
Caching module for emails and summaries
Stores data locally to enable incremental sync
File-based cache - presence determined by file existence only
"""

import os
import json
import re
from typing import Optional, Dict, List
from pathlib import Path
from src.email_summary import EmailSummary


class EmailCache:
    """Cache manager for emails and summaries - file-based only"""
    
    def __init__(self, cache_dir: str = "cache"):
        """
        Initialize cache
        
        Args:
            cache_dir: Directory to store cache files (default: "cache")
        """
        self.cache_dir = Path(cache_dir)
        self.emails_dir = self.cache_dir / "email"
        self.summaries_dir = self.cache_dir / "summary"
        
        # Create directories
        self.emails_dir.mkdir(parents=True, exist_ok=True)
        self.summaries_dir.mkdir(parents=True, exist_ok=True)
    
    def _sanitize_email_id(self, email_id: str) -> str:
        """
        Sanitize email ID for use in filename
        Replace unsafe characters with underscores
        
        Args:
            email_id: Original email ID
            
        Returns:
            Sanitized string safe for filesystem
        """
        # Replace characters that are unsafe for filenames with underscore
        # Keep alphanumeric, dash, underscore, and dot
        sanitized = re.sub(r'[^a-zA-Z0-9\-_\.]', '_', email_id)
        # Limit length to avoid filesystem issues (most systems support 255 chars)
        if len(sanitized) > 200:
            sanitized = sanitized[:200]
        return sanitized
    
    def _get_email_filename(self, email_id: str) -> str:
        """Get cache filename for email"""
        sanitized_id = self._sanitize_email_id(email_id)
        return f"email_{sanitized_id}.json"
    
    def _get_summary_filename(self, email_id: str) -> str:
        """Get cache filename for summary"""
        sanitized_id = self._sanitize_email_id(email_id)
        return f"summary_{sanitized_id}.json"
    
    def has_email(self, email_id: str) -> bool:
        """Check if email is cached (file exists)"""
        if not email_id:
            return False
        filename = self._get_email_filename(email_id)
        return (self.emails_dir / filename).exists()
    
    def get_email(self, email_id: str) -> Optional[Dict]:
        """Get cached email"""
        if not email_id:
            return None
        
        filename = self._get_email_filename(email_id)
        filepath = self.emails_dir / filename
        
        if filepath.exists():
            try:
                with open(filepath, 'r') as f:
                    return json.load(f)
            except Exception:
                return None
        return None
    
    def save_email(self, email: Dict):
        """Save email to cache"""
        email_id = email.get("id")
        if not email_id:
            return
        
        filename = self._get_email_filename(email_id)
        filepath = self.emails_dir / filename
        
        try:
            with open(filepath, 'w') as f:
                json.dump(email, f, indent=2)
        except Exception as e:
            print(f"Warning: Failed to cache email {email_id}: {e}")
    
    def has_summary(self, email_id: str) -> bool:
        """Check if summary is cached (file exists)"""
        if not email_id:
            return False
        filename = self._get_summary_filename(email_id)
        return (self.summaries_dir / filename).exists()
    
    def get_summary(self, email_id: str) -> Optional[EmailSummary]:
        """Get cached summary"""
        if not email_id:
            return None
        
        filename = self._get_summary_filename(email_id)
        filepath = self.summaries_dir / filename
        
        if filepath.exists():
            try:
                with open(filepath, 'r') as f:
                    data = json.load(f)
                    return EmailSummary.from_dict(data)
            except Exception:
                return None
        return None
    
    def save_summary(self, summary: EmailSummary):
        """Save summary to cache"""
        email_id = summary.email_id
        if not email_id:
            return
        
        filename = self._get_summary_filename(email_id)
        filepath = self.summaries_dir / filename
        
        try:
            with open(filepath, 'w') as f:
                json.dump(summary.to_dict(), f, indent=2)
        except Exception as e:
            print(f"Warning: Failed to cache summary {email_id}: {e}")
    
    def is_processed(self, email_id: str) -> bool:
        """Check if email has been fully processed (both email and summary exist)"""
        if not email_id:
            return False
        return self.has_email(email_id) and self.has_summary(email_id)
    
    def filter_new_emails(self, emails: List[Dict]) -> List[Dict]:
        """Filter emails to only include new ones not fully processed"""
        new_emails = []
        for email in emails:
            email_id = email.get("id")
            if email_id and not self.is_processed(email_id):
                new_emails.append(email)
        return new_emails
    
    def get_cache_stats(self) -> Dict[str, int]:
        """Get cache statistics"""
        return {
            "cached_emails": len(list(self.emails_dir.glob("email_*.json"))),
            "cached_summaries": len(list(self.summaries_dir.glob("summary_*.json")))
        }
