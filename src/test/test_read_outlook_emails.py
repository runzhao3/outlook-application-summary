"""
Tests for read_outlook_emails module
"""

import pytest
import sys
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from read_outlook_emails import OutlookEmailReader

# Constants from the module
GRAPH_API_ENDPOINT = "https://graph.microsoft.com/v1.0"


class TestOutlookEmailReader:
    """Test OutlookEmailReader class"""
    
    def test_init(self):
        """Test initialization"""
        reader = OutlookEmailReader(tenant_id="tenant-123", client_id="client-123")
        
        assert reader.tenant_id == "tenant-123"
        assert reader.client_id == "client-123"
        assert reader.access_token is None
    
    @patch('read_outlook_emails.PublicClientApplication')
    def test_authenticate_with_cached_token(self, mock_app_class):
        """Test authentication with cached token"""
        mock_app = MagicMock()
        mock_app_class.return_value = mock_app
        
        # Mock cached account
        mock_account = Mock()
        mock_app.get_accounts.return_value = [mock_account]
        mock_app.acquire_token_silent.return_value = {"access_token": "cached-token-123"}
        
        reader = OutlookEmailReader(tenant_id="tenant-123", client_id="client-123")
        result = reader.authenticate()
        
        assert result is True
        assert reader.access_token == "cached-token-123"
    
    @patch('read_outlook_emails.requests.get')
    def test_get_folder_id_by_name(self, mock_get):
        """Test getting folder ID by name"""
        reader = OutlookEmailReader(tenant_id="tenant-123", client_id="client-123")
        reader.access_token = "test-token"
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "value": [
                {"id": "folder-123", "displayName": "Applications"},
                {"id": "folder-456", "displayName": "Inbox"}
            ]
        }
        mock_get.return_value = mock_response
        
        folder_id = reader.get_folder_id_by_name("Applications")
        assert folder_id == "folder-123"
    
    @patch('read_outlook_emails.requests.get')
    def test_get_emails_from_folder(self, mock_get):
        """Test getting emails from folder"""
        reader = OutlookEmailReader(tenant_id="tenant-123", client_id="client-123")
        reader.access_token = "test-token"
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "value": [
                {"id": "email-1", "subject": "Email 1"},
                {"id": "email-2", "subject": "Email 2"}
            ],
            "@odata.nextLink": None
        }
        mock_get.return_value = mock_response
        
        emails = reader.get_emails_from_folder("folder-123", max_results=10)
        
        assert len(emails) == 2
        assert emails[0]["id"] == "email-1"
        assert emails[1]["id"] == "email-2"
    
    @patch('read_outlook_emails.requests.get')
    def test_get_email_content(self, mock_get):
        """Test getting email content"""
        reader = OutlookEmailReader(tenant_id="tenant-123", client_id="client-123")
        reader.access_token = "test-token"
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "id": "email-123",
            "subject": "Test Email",
            "body": {"content": "Email body"}
        }
        mock_get.return_value = mock_response
        
        email = reader.get_email_content("email-123")
        
        assert email["id"] == "email-123"
        assert email["subject"] == "Test Email"

