"""
Tests for email_summary module
"""

import pytest
import sys
from pathlib import Path

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from email_summary import EmailSummary


class TestEmailSummary:
    """Test EmailSummary data class"""
    
    def test_create_from_dict(self):
        """Test creating EmailSummary from dictionary"""
        data = {
            "subject": "Test Email",
            "email_id": "test-123",
            "received_datetime": "2025-01-15T10:00:00Z",
            "company": "Google",
            "role": "Software Engineer",
            "location": "Mountain View",
            "application_stage": "Application Submitted",
            "sender": "hr@google.com",
            "recipients": ["john@example.com"]
        }
        
        summary = EmailSummary.from_dict(data)
        
        assert summary.subject == "Test Email"
        assert summary.email_id == "test-123"
        assert summary.company == "Google"
        assert summary.role == "Software Engineer"
        assert summary.location == "Mountain View"
        assert summary.application_stage == "Application Submitted"
        assert summary.sender == "hr@google.com"
        assert summary.recipients == ["john@example.com"]
    
    def test_create_from_dict_with_none_values(self):
        """Test creating EmailSummary with None values"""
        data = {
            "subject": "Test",
            "email_id": "test-123",
            "received_datetime": "2025-01-15T10:00:00Z",
            "company": None,
            "role": None,
            "location": None,
            "application_stage": None,
            "sender": None,
            "recipients": None
        }
        
        summary = EmailSummary.from_dict(data)
        
        assert summary.subject == "Test"
        assert summary.company is None
        assert summary.role is None
        assert summary.sender is None
    
    def test_to_dict(self):
        """Test converting EmailSummary to dictionary"""
        summary = EmailSummary(
            subject="Test Email",
            email_id="test-123",
            received_datetime="2025-01-15T10:00:00Z",
            company="Google",
            role="Software Engineer",
            location="Mountain View",
            application_stage="Application Submitted",
            sender="hr@google.com",
            recipients=["john@example.com"]
        )
        
        data = summary.to_dict()
        
        assert data["subject"] == "Test Email"
        assert data["email_id"] == "test-123"
        assert data["company"] == "Google"
        assert data["role"] == "Software Engineer"
        assert data["recipients"] == ["john@example.com"]
    
    def test_round_trip_conversion(self):
        """Test round trip: dict -> EmailSummary -> dict"""
        original_data = {
            "subject": "Test Email",
            "email_id": "test-123",
            "received_datetime": "2025-01-15T10:00:00Z",
            "company": "Google",
            "role": "Software Engineer",
            "location": "Mountain View",
            "application_stage": "Application Submitted",
            "sender": "hr@google.com",
            "recipients": ["john@example.com"]
        }
        
        summary = EmailSummary.from_dict(original_data)
        converted_data = summary.to_dict()
        
        assert converted_data == original_data
    
    def test_required_fields(self):
        """Test that required fields are present"""
        summary = EmailSummary(
            subject="Test",
            email_id="test-123",
            received_datetime="2025-01-15T10:00:00Z"
        )
        
        assert summary.subject == "Test"
        assert summary.email_id == "test-123"
        assert summary.received_datetime == "2025-01-15T10:00:00Z"

