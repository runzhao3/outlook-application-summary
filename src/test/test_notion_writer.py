"""
Tests for notion_writer module
"""

import pytest
import sys
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from email_summary import EmailSummary
from notion_writer import NotionWriter, parse_date_for_notion


class TestParseDateForNotion:
    """Test date parsing utility"""
    
    def test_parse_iso_date(self):
        """Test parsing ISO 8601 date format"""
        assert parse_date_for_notion("2025-01-15T10:00:00Z") == "2025-01-15"
        assert parse_date_for_notion("2025-12-31T23:59:59Z") == "2025-12-31"
    
    def test_parse_date_without_timezone(self):
        """Test parsing date without timezone"""
        assert parse_date_for_notion("2025-01-15T10:00:00") == "2025-01-15"
    
    def test_parse_invalid_date(self):
        """Test parsing invalid date"""
        assert parse_date_for_notion("invalid") is None
        assert parse_date_for_notion("") is None
        assert parse_date_for_notion(None) is None


class TestNotionWriter:
    """Test NotionWriter class"""
    
    def test_init_with_parameters(self):
        """Test initialization with parameters"""
        writer = NotionWriter(
            api_key="test-key",
            companies_db_id="company-db-123",
            applications_db_id="app-db-123"
        )
        
        assert writer.api_key == "test-key"
        assert writer.companies_db_id == "company-db-123"
        assert writer.applications_db_id == "app-db-123"
    
    def test_init_missing_required(self):
        """Test initialization fails with missing required parameters"""
        with pytest.raises(ValueError, match="NOTION_API_KEY"):
            NotionWriter(api_key=None, companies_db_id="test", applications_db_id="test")
    
    def test_map_stage_to_status(self):
        """Test stage to status mapping"""
        writer = NotionWriter(
            api_key="test-key",
            companies_db_id="test",
            applications_db_id="test"
        )
        
        assert writer.map_stage_to_status("Application Submitted") == "Applied"
        assert writer.map_stage_to_status("Interview Invitation") == "Interview"
        assert writer.map_stage_to_status("Rejection") == "Rejected"
        assert writer.map_stage_to_status("Offer") == "Offer"
        assert writer.map_stage_to_status(None) == "Applied"  # Default
    
    def test_map_stage_to_comm_type(self):
        """Test stage to communication type mapping"""
        writer = NotionWriter(
            api_key="test-key",
            companies_db_id="test",
            applications_db_id="test"
        )
        
        assert writer.map_stage_to_comm_type("Application Submitted") == "Application"
        assert writer.map_stage_to_comm_type("Rejection") == "Rejection"
        assert writer.map_stage_to_comm_type("unknown") is None
    
    def test_format_contact(self):
        """Test contact formatting"""
        writer = NotionWriter(
            api_key="test-key",
            companies_db_id="test",
            applications_db_id="test"
        )
        
        assert writer.format_contact("sender@example.com", ["rec1@example.com", "rec2@example.com"]) == "sender@example.com, rec1@example.com, rec2@example.com"
        assert writer.format_contact("sender@example.com", None) == "sender@example.com"
        assert writer.format_contact(None, ["rec@example.com"]) == "rec@example.com"
        assert writer.format_contact(None, None) is None
    
    @patch('notion_writer.requests.post')
    def test_find_company(self, mock_post):
        """Test finding company"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "results": [
                {"id": "company-123", "properties": {"Name": {"title": [{"text": {"content": "Google"}}]}}}
            ]
        }
        mock_response.raise_for_status = Mock()
        mock_post.return_value = mock_response
        
        writer = NotionWriter(
            api_key="test-key",
            companies_db_id="test",
            applications_db_id="test"
        )
        
        company_id = writer.find_company("Google")
        assert company_id == "company-123"
    
    @patch('notion_writer.requests.post')
    def test_create_job_application(self, mock_post):
        """Test creating job application"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "app-123"}
        mock_response.raise_for_status = Mock()
        mock_post.return_value = mock_response
        
        writer = NotionWriter(
            api_key="test-key",
            companies_db_id="test",
            applications_db_id="test"
        )
        
        # Mock find_or_create_company
        writer.find_or_create_company = Mock(return_value="company-123")
        
        summary = EmailSummary(
            subject="Application",
            email_id="email-123",
            received_datetime="2025-01-15T10:00:00Z",
            company="Google",
            role="Software Engineer",
            location="Mountain View",
            application_stage="Application Submitted",
            sender="hr@google.com",
            recipients=None
        )
        
        app_id = writer.create_job_application(summary)
        assert app_id == "app-123"

