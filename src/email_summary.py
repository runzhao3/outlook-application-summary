"""
EmailSummary data class definition
Represents the structure of a summarized email for reuse across modules
"""

from dataclasses import dataclass
from typing import Optional, List


@dataclass
class EmailSummary:
    """Data structure for email summary"""
    
    # Email basic information
    subject: str
    email_id: str
    received_datetime: str
    
    # Extracted company and job information
    company: Optional[str] = None
    role: Optional[str] = None
    location: Optional[str] = None
    application_stage: Optional[str] = None  # Application stage (e.g., "Application Submitted", "Interview Invitation", "Rejection", "Offer", "Status Update")
    
    # Contact information
    sender: Optional[str] = None
    recipients: Optional[List[str]] = None
    
    @classmethod
    def from_dict(cls, data: dict) -> "EmailSummary":
        """
        Create EmailSummary object from dictionary
        
        Args:
            data: Dictionary containing email summary information
            
        Returns:
            EmailSummary object
        """
        return cls(
            subject=data.get("subject", ""),
            email_id=data.get("email_id", ""),
            received_datetime=data.get("received_datetime", ""),
            company=data.get("company"),
            role=data.get("role"),
            location=data.get("location"),
            application_stage=data.get("application_stage"),
            sender=data.get("sender"),
            recipients=data.get("recipients")
        )
    
    def to_dict(self) -> dict:
        """
        Convert to dictionary format
        
        Returns:
            Dictionary representation of the data
        """
        return {
            "subject": self.subject,
            "email_id": self.email_id,
            "received_datetime": self.received_datetime,
            "company": self.company,
            "role": self.role,
            "location": self.location,
            "application_stage": self.application_stage,
            "sender": self.sender,
            "recipients": self.recipients
        }
