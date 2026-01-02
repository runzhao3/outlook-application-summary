"""
Tests for summarize_emails module
"""

import pytest
import sys
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from email_summary import EmailSummary
from summarize_emails import EmailSummarizer


class TestEmailSummarizer:
    """Test EmailSummarizer class"""
    
    def test_init_with_api_key(self):
        """Test initialization with API key"""
        summarizer = EmailSummarizer(api_key="test-key-123")
        assert summarizer.model == "gpt-4o-mini"
    
    def test_extract_static_info(self):
        """Test static info extraction"""
        summarizer = EmailSummarizer(api_key="test-key")
        
        email = {
            "receivedDateTime": "2025-01-15T10:00:00Z",
            "from": {
                "emailAddress": {
                    "address": "hr@company.com",
                    "name": "HR Team"
                }
            },
            "toRecipients": [
                {
                    "emailAddress": {
                        "address": "user@example.com",
                        "name": "User"
                    }
                }
            ],
            "subject": "Test Email"
        }
        
        info = summarizer.extract_static_info(email, user_email="user@example.com")
        
        assert info["received_datetime"] == "2025-01-15T10:00:00Z"
        assert info["sender"] == "HR Team"
        assert info["recipients"] is None  # User filtered out
    
    def test_infer_company_from_sender(self):
        """Test company inference from sender"""
        summarizer = EmailSummarizer(api_key="test-key")
        
        # Test domain-based inference
        email1 = {
            "from": {
                "emailAddress": {
                    "address": "hr@adobe.com",
                    "name": "Adobe HR"
                }
            }
        }
        assert summarizer.infer_company_from_sender(email1) == "Adobe"
        
        # Test name-based inference
        email2 = {
            "from": {
                "emailAddress": {
                    "address": "hr@company.com",
                    "name": "Adobe Recruitment"
                }
            }
        }
        assert summarizer.infer_company_from_sender(email2) == "Adobe"
        
        # Test no inference
        email3 = {
            "from": {
                "emailAddress": {
                    "address": "hr@unknown.com",
                    "name": "Unknown Company"
                }
            }
        }
        assert summarizer.infer_company_from_sender(email3) is None
    
    @patch('summarize_emails.OpenAI')
    def test_summarize_with_ai(self, mock_openai_class):
        """Test AI summarization"""
        # Mock OpenAI client
        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client
        
        mock_response = MagicMock()
        mock_response.choices[0].message.content = '{"company": "Google", "role": "Software Engineer", "location": "Mountain View", "application_stage": "Application Submitted"}'
        mock_client.chat.completions.create.return_value = mock_response
        
        summarizer = EmailSummarizer(api_key="test-key")
        
        email = {
            "subject": "Application received",
            "body": {"content": "Thank you for applying"},
            "from": {
                "emailAddress": {
                    "address": "hr@google.com",
                    "name": "Google HR"
                }
            }
        }
        
        result = summarizer.summarize_with_ai(email)
        
        assert result["company"] == "Google"
        assert result["role"] == "Software Engineer"
        assert result["location"] == "Mountain View"
        assert result["application_stage"] == "Application Submitted"
    
    @patch('summarize_emails.OpenAI')
    def test_summarize_email(self, mock_openai_class):
        """Test full email summarization"""
        # Mock OpenAI client
        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client
        
        mock_response = MagicMock()
        mock_response.choices[0].message.content = '{"company": "Google", "role": "Software Engineer", "location": null, "application_stage": "Application Submitted"}'
        mock_client.chat.completions.create.return_value = mock_response
        
        summarizer = EmailSummarizer(api_key="test-key")
        
        email = {
            "id": "email-123",
            "subject": "Application received",
            "receivedDateTime": "2025-01-15T10:00:00Z",
            "body": {"content": "Thank you for applying"},
            "from": {
                "emailAddress": {
                    "address": "hr@google.com",
                    "name": "Google HR"
                }
            },
            "toRecipients": []
        }
        
        summary = summarizer.summarize_email(email)
        
        assert isinstance(summary, EmailSummary)
        assert summary.subject == "Application received"
        assert summary.email_id == "email-123"
        assert summary.company == "Google"
        assert summary.role == "Software Engineer"

