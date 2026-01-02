"""
Email summarization using OpenAI GPT-4o-mini
Extracts: company, role, location, application stage, sender/recipients, received time
"""

import re
import json
import html
from typing import Dict, Optional, List
from openai import OpenAI
from src.email_summary import EmailSummary


class EmailSummarizer:
    """Email summarizer using OpenAI API"""
    
    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-4o-mini"):
        """
        Initialize email summarizer
        
        Args:
            api_key: OpenAI API key (required if not set as environment variable)
            model: Model to use, default gpt-4o-mini
        """
        if api_key:
            self.client = OpenAI(api_key=api_key)
        else:
            # Let OpenAI read from environment variable OPENAI_API_KEY
            self.client = OpenAI()
        
        self.model = model
    
    def _is_automated_email(self, email_address: str, name: str) -> bool:
        """
        Check if email address appears to be automated/no-reply
        
        Args:
            email_address: Email address
            name: Name associated with email
            
        Returns:
            True if appears to be automated
        """
        if not email_address:
            return False
        
        email_lower = email_address.lower()
        name_lower = name.lower() if name else ""
        
        # Common automated email patterns
        automated_patterns = [
            "no-reply", "noreply", "no_reply",
            "donotreply", "do-not-reply", "do_not_reply",
            "automated", "automatic", "auto-reply",
            "mailer-daemon", "mailerdaemon",
            "notifications", "notification",
            "system", "support@", "help@",
            "noreply@", "no-reply@"
        ]
        
        # Check email address
        for pattern in automated_patterns:
            if pattern in email_lower:
                return True
        
        # Check name
        for pattern in automated_patterns:
            if pattern in name_lower:
                return True
        
        return False
    
    def extract_contacts_with_ai(self, email: Dict, user_email: Optional[str] = None) -> List[str]:
        """
        Extract real people contacts from email using AI to filter out automated emails
        
        Args:
            email: Email dictionary from Microsoft Graph API
            user_email: User's email address (for filtering)
            
        Returns:
            List of real people contact strings in format "Name <email>"
        """
        all_contacts = []
        
        # Collect all potential contacts
        from_info = email.get("from", {}).get("emailAddress", {})
        from_email = from_info.get("address", "")
        from_name = from_info.get("name", "")
        
        if from_email:
            if not user_email or from_email.lower() != user_email.lower():
                all_contacts.append((from_name, from_email))
        
        for recipient_list in [email.get("toRecipients", []), 
                               email.get("ccRecipients", []), 
                               email.get("bccRecipients", [])]:
            for recipient in recipient_list:
                email_address = recipient.get("emailAddress", {}).get("address", "")
                name = recipient.get("emailAddress", {}).get("name", "")
                if email_address:
                    if not user_email or email_address.lower() != user_email.lower():
                        all_contacts.append((name, email_address))
        
        # Filter out automated emails
        real_people = []
        for name, email_addr in all_contacts:
            if not self._is_automated_email(email_addr, name):
                real_people.append((name, email_addr))
        
        # Use AI to further identify real people if we have many contacts
        # or if there are automated emails mixed with real ones
        if len(all_contacts) > len(real_people) and len(real_people) == 0:
            # If all contacts were filtered out, use AI to identify actual people
            try:
                # Extract email content for context
                subject = email.get("subject", "")
                body_content = email.get("body", {}).get("content", "")
                unique_body = email.get("uniqueBody", {}).get("content", "")
                
                # Get clean text content
                raw_body = unique_body if unique_body else body_content
                clean_body = self._clean_html_to_text(raw_body)[:500]
                
                # Build prompt
                contacts_info = "\n".join([f"- {name if name else 'N/A'} ({email_addr})" 
                                          for name, email_addr in all_contacts])
                
                prompt = f"""Analyze the following email and identify which email addresses belong to real people (recruiters, hiring managers, HR representatives) versus automated systems.

Email Subject: {subject}
Email Content Preview: {clean_body[:300]}

Contacts in email:
{contacts_info}

Return a JSON list of email addresses that belong to REAL PEOPLE (not automated systems, not no-reply addresses).
Only include emails from actual human contacts like recruiters, hiring managers, HR representatives.
Return format: {{"real_people_emails": ["email1@domain.com", "email2@domain.com"]}}

If you cannot determine or there are no real people, return {{"real_people_emails": []}}."""

                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": "You are an assistant that identifies real people from automated email systems. Return only JSON."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.2,
                    max_tokens=200
                )
                
                import re
                result_text = response.choices[0].message.content.strip()
                result_text = re.sub(r'```json\s*', '', result_text)
                result_text = re.sub(r'```\s*', '', result_text)
                
                ai_result = json.loads(result_text)
                real_people_emails = set(ai_result.get("real_people_emails", []))
                
                # Filter contacts to only include AI-identified real people
                real_people = [(name, email_addr) for name, email_addr in all_contacts 
                              if email_addr.lower() in [e.lower() for e in real_people_emails]]
            except Exception:
                # On error, use the filtered list (without automated emails)
                pass
        
        # Format contacts
        formatted_contacts = []
        for name, email_addr in real_people:
            if name and email_addr:
                if email_addr.lower() in name.lower() or '@' in name:
                    formatted_contacts.append(name)
                else:
                    formatted_contacts.append(f"{name} <{email_addr}>")
            elif name:
                formatted_contacts.append(name)
            elif email_addr:
                formatted_contacts.append(email_addr)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_contacts = []
        for contact in formatted_contacts:
            if contact.lower() not in seen:
                seen.add(contact.lower())
                unique_contacts.append(contact)
        
        return unique_contacts
    
    def extract_static_info(self, email: Dict, user_email: Optional[str] = None) -> Dict:
        """
        Extract static information from email (no AI needed)
        
        Args:
            email: Email dictionary from Microsoft Graph API
            user_email: User's email address (for filtering sender/recipients)
            
        Returns:
            Dict: Statically extracted information
        """
        # Extract received time
        received_datetime = email.get("receivedDateTime", "")
        
        # Extract real people contacts using AI-enhanced extraction
        real_contacts = self.extract_contacts_with_ai(email, user_email)
        
        # Split into sender and recipients
        sender = None
        recipients = None
        
        if real_contacts:
            # First contact is usually the sender (if it's in the from field)
            from_info = email.get("from", {}).get("emailAddress", {})
            from_email = from_info.get("address", "")
            from_name = from_info.get("name", "")
            
            # Find sender in real_contacts
            for contact in real_contacts:
                if from_email and from_email in contact:
                    sender = contact
                    break
            
            # If sender not found, use first contact as sender
            if not sender and real_contacts:
                sender = real_contacts[0]
            
            # Remaining contacts are recipients
            if sender and real_contacts:
                recipients_list = [c for c in real_contacts if c != sender]
                recipients = recipients_list if recipients_list else None
            elif not sender and len(real_contacts) > 1:
                recipients = real_contacts[1:] if len(real_contacts) > 1 else None
        
        return {
            "received_datetime": received_datetime,
            "sender": sender,
            "recipients": recipients if recipients else None
        }
    
    def infer_company_from_sender(self, email: Dict) -> Optional[str]:
        """
        Infer company name from sender information (as fallback)
        
        Args:
            email: Email dictionary
            
        Returns:
            str: Inferred company name, or None if cannot infer
        """
        from_info = email.get("from", {}).get("emailAddress", {})
        sender_name = from_info.get("name", "").lower()
        sender_email = from_info.get("address", "").lower()
        
        # Infer from email domain
        domain_company_map = {
            "homedepot": "The Home Depot",
            "pwc.com": "PwC",
            "adobe.com": "Adobe",
            "disney": "The Walt Disney Company",
            "sproutsocial": "Sprout Social",
            "stubhub": "StubHub",
            "servicenow": "ServiceNow",
            "amex": "American Express",
            "greenhouse": None,  # This is a recruiting system, need to infer from other info
        }
        
        for keyword, company in domain_company_map.items():
            if keyword in sender_email:
                return company
        
        # Infer from sender name
        if "homedepot" in sender_name or "home depot" in sender_name:
            return "The Home Depot"
        if "pwc" in sender_name or "pricewaterhouse" in sender_name:
            return "PwC"
        if "adobe" in sender_name:
            return "Adobe"
        if "disney" in sender_name:
            return "The Walt Disney Company"
        if "activision" in sender_name or "abk" in sender_name:
            return "Activision Blizzard King"
        
        return None
    
    def _clean_html_to_text(self, html_content: str) -> str:
        """
        Convert HTML content to plain text by removing all tags and cleaning up
        
        Args:
            html_content: Raw HTML content string
            
        Returns:
            Plain text content
        """
        if not html_content:
            return ""
        
        text = html_content
        
        # Remove script and style tags with their content (case insensitive)
        text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
        
        # Convert common block-level break tags to newlines before removing tags
        text = re.sub(r'<br\s*/?>', '\n', text, flags=re.IGNORECASE)
        text = re.sub(r'</p>', '\n', text, flags=re.IGNORECASE)
        text = re.sub(r'</div>', '\n', text, flags=re.IGNORECASE)
        text = re.sub(r'</li>', '\n', text, flags=re.IGNORECASE)
        
        # Remove all remaining HTML tags
        text = re.sub(r'<[^>]+>', ' ', text)
        
        # Decode HTML entities (e.g., &nbsp;, &lt;, &amp;, etc.)
        text = html.unescape(text)
        
        # Clean up whitespace: normalize multiple spaces/newlines
        text = re.sub(r'[ \t]+', ' ', text)  # Multiple spaces/tabs to single space
        text = re.sub(r'\n\s*\n+', '\n\n', text)  # Multiple newlines to max 2
        text = re.sub(r'[ \t]*\n[ \t]*', '\n', text)  # Clean up spaces around newlines
        
        # Remove leading/trailing whitespace from each line
        lines = [line.strip() for line in text.split('\n')]
        text = '\n'.join(line for line in lines if line)  # Remove empty lines
        
        return text.strip()
    
    def summarize_with_ai(self, email: Dict) -> Dict:
        """
        Summarize email using AI, extract company, role, location, application stage
        
        Args:
            email: Email dictionary
            
        Returns:
            Dict: AI-extracted information
        """
        # Build email content
        subject = email.get("subject", "")
        body_content = email.get("body", {}).get("content", "")
        unique_body = email.get("uniqueBody", {}).get("content", "")
        body_preview = email.get("bodyPreview", "")
        
        # Prefer uniqueBody (cleanest, removes reply history), then body, finally bodyPreview
        if unique_body:
            raw_text = unique_body
        elif body_content:
            raw_text = body_content
        elif body_preview:
            # bodyPreview is usually already plain text, but clean it anyway
            raw_text = body_preview
        else:
            raw_text = ""
        
        # Clean HTML to plain text
        email_text = self._clean_html_to_text(raw_text)
        
        # Limit length for AI processing (after cleaning, so we get meaningful content)
        if len(email_text) > 2000:
            email_text = email_text[:2000]
        
        # Get sender information for assistance
        from_info = email.get("from", {}).get("emailAddress", {})
        sender_name = from_info.get("name", "")
        sender_email = from_info.get("address", "")
        
        # Build prompt - emphasize that company and role must always be extracted
        prompt = f"""Please carefully analyze the following job application-related email and extract structured information.

Email Subject: {subject}
Sender: {sender_name} ({sender_email})
Email Content: {email_text[:1500]}

IMPORTANT: Every email must have company and role information extracted. Use all available clues:
- Extract from email subject, content, sender domain, or sender name
- If email is from a recruiting system, extract the actual company name mentioned in the email
- For role, use job title from subject or content, or infer from context
- Never return null for both company and role - at least one must have a value

Please extract the following information and return in JSON format:

1. company (company name) - REQUIRED, must not be null:
   - Extract company name from email content, subject, or sender information
   - If email is sent by recruiting systems (e.g., Workday, Greenhouse, Lever), extract the actual company name from email content
   - If company name is not explicit, infer from sender domain (e.g., "pwc.com" -> "PwC", "adobe.com" -> "Adobe")
   - If truly unknown, use sender email domain as fallback

2. role (job title) - REQUIRED, must not be null:
   - Extract complete job title from email subject or content
   - Include job level (e.g., Associate, Intern, Manager, etc.) if mentioned
   - If no specific role mentioned, infer from context or use subject keywords
   - If truly unknown, use "Position" or extract from subject

3. location (work location) - Optional:
   - Extract city name or location information
   - Can be specific city (e.g., Shenzhen, San Jose) or work type (e.g., Remote, Onsite, Hybrid)
   - Return null if not available

4. application_stage (application stage) - Optional:
   - Determine application stage based on email content and subject
   - Common stages include:
     * "Application Submitted": Confirmation of received application, "Thank you for applying", "Application received"
     * "Interview Invitation": Interview invitation, "Interview scheduled"
     * "Interview Arrangement": Coordinating interview time, "reschedule", "availability"
     * "Rejection": "not move forward", "unfortunately", "regret to inform", "decided not to move forward"
     * "Offer": "offer", "congratulations on your offer"
     * "Status Update": "update on your application", "status update"
   - If email clearly states "decided not to move forward" or similar rejection language, must mark as "Rejection"
   - If email subject contains "Thank you for applying" or "Application received", usually "Application Submitted"
   - Return null if stage is unclear

Return format (return only JSON, no other text):
{{
    "company": "company name (never null - use domain or sender info if needed)",
    "role": "job title (never null - use subject or 'Position' if needed)",
    "location": "location or null",
    "application_stage": "application stage (one of: Application Submitted, Interview Invitation, Interview Arrangement, Rejection, Offer, Status Update) or null"
}}"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a professional job application email analysis assistant, skilled at extracting structured information from emails. Return only JSON format data."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.2,
                max_tokens=300
            )
            
            result_text = response.choices[0].message.content.strip()
            
            # Try to parse JSON (may contain markdown code blocks)
            result_text = re.sub(r'```json\s*', '', result_text)
            result_text = re.sub(r'```\s*', '', result_text)
            result_text = result_text.strip()
            
            try:
                ai_result = json.loads(result_text)
            except json.JSONDecodeError:
                # If parsing fails, try to extract JSON part
                json_match = re.search(r'\{[^}]+\}', result_text)
                if json_match:
                    ai_result = json.loads(json_match.group())
                else:
                    ai_result = {
                        "company": None,
                        "role": None,
                        "location": None,
                        "application_stage": None
                    }
            
            return ai_result
            
        except Exception as e:
            # Return empty result on error
            return {
                "company": None,
                "role": None,
                "location": None,
                "application_stage": None
            }
    
    def summarize_email(self, email: Dict, user_email: Optional[str] = None) -> EmailSummary:
        """
        Summarize a single email, return EmailSummary object
        
        Args:
            email: Email dictionary from Microsoft Graph API
            user_email: User's email address (for filtering)
            
        Returns:
            EmailSummary: Complete summary information
        """
        # Extract static information
        static_info = self.extract_static_info(email, user_email)
        
        # Extract AI information
        ai_info = self.summarize_with_ai(email)
        
        # Ensure company is always set - use fallbacks
        if not ai_info.get("company"):
            inferred_company = self.infer_company_from_sender(email)
            if inferred_company:
                ai_info["company"] = inferred_company
            else:
                # Last resort: use sender domain
                from_info = email.get("from", {}).get("emailAddress", {})
                sender_email = from_info.get("address", "")
                if sender_email and "@" in sender_email:
                    domain = sender_email.split("@")[1].split(".")[0]
                    # Capitalize first letter
                    ai_info["company"] = domain.capitalize() if domain else "Unknown Company"
                else:
                    ai_info["company"] = "Unknown Company"
        
        # Ensure role is always set - use fallbacks
        if not ai_info.get("role"):
            # Extract from subject as fallback
            subject = email.get("subject", "")
            if subject:
                # Try to extract role-like keywords from subject
                # Remove common prefixes/suffixes
                role = subject.strip()
                # Remove common email prefixes
                for prefix in ["RE:", "FWD:", "FW:", "Re:", "Fwd:", "Fw:"]:
                    if role.startswith(prefix):
                        role = role[len(prefix):].strip()
                # Use first part of subject (before any special chars)
                role = role.split(" - ")[0].split(" at ")[0].split("|")[0].strip()
                # Limit length
                if len(role) > 100:
                    role = role[:100]
                ai_info["role"] = role if role else "Position"
            else:
                ai_info["role"] = "Position"
        
        # Merge results (AI-extracted information takes priority)
        summary_dict = {
            **static_info,
            **ai_info,
            "subject": email.get("subject", ""),
            "email_id": email.get("id", "")
        }
        
        # Create and return EmailSummary object
        return EmailSummary.from_dict(summary_dict)
