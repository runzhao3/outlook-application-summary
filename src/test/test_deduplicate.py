"""
Tests for deduplicate module
"""

import pytest
import sys
from pathlib import Path

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from email_summary import EmailSummary
from deduplicate import ApplicationEntry, EmailDeduplicator


class TestApplicationEntry:
    """Test ApplicationEntry class"""
    
    def test_create_entry(self):
        """Test creating a basic ApplicationEntry"""
        entry = ApplicationEntry("Google", "Software Engineer")
        
        assert entry.company == "Google"
        assert entry.role == "Software Engineer"
        assert entry.notion_page_id is None
        assert entry.status == "Applied"
        assert entry.email_ids == []
    
    def test_merge_email(self):
        """Test merging an email into entry"""
        entry = ApplicationEntry("Google", "Software Engineer")
        
        email = EmailSummary(
            subject="Application received",
            email_id="email-001",
            received_datetime="2025-01-10T10:00:00Z",
            company="Google",
            role="Software Engineer",
            location="Mountain View",
            application_stage="Application Submitted",
            sender="hr@google.com",
            recipients=None
        )
        
        status_mapping = {"Application Submitted": "Applied"}
        
        entry.merge_email(email, status_mapping)
        
        assert len(entry.email_ids) == 1
        assert entry.email_ids[0] == "email-001"
        assert entry.location == "Mountain View"
        assert entry.status == "Applied"
        assert entry.application_date == "2025-01-10"
    
    def test_merge_multiple_emails(self):
        """Test merging multiple emails with status progression"""
        entry = ApplicationEntry("Google", "Software Engineer")
        
        status_mapping = {
            "Application Submitted": "Applied",
            "Rejection": "Rejected"
        }
        
        # Application email
        app_email = EmailSummary(
            subject="Application received",
            email_id="email-001",
            received_datetime="2025-01-10T10:00:00Z",
            company="Google",
            role="Software Engineer",
            application_stage="Application Submitted",
            sender="hr@google.com",
            recipients=None
        )
        
        # Rejection email (later)
        reject_email = EmailSummary(
            subject="Update on application",
            email_id="email-002",
            received_datetime="2025-01-25T14:00:00Z",
            company="Google",
            role="Software Engineer",
            application_stage="Rejection",
            sender="hr@google.com",
            recipients=None
        )
        
        entry.merge_email(app_email, status_mapping)
        entry.merge_email(reject_email, status_mapping)
        
        assert len(entry.email_ids) == 2
        assert entry.status == "Rejected"
        assert entry.application_date == "2025-01-10"  # Earliest
        assert entry.last_communication_date == "2025-01-25"  # Latest


class TestEmailDeduplicator:
    """Test EmailDeduplicator class"""
    
    def test_normalize_company_name(self):
        """Test company name normalization"""
        deduplicator = EmailDeduplicator()
        
        assert deduplicator.normalize_company_name("Google") == "google"
        assert deduplicator.normalize_company_name("  Google  ") == "google"
        assert deduplicator.normalize_company_name("Google Inc.") == "google inc."
        assert deduplicator.normalize_company_name(None) is None
    
    def test_normalize_role_name(self):
        """Test role name normalization"""
        deduplicator = EmailDeduplicator()
        
        assert deduplicator.normalize_role_name("Software Engineer") == "software engineer"
        assert deduplicator.normalize_role_name("  Software  Engineer  ") == "software engineer"
        assert deduplicator.normalize_role_name(None) is None
    
    def test_matches_application(self):
        """Test matching email to entry"""
        deduplicator = EmailDeduplicator()
        
        entry = ApplicationEntry("Google", "Software Engineer")
        
        email = EmailSummary(
            subject="Test",
            email_id="test-001",
            received_datetime="2025-01-10T10:00:00Z",
            company="Google",
            role="Software Engineer",
            application_stage="Application Submitted",
            sender="hr@google.com",
            recipients=None
        )
        
        assert deduplicator.matches_application(email, entry) is True
        
        # Different company
        email2 = EmailSummary(
            subject="Test",
            email_id="test-002",
            received_datetime="2025-01-10T10:00:00Z",
            company="Microsoft",
            role="Software Engineer",
            application_stage="Application Submitted",
            sender="hr@microsoft.com",
            recipients=None
        )
        
        assert deduplicator.matches_application(email2, entry) is False
    
    def test_aggregate_emails(self):
        """Test aggregating multiple emails"""
        deduplicator = EmailDeduplicator()
        
        emails = [
            EmailSummary(
                subject="Application - Google",
                email_id="email-001",
                received_datetime="2025-01-10T10:00:00Z",
                company="Google",
                role="Software Engineer",
                application_stage="Application Submitted",
                sender="hr@google.com",
                recipients=None
            ),
            EmailSummary(
                subject="Rejection - Google",
                email_id="email-002",
                received_datetime="2025-01-25T14:00:00Z",
                company="Google",
                role="Software Engineer",
                application_stage="Rejection",
                sender="hr@google.com",
                recipients=None
            )
        ]
        
        entries, new_emails = deduplicator.aggregate_emails(emails)
        
        assert len(entries) == 1
        assert len(new_emails) == 1  # First email creates new entry
        assert entries[0].company == "Google"
        assert entries[0].role == "Software Engineer"
        assert entries[0].status == "Rejected"
        assert len(entries[0].email_ids) == 2
    
    def test_aggregate_with_existing_entries(self):
        """Test aggregating with existing entries"""
        deduplicator = EmailDeduplicator()
        
        existing_entry = ApplicationEntry("Google", "Software Engineer", notion_page_id="notion-001")
        existing_entry.status = "Applied"
        existing_entry.application_date = "2025-01-05"
        existing_entry.email_ids = ["email-000"]
        
        new_email = EmailSummary(
            subject="Rejection",
            email_id="email-001",
            received_datetime="2025-01-25T14:00:00Z",
            company="Google",
            role="Software Engineer",
            application_stage="Rejection",
            sender="hr@google.com",
            recipients=None
        )
        
        entries, new_emails = deduplicator.aggregate_emails([new_email], [existing_entry])
        
        assert len(entries) == 1
        assert len(new_emails) == 0  # No new emails (merged into existing)
        assert entries[0].notion_page_id == "notion-001"
        assert entries[0].status == "Rejected"
        assert len(entries[0].email_ids) == 2

