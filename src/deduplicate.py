"""
Email deduplication and aggregation module
Groups emails by job application lifecycle (Company + Role)
"""

from typing import Optional, List, Dict, Tuple
from datetime import datetime
from src.email_summary import EmailSummary
from src.notion_writer import parse_date_for_notion


class ApplicationEntry:
    """
    Represents an aggregated job application entry
    Contains merged information from multiple emails for the same application
    """
    
    def __init__(self, company: str, role: str, notion_page_id: Optional[str] = None):
        self.company = company
        self.role = role
        self.notion_page_id = notion_page_id  # None for new entries
        
        # Aggregated fields
        self.location: Optional[str] = None
        self.contacts: List[str] = []
        self.application_date: Optional[str] = None  # Earliest date
        self.status: Optional[str] = None  # Will be set from first email's status
        self.last_communication_date: Optional[str] = None  # Latest date
        self.last_communication_notes: Optional[str] = None
        self.email_ids: List[str] = []  # Track all email IDs for this entry
        
        # Status hierarchy for comparison (higher = later stage)
        self.STATUS_HIERARCHY = {
            "Applied": 1,
            "Interview": 2,
            "Offer": 3,
            "Rejected": 3,  # Terminal state
            "Withdrawn": 3  # Terminal state
        }
    
    def merge_email(self, email: EmailSummary, status_mapping: Dict[str, str]):
        """
        Merge a new email into this application entry
        
        Args:
            email: EmailSummary to merge
            status_mapping: Mapping from application_stage to Notion status
        """
        # Add email ID
        if email.email_id not in self.email_ids:
            self.email_ids.append(email.email_id)
        
        # Merge location (use first non-None value, or prefer more specific)
        if email.location and not self.location:
            self.location = email.location
        elif email.location and self.location and len(email.location) > len(self.location):
            # Prefer more detailed location
            self.location = email.location
        
        # Merge contacts
        if email.sender and email.sender not in self.contacts:
            self.contacts.append(email.sender)
        if email.recipients:
            for recipient in email.recipients:
                if recipient not in self.contacts:
                    self.contacts.append(recipient)
        
        # Determine status
        email_status = self._map_stage_to_status(email.application_stage, status_mapping)
        email_date = parse_date_for_notion(email.received_datetime)
        
        # Update communication date (keep the latest)
        if email_date:
            if not self.last_communication_date or self._is_date_newer(email_date, self.last_communication_date):
                self.last_communication_date = email_date
                # If this is the latest communication, update its notes and status
                if email.subject:
                    self.last_communication_notes = email.subject
                # Update status based on latest email (prioritize most recent status)
                if email_status:
                    self.status = email_status
        
        # Set status if not set yet (first email)
        if not self.status and email_status:
            self.status = email_status
        
        # Also update status if it's a more advanced stage (even if not the latest)
        # This ensures we don't miss important status updates
        if email_status and self.status and self._is_status_newer(email_status, self.status):
            self.status = email_status
            # If this is a more advanced status, also update notes if they're not set yet
            if email.subject and not self.last_communication_notes:
                self.last_communication_notes = email.subject
        
        # Update application date (keep the earliest)
        # Application date should be set when stage is "Application Submitted"
        if email.application_stage == "Application Submitted" and email_date:
            if not self.application_date or self._is_date_older(email_date, self.application_date):
                self.application_date = email_date
    
    def _map_stage_to_status(self, stage: Optional[str], status_mapping: Dict[str, str]) -> Optional[str]:
        """Map application stage to Notion status"""
        if not stage:
            return "Applied"
        return status_mapping.get(stage, "Applied")
    
    def _is_status_newer(self, new_status: str, old_status: str) -> bool:
        """Check if new_status is a later stage than old_status"""
        new_level = self.STATUS_HIERARCHY.get(new_status, 1)
        old_level = self.STATUS_HIERARCHY.get(old_status, 1)
        return new_level > old_level
    
    def _is_date_newer(self, date1: str, date2: str) -> bool:
        """Check if date1 is newer than date2 (YYYY-MM-DD format)"""
        try:
            d1 = datetime.strptime(date1, "%Y-%m-%d")
            d2 = datetime.strptime(date2, "%Y-%m-%d")
            return d1 > d2
        except ValueError:
            return False
    
    def _is_date_older(self, date1: str, date2: str) -> bool:
        """Check if date1 is older than date2 (YYYY-MM-DD format)"""
        try:
            d1 = datetime.strptime(date1, "%Y-%m-%d")
            d2 = datetime.strptime(date2, "%Y-%m-%d")
            return d1 < d2
        except ValueError:
            return False
    
    def to_email_summary(self, reverse_status_mapping: Optional[Dict[str, str]] = None) -> EmailSummary:
        """
        Convert to EmailSummary format for compatibility
        Uses the most recent email's subject and email_id
        
        Args:
            reverse_status_mapping: Optional mapping from Notion status to application_stage
                                   If provided, will map status back to application_stage
        """
        # Use latest email ID (last in list) or first if available
        email_id = self.email_ids[-1] if self.email_ids else ""
        
        # Map status back to application_stage if reverse mapping provided
        application_stage = None
        if reverse_status_mapping:
            application_stage = reverse_status_mapping.get(self.status)
        
        return EmailSummary(
            subject=self.last_communication_notes or f"{self.role} at {self.company}",
            email_id=email_id,
            received_datetime=self.last_communication_date or "",
            company=self.company,
            role=self.role,
            location=self.location,
            application_stage=application_stage,
            sender=self.contacts[0] if self.contacts else None,
            recipients=self.contacts[1:] if len(self.contacts) > 1 else None
        )


class EmailDeduplicator:
    """
    Deduplicates and aggregates emails by Company + Role
    """
    
    def __init__(self, status_mapping: Optional[Dict[str, str]] = None):
        """
        Initialize deduplicator
        
        Args:
            status_mapping: Mapping from application_stage to Notion status
        """
        # Default mappings (same as NotionWriter)
        self.status_mapping = status_mapping or {
            "Application Submitted": "Applied",
            "Interview Invitation": "Interview",
            "Interview Arrangement": "Interview",
            "Rejection": "Rejected",
            "Offer": "Offer",
            "Status Update": "Interview"
        }
    
    def normalize_company_name(self, company: Optional[str]) -> Optional[str]:
        """
        Normalize company name for matching
        Removes extra whitespace, converts to lowercase for comparison
        """
        if not company:
            return None
        return " ".join(company.strip().split()).lower()
    
    def normalize_role_name(self, role: Optional[str]) -> Optional[str]:
        """
        Normalize role name for matching
        Removes extra whitespace, converts to lowercase for comparison
        """
        if not role:
            return None
        return " ".join(role.strip().split()).lower()
    
    def matches_application(self, email: EmailSummary, entry: ApplicationEntry) -> bool:
        """
        Check if an email matches an application entry
        
        Args:
            email: EmailSummary to check
            entry: ApplicationEntry to match against
            
        Returns:
            True if email belongs to the same application
        """
        email_company = self.normalize_company_name(email.company)
        email_role = self.normalize_role_name(email.role)
        entry_company = self.normalize_company_name(entry.company)
        entry_role = self.normalize_role_name(entry.role)
        
        if not email_company or not email_role:
            return False
        
        return email_company == entry_company and email_role == entry_role
    
    def find_matching_entry(self, email: EmailSummary, entries: List[ApplicationEntry]) -> Optional[ApplicationEntry]:
        """
        Find an existing entry that matches the email
        
        Args:
            email: EmailSummary to find match for
            entries: List of existing ApplicationEntry objects
            
        Returns:
            Matching ApplicationEntry or None
        """
        for entry in entries:
            if self.matches_application(email, entry):
                return entry
        return None
    
    def aggregate_emails(self, emails: List[EmailSummary], 
                        existing_entries: Optional[List[ApplicationEntry]] = None) -> Tuple[List[ApplicationEntry], List[EmailSummary]]:
        """
        Aggregate emails into application entries
        
        Args:
            emails: List of EmailSummary objects to aggregate
            existing_entries: Optional list of existing ApplicationEntry objects from Notion
            
        Returns:
            Tuple of (aggregated_entries, new_emails_to_create)
            - aggregated_entries: All application entries (existing + new)
            - new_emails_to_create: Emails that should create new entries
        """
        existing_entries = existing_entries or []
        entries_dict = {}  # Key: (company, role) normalized tuple
        
        # Index existing entries by normalized company+role
        for entry in existing_entries:
            key = (self.normalize_company_name(entry.company), 
                   self.normalize_role_name(entry.role))
            if key[0] and key[1]:
                entries_dict[key] = entry
        
        # Process each email - all emails should have company and role now
        new_emails = []
        
        for email in emails:
            # Ensure we have company and role (should never be None after extraction, but double-check)
            company = email.company or "Unknown Company"
            role = email.role or email.subject[:100] if email.subject else "Position"
            
            # Update email with ensured values
            email.company = company
            email.role = role
            
            key = (self.normalize_company_name(company),
                   self.normalize_role_name(role))
            
            if key in entries_dict:
                # Merge into existing entry
                entries_dict[key].merge_email(email, self.status_mapping)
            else:
                # Create new entry
                entry = ApplicationEntry(company, role)
                entry.merge_email(email, self.status_mapping)
                entries_dict[key] = entry
                new_emails.append(email)
        
        return list(entries_dict.values()), new_emails
    
    def determine_action(self, email: EmailSummary, existing_entries: List[ApplicationEntry]) -> Tuple[str, Optional[ApplicationEntry]]:
        """
        Determine what action to take for an email
        
        Args:
            email: EmailSummary to process
            existing_entries: List of existing ApplicationEntry objects
            
        Returns:
            Tuple of (action, entry)
            - action: "create" or "update"
            - entry: ApplicationEntry to create/update, or None for create
        """
        # Ensure we have company and role (should never be None, but ensure it)
        company = email.company or "Unknown Company"
        role = email.role or (email.subject[:100] if email.subject else "Position")
        
        # Update email with ensured values
        email.company = company
        email.role = role
        
        matching_entry = self.find_matching_entry(email, existing_entries)
        
        if matching_entry:
            # Check if email would change anything
            # For now, always update if there's a match (could be optimized)
            return "update", matching_entry
        else:
            return "create", None
    
    @staticmethod
    def from_notion_entry(notion_entry: Dict, company_name: Optional[str] = None) -> ApplicationEntry:
        """
        Create ApplicationEntry from a Notion database entry
        
        Args:
            notion_entry: Dictionary from Notion API (parsed by NotionWriter.parse_application_entry)
            company_name: Company name (if not provided in notion_entry)
            
        Returns:
            ApplicationEntry object
        """
        company = company_name or notion_entry.get("company_name", "")
        role = notion_entry.get("job_role", "")
        page_id = notion_entry.get("page_id")
        
        entry = ApplicationEntry(company, role, page_id)
        
        # Set existing values from Notion
        entry.location = notion_entry.get("location")
        entry.status = notion_entry.get("status", "Applied")
        entry.application_date = notion_entry.get("application_date")
        entry.last_communication_date = notion_entry.get("last_communication_date")
        entry.last_communication_notes = notion_entry.get("last_communication_notes")
        
        # Parse contacts
        contact = notion_entry.get("contact")
        if contact:
            entry.contacts = [c.strip() for c in contact.split(",")]
        
        # Set email IDs from Notion (emails already synced to this entry)
        notion_email_ids = notion_entry.get("email_ids", [])
        entry.email_ids = notion_email_ids if isinstance(notion_email_ids, list) else []
        
        return entry

