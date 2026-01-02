"""
Notion database writer module
Writes email summary data to Notion databases
"""

import os
import requests
from typing import Optional, Dict, List
from datetime import datetime
from src.email_summary import EmailSummary


def parse_date_for_notion(date_str: Optional[str]) -> Optional[str]:
    """
    Parse date string and format for Notion API (YYYY-MM-DD)
    
    Args:
        date_str: Date string in ISO 8601 format (e.g., "2025-12-27T08:39:33Z")
        
    Returns:
        Date string in YYYY-MM-DD format, or None if parsing fails
    """
    if not date_str:
        return None
    
    try:
        # ISO 8601 format: "2025-12-27T08:39:33Z"
        # Remove 'Z' and add timezone info
        dt_str = date_str.replace('Z', '+00:00')
        dt = datetime.fromisoformat(dt_str)
        return dt.strftime("%Y-%m-%d")
    except (ValueError, AttributeError):
        try:
            # Try format without timezone
            dt = datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%S")
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            try:
                # Try parsing just the date part
                dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                return None


class NotionWriter:
    """Notion database writer"""
    
    # Mapping from application stage to Notion Status
    STAGE_TO_STATUS = {
        "Application Submitted": "Applied",
        "Interview Invitation": "Interview",
        "Interview Arrangement": "Interview",
        "Rejection": "Rejected",
        "Offer": "Offer",
        "Status Update": "Interview"
    }
    
    
    def __init__(self, api_key: Optional[str] = None, 
                 companies_db_id: Optional[str] = None,
                 applications_db_id: Optional[str] = None):
        """
        Initialize Notion writer
        
        Args:
            api_key: Notion API key, if not provided will read from environment variable
            companies_db_id: Companies database ID, if not provided will read from environment variable
            applications_db_id: Job Applications database ID, if not provided will read from environment variable
        """
        self.api_key = api_key or os.getenv("NOTION_API_KEY")
        self.companies_db_id = companies_db_id or os.getenv("NOTION_COMPANIES_DB_ID")
        self.applications_db_id = applications_db_id or os.getenv("NOTION_APPLICATIONS_DB_ID")
        
        if not self.api_key:
            raise ValueError("Please set NOTION_API_KEY environment variable or provide API key during initialization")
        if not self.companies_db_id:
            raise ValueError("Please set NOTION_COMPANIES_DB_ID environment variable or provide database ID during initialization")
        if not self.applications_db_id:
            raise ValueError("Please set NOTION_APPLICATIONS_DB_ID environment variable or provide database ID during initialization")
        
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Notion-Version": "2022-06-28",
            "Content-Type": "application/json"
        }
    
    def find_or_create_company(self, company_name: str, location: Optional[str] = None) -> Optional[str]:
        """
        Find or create company record
        
        Args:
            company_name: Company name
            location: Company location (optional)
            
        Returns:
            Company page_id, or None if failed
        """
        if not company_name:
            return None
        
        # Try to find existing company first
        company_id = self.find_company(company_name)
        if company_id:
            return company_id
        
        # If not found, create new company
        return self.create_company(company_name, location)
    
    def find_company(self, company_name: str) -> Optional[str]:
        """
        Find company record
        
        Args:
            company_name: Company name
            
        Returns:
            Company page_id, or None if not found
        """
        url = f"https://api.notion.com/v1/databases/{self.companies_db_id}/query"
        
        payload = {
            "filter": {
                "property": "Name",
                "title": {
                    "equals": company_name
                }
            }
        }
        
        try:
            response = requests.post(url, headers=self.headers, json=payload)
            response.raise_for_status()
            
            results = response.json().get("results", [])
            if results:
                return results[0]["id"]
            return None
        except requests.RequestException as e:
            print(f"Warning: Failed to find company: {company_name} - {str(e)}")
            return None
    
    def create_company(self, company_name: str, location: Optional[str] = None) -> Optional[str]:
        """
        Create new company record
        
        Args:
            company_name: Company name
            location: Company location (optional)
            
        Returns:
            Company page_id, or None if failed
        """
        url = "https://api.notion.com/v1/pages"
        
        properties = {
            "Name": {
                "title": [{"text": {"content": company_name}}]
            }
        }
        
        if location:
            properties["Location"] = {
                "rich_text": [{"text": {"content": location}}]
            }
        
        payload = {
            "parent": {"database_id": self.companies_db_id},
            "properties": properties
        }
        
        try:
            response = requests.post(url, headers=self.headers, json=payload)
            response.raise_for_status()
            return response.json()["id"]
        except requests.RequestException as e:
            print(f"Warning: Failed to create company: {company_name} - {str(e)}")
            return None
    
    def map_stage_to_status(self, stage: Optional[str]) -> str:
        """
        Map application stage (Chinese) to Notion Status
        
        Args:
            stage: Application stage in Chinese
            
        Returns:
            Notion Status value in English
        """
        if not stage:
            return "Applied"  # Default status
        
        # Check if there's a direct mapping
        mapped_status = self.STAGE_TO_STATUS.get(stage)
        if mapped_status:
            return mapped_status
        
        # If no direct mapping, infer from keywords
        stage_lower = stage.lower()
        if "拒" in stage_lower or "reject" in stage_lower:
            return "Rejected"
        elif "offer" in stage_lower or "录用" in stage_lower:
            return "Offer"
        elif "面试" in stage_lower or "interview" in stage_lower:
            return "Interview"
        else:
            return "Applied"  # Default status
    
    def format_contact(self, sender: Optional[str], recipients: Optional[List[str]]) -> Optional[str]:
        """
        Format contact information
        
        Args:
            sender: Sender name
            recipients: List of recipient names
            
        Returns:
            Formatted contact string
        """
        contacts = []
        if sender:
            contacts.append(sender)
        if recipients:
            contacts.extend(recipients)
        
        if contacts:
            return ", ".join(contacts)
        return None
    
    def create_job_application(self, summary: EmailSummary, company_id: Optional[str] = None,
                              status: Optional[str] = None, application_date: Optional[str] = None,
                              email_ids: Optional[List[str]] = None) -> Optional[str]:
        """
        Create job application record
        
        Args:
            summary: EmailSummary object
            company_id: Company ID, if not provided will find or create based on company field
            status: Optional status to set directly (overrides summary.application_stage mapping)
            application_date: Optional application date to set directly
            email_ids: Optional list of email IDs to store (if not provided, uses summary.email_id)
            
        Returns:
            Application page_id, or None if failed
        """
        # Get or create company record - ensure company exists
        company_name = summary.company or "Unknown Company"
        if not company_id:
            company_id = self.find_or_create_company(company_name, summary.location)
        
        if not company_id:
            # This should rarely happen, but if it does, try to create with fallback
            company_id = self.create_company(company_name, summary.location)
            if not company_id:
                print(f"Warning: Cannot create application: failed to create company '{company_name}'")
                return None
        
        # Prepare properties
        properties = {}
        
        # Job Role (required)
        if summary.role:
            properties["Job Role"] = {
                "title": [{"text": {"content": summary.role}}]
            }
        else:
            # If no role information, use subject as title
            properties["Job Role"] = {
                "title": [{"text": {"content": summary.subject[:200]}}]
            }
        
        # Company (required)
        properties["Company"] = {
            "relation": [{"id": company_id}]
        }
        
        # Location
        if summary.location:
            properties["Location"] = {
                "rich_text": [{"text": {"content": summary.location}}]
            }
        
        # Contact
        contact = self.format_contact(summary.sender, summary.recipients)
        if contact:
            properties["Contact"] = {
                "rich_text": [{"text": {"content": contact}}]
            }
        
        # Status (required) - Note: Status property uses "status" not "select"
        if status:
            final_status = status
        else:
            final_status = self.map_stage_to_status(summary.application_stage)
        properties["Status"] = {
            "status": {"name": final_status}
        }
        
        # Last Communication Date
        comm_date = parse_date_for_notion(summary.received_datetime)
        if comm_date:
            properties["Last Communication Date"] = {
                "date": {"start": comm_date}
            }
        
        # Last Communication Notes
        if summary.subject:
            properties["Last Communication Notes"] = {
                "rich_text": [{"text": {"content": summary.subject[:2000]}}]
            }
        
        # Email IDs - use provided list or just this email's ID
        if email_ids is not None:
            email_ids_str = ", ".join(email_ids) if email_ids else ""
        elif summary.email_id:
            email_ids_str = summary.email_id
        else:
            email_ids_str = ""
        
        if email_ids_str:
            properties["Email IDs"] = {
                "rich_text": [{"text": {"content": email_ids_str}}]
            }
        
        # Application Date
        if application_date:
            properties["Application Date"] = {
                "date": {"start": application_date}
            }
        elif summary.application_stage == "Application Submitted":
            app_date = parse_date_for_notion(summary.received_datetime)
            if app_date:
                properties["Application Date"] = {
                    "date": {"start": app_date}
                }
        
        # Create record
        url = "https://api.notion.com/v1/pages"
        payload = {
            "parent": {"database_id": self.applications_db_id},
            "properties": properties
        }
        
        try:
            response = requests.post(url, headers=self.headers, json=payload)
            response.raise_for_status()
            return response.json()["id"]
        except requests.RequestException as e:
            print(f"Warning: Failed to create application record: {summary.subject[:50]}... - {str(e)}")
            if hasattr(e, 'response') and e.response is not None:
                try:
                    error_detail = e.response.text
                    print(f"Error details: {error_detail}")
                except:
                    pass
            return None
    
    def fetch_all_applications(self) -> List[Dict]:
        """
        Fetch all existing job application entries from Notion
        
        Returns:
            List of dictionaries containing application data with page_id
        """
        url = f"https://api.notion.com/v1/databases/{self.applications_db_id}/query"
        all_results = []
        
        cursor = None
        
        while True:
            payload = {}
            if cursor:
                payload["start_cursor"] = cursor
            
            try:
                response = requests.post(url, headers=self.headers, json=payload)
                response.raise_for_status()
                
                data = response.json()
                results = data.get("results", [])
                all_results.extend(results)
                
                # Check if there are more pages
                has_more = data.get("has_more", False)
                cursor = data.get("next_cursor")
                
                if not has_more or not cursor:
                    break
                    
            except requests.RequestException as e:
                print(f"Warning: Failed to fetch applications: {str(e)}")
                break
        
        return all_results
    
    def parse_application_entry(self, notion_page: Dict) -> Dict:
        """
        Parse a Notion page entry into a structured dictionary
        
        Args:
            notion_page: Notion page object from API
            
        Returns:
            Dictionary with parsed application data
        """
        props = notion_page.get("properties", {})
        
        # Extract Job Role (Title)
        job_role_prop = props.get("Job Role", {}).get("title", [])
        job_role = job_role_prop[0].get("text", {}).get("content", "") if job_role_prop else ""
        
        # Extract Company (Relation)
        company_relation = props.get("Company", {}).get("relation", [])
        company_id = company_relation[0].get("id") if company_relation else None
        
        # Extract Status (Status)
        status_prop = props.get("Status", {}).get("status", {})
        status = status_prop.get("name") if status_prop else None
        
        # Extract Location (Text)
        location_prop = props.get("Location", {}).get("rich_text", [])
        location = location_prop[0].get("text", {}).get("content", "") if location_prop else None
        
        # Extract Contact (Text)
        contact_prop = props.get("Contact", {}).get("rich_text", [])
        contact = contact_prop[0].get("text", {}).get("content", "") if contact_prop else None
        
        # Extract Application Date (Date)
        app_date_prop = props.get("Application Date", {}).get("date", {})
        app_date = app_date_prop.get("start") if app_date_prop else None
        
        # Extract Last Communication Date (Date)
        comm_date_prop = props.get("Last Communication Date", {}).get("date", {})
        comm_date = comm_date_prop.get("start") if comm_date_prop else None
        
        # Extract Last Communication Notes (Text)
        comm_notes_prop = props.get("Last Communication Notes", {}).get("rich_text", [])
        comm_notes = comm_notes_prop[0].get("text", {}).get("content", "") if comm_notes_prop else None
        
        # Extract Email IDs (Text) - comma-separated list
        email_ids_prop = props.get("Email IDs", {}).get("rich_text", [])
        email_ids_text = email_ids_prop[0].get("text", {}).get("content", "") if email_ids_prop else ""
        email_ids = [eid.strip() for eid in email_ids_text.split(",") if eid.strip()] if email_ids_text else []
        
        return {
            "page_id": notion_page.get("id"),
            "company_id": company_id,
            "job_role": job_role,
            "status": status,
            "location": location,
            "contact": contact,
            "application_date": app_date,
            "last_communication_date": comm_date,
            "last_communication_notes": comm_notes,
            "email_ids": email_ids
        }
    
    def fetch_company_name(self, company_id: Optional[str]) -> Optional[str]:
        """
        Fetch company name by company ID
        
        Args:
            company_id: Company page ID (can be None)
            
        Returns:
            Company name or None
        """
        if not company_id:
            return None
        
        url = f"https://api.notion.com/v1/pages/{company_id}"
        
        try:
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            
            props = response.json().get("properties", {})
            name_prop = props.get("Name", {}).get("title", [])
            if name_prop:
                return name_prop[0].get("text", {}).get("content", "")
            return None
        except requests.RequestException as e:
            print(f"Warning: Failed to fetch company name: {str(e)}")
            return None
    
    def get_email_ids_from_page(self, page_id: str) -> List[str]:
        """
        Get list of email IDs from a Notion page
        
        Args:
            page_id: Notion page ID
            
        Returns:
            List of email IDs (empty list if not found or error)
        """
        url = f"https://api.notion.com/v1/pages/{page_id}"
        
        try:
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            
            props = response.json().get("properties", {})
            email_ids_prop = props.get("Email IDs", {}).get("rich_text", [])
            email_ids_text = email_ids_prop[0].get("text", {}).get("content", "") if email_ids_prop else ""
            if email_ids_text:
                return [eid.strip() for eid in email_ids_text.split(",") if eid.strip()]
            return []
        except requests.RequestException as e:
            print(f"Warning: Failed to fetch email IDs from page {page_id}: {str(e)}")
            return []
    
    def merge_email_ids(self, existing_ids: List[str], new_id: str) -> str:
        """
        Merge a new email ID with existing email IDs
        
        Args:
            existing_ids: List of existing email IDs
            new_id: New email ID to add
            
        Returns:
            Comma-separated string of email IDs
        """
        if new_id in existing_ids:
            return ", ".join(existing_ids)
        
        merged = existing_ids + [new_id]
        return ", ".join(merged)
    
    def update_job_application(self, page_id: str, summary: EmailSummary, company_id: Optional[str] = None, 
                              status: Optional[str] = None, application_date: Optional[str] = None,
                              email_ids: Optional[List[str]] = None) -> bool:
        """
        Update an existing job application record
        
        Args:
            page_id: Notion page ID of the application to update
            summary: EmailSummary object with updated data
            company_id: Company ID (if not provided, will try to get from existing entry)
            status: Optional status to set directly (overrides summary.application_stage mapping)
            application_date: Optional application date to set directly
            email_ids: Optional list of email IDs to store (if not provided, merges with existing)
            
        Returns:
            True if successful, False otherwise
        """
        # Get or create company record - ensure company exists
        company_name = summary.company or "Unknown Company"
        if not company_id:
            company_id = self.find_or_create_company(company_name, summary.location)
        
        if not company_id:
            # This should rarely happen, but if it does, try to create with fallback
            company_id = self.create_company(company_name, summary.location)
            if not company_id:
                print(f"Warning: Cannot update application: failed to create company '{company_name}'")
                return False
        
        # Prepare properties
        properties = {}
        
        # Job Role
        if summary.role:
            properties["Job Role"] = {
                "title": [{"text": {"content": summary.role}}]
            }
        
        # Company
        properties["Company"] = {
            "relation": [{"id": company_id}]
        }
        
        # Location
        if summary.location:
            properties["Location"] = {
                "rich_text": [{"text": {"content": summary.location}}]
            }
        
        # Contact
        contact = self.format_contact(summary.sender, summary.recipients)
        if contact:
            properties["Contact"] = {
                "rich_text": [{"text": {"content": contact}}]
            }
        
        # Status - use provided status or map from application_stage
        if status:
            final_status = status
        else:
            final_status = self.map_stage_to_status(summary.application_stage)
        properties["Status"] = {
            "status": {"name": final_status}
        }
        
        # Last Communication Date
        comm_date = parse_date_for_notion(summary.received_datetime)
        if comm_date:
            properties["Last Communication Date"] = {
                "date": {"start": comm_date}
            }
        
        # Last Communication Notes
        if summary.subject:
            properties["Last Communication Notes"] = {
                "rich_text": [{"text": {"content": summary.subject[:2000]}}]
            }
        
        # Email IDs - merge with existing or use provided list
        if email_ids is not None:
            # Use provided email IDs list
            email_ids_str = ", ".join(email_ids) if email_ids else ""
        else:
            # Fetch existing and merge with new email ID
            existing_ids = self.get_email_ids_from_page(page_id)
            if summary.email_id:
                email_ids_str = self.merge_email_ids(existing_ids, summary.email_id)
            else:
                email_ids_str = ", ".join(existing_ids) if existing_ids else ""
        
        if email_ids_str:
            properties["Email IDs"] = {
                "rich_text": [{"text": {"content": email_ids_str}}]
            }
        
        # Application Date - use provided date or check if application_stage is "Application Submitted"
        if application_date:
            properties["Application Date"] = {
                "date": {"start": application_date}
            }
        elif summary.application_stage == "Application Submitted":
            app_date = parse_date_for_notion(summary.received_datetime)
            if app_date:
                properties["Application Date"] = {
                    "date": {"start": app_date}
                }
        
        # Update record
        url = f"https://api.notion.com/v1/pages/{page_id}"
        payload = {"properties": properties}
        
        try:
            response = requests.patch(url, headers=self.headers, json=payload)
            response.raise_for_status()
            return True
        except requests.RequestException as e:
            print(f"Warning: Failed to update application record: {str(e)}")
            if hasattr(e, 'response') and e.response is not None:
                try:
                    error_detail = e.response.text
                    print(f"Error details: {error_detail}")
                except:
                    pass
            return False
    
    def write_summaries(self, summaries: List[EmailSummary]) -> Dict[str, int]:
        """
        Batch write email summaries to Notion (creates new entries only)
        
        Args:
            summaries: List of EmailSummary objects
            
        Returns:
            Statistics dictionary with success and failure counts
        """
        stats = {
            "total": len(summaries),
            "success": 0,
            "failed": 0
        }
        
        for summary in summaries:
            # Ensure required fields (should already be set by extraction, but double-check)
            if not summary.company:
                summary.company = "Unknown Company"
            if not summary.role:
                summary.role = summary.subject[:100] if summary.subject else "Position"
            
            # Create application record
            application_id = self.create_job_application(summary)
            if application_id:
                stats["success"] += 1
                print(f"Success: Written {summary.company} - {summary.role or summary.subject[:30]}")
            else:
                stats["failed"] += 1
        
        return stats
