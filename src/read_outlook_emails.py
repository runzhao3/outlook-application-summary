"""
Read all emails from Outlook Applications folder
Implemented using Microsoft Graph API
"""

from typing import List, Dict, Optional
from msal import PublicClientApplication
import requests

# Microsoft Graph API configuration
GRAPH_API_ENDPOINT = "https://graph.microsoft.com/v1.0"
SCOPES = ["Mail.Read"]  # Required permissions


class OutlookEmailReader:
    """Outlook email reader using Microsoft Graph API"""
    
    def __init__(self, tenant_id: str, client_id: str):
        """
        Initialize Outlook email reader
        
        Args:
            tenant_id: Azure AD tenant ID
            client_id: Application (client) ID
        
        Note: Accessing /me endpoint requires delegated authentication flow,
        therefore using device code flow (Public Client Flow) for authentication.
        Public Client Flow does not require client secret (CLIENT_SECRET)
        """
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.access_token = None
        
        # Accessing /me endpoint requires delegated authentication flow (device code flow)
        # Use PublicClientApplication to support device code flow, no client secret needed
        self.app = PublicClientApplication(
            client_id=client_id,
            authority=f"https://login.microsoftonline.com/{tenant_id}"
        )
    
    def authenticate(self) -> bool:
        """
        Authenticate and get access token
        Use delegated authentication flow to support /me endpoint
        
        Returns:
            bool: Whether authentication was successful
        """
        # First try to get token from cache
        accounts = self.app.get_accounts()
        if accounts:
            result = self.app.acquire_token_silent(SCOPES, account=accounts[0])
            if result and "access_token" in result:
                self.access_token = result["access_token"]
                return True
        
        # Use device code flow for delegated authentication (Public Client Flow)
        # Note: Accessing /me endpoint must use delegated authentication flow, no client secret needed
        print("\nStarting device code authentication flow...")
        
        try:
            flow = self.app.initiate_device_flow(scopes=SCOPES)
        except Exception as e:
            print(f"Error: Cannot start device code flow")
            print(f"Exception: {str(e)}")
            print("\nPossible causes:")
            print("1. Application is not configured to support public client in Azure Portal")
            print("2. Please check application configuration in Azure Portal")
            print("\nSolution:")
            print("In Azure Portal > App registrations > Your App > Authentication:")
            print("- Find 'Allow public client flows'")
            print("- Set to 'Yes'")
            print("- Click 'Save'")
            return False
        
        if "user_code" not in flow:
            error = flow.get('error', 'Unknown error')
            error_description = flow.get('error_description', '')
            print("Error: Cannot start device code flow")
            print(f"Error code: {error}")
            if error_description:
                print(f"Error details: {error_description}")
            
            if error == "authorization_pending" or "AADSTS" in str(error):
                print("\nPossible causes:")
                print("1. Application is not configured to support public client in Azure Portal")
                print("2. Need to enable 'Allow public client flows' in Azure Portal")
                print("\nSolution:")
                print("1. Go to Azure Portal > App registrations > Your App > Authentication")
                print("2. Find 'Allow public client flows' option")
                print("3. Set to 'Yes'")
                print("4. Click 'Save'")
            
            return False
        
        # Display code and URL for user to enter
        print("\n" + "="*60)
        print(flow["message"])
        print("="*60 + "\n")
        
        # Wait for user to complete device code authentication
        try:
            result = self.app.acquire_token_by_device_flow(flow)
        except Exception as e:
            print(f"Authentication process error: {str(e)}")
            return False
        
        if "access_token" in result:
            self.access_token = result["access_token"]
            return True
        else:
            error = result.get("error", "Unknown error")
            error_description = result.get("error_description", "")
            print(f"Authentication failed: {error}")
            if error_description:
                print(f"Error details: {error_description}")
            
            # Check if it's a configuration issue
            if "client_secret" in error_description.lower() or "client_assertion" in error_description.lower():
                print("\nWarning: Detected client secret related error")
                print("This might be because application is not configured to support public client flow")
                print("\nPlease follow these steps to fix:")
                print("1. Go to Azure Portal: https://portal.azure.com")
                print("2. Navigate to App registrations > Your App > Authentication")
                print("3. Find 'Allow public client flows'")
                print("4. Set to 'Yes'")
                print("5. Click 'Save'")
                print("6. Re-run this script")
            
            return False
    
    def get_folder_id_by_name(self, folder_name: str = "Applications") -> Optional[str]:
        """
        Get folder ID by folder name
        
        Args:
            folder_name: Folder name, default is "Applications"
            
        Returns:
            str: Folder ID, or None if not found
        """
        url = f"{GRAPH_API_ENDPOINT}/me/mailFolders"
        headers = {"Authorization": f"Bearer {self.access_token}"}
        
        response = requests.get(url, headers=headers)
        
        if response.status_code == 200:
            folders = response.json().get("value", [])
            for folder in folders:
                if folder.get("displayName") == folder_name:
                    return folder.get("id")
            
            print(f"Folder '{folder_name}' not found")
            print(f"Available folders: {[f.get('displayName') for f in folders]}")
            return None
        else:
            print(f"Failed to get folder list: {response.status_code} - {response.text}")
            return None
    
    def get_emails_from_folder(self, folder_id: str, max_results: int = 100) -> List[Dict]:
        """
        Get all emails from specified folder
        
        Args:
            folder_id: Folder ID
            max_results: Maximum number of results to return (default 100, can be adjusted)
            
        Returns:
            List[Dict]: List of emails
        """
        url = f"{GRAPH_API_ENDPOINT}/me/mailFolders/{folder_id}/messages"
        headers = {"Authorization": f"Bearer {self.access_token}"}
        params = {
            "$top": max_results,
            "$select": "id,subject,from,toRecipients,ccRecipients,bccRecipients,"
                      "receivedDateTime,body,bodyPreview,hasAttachments,importance,"
                      "isRead,conversationId,uniqueBody",
            "$orderby": "receivedDateTime desc"  # Sort by received time descending
        }
        
        all_emails = []
        next_link = url
        
        while next_link:
            # Check if we've reached the limit
            if len(all_emails) >= max_results:
                break
            
            response = requests.get(next_link if next_link == url else next_link, 
                                  headers=headers, 
                                  params=params if next_link == url else None)
            
            if response.status_code == 200:
                data = response.json()
                emails = data.get("value", [])
                
                # Only add emails up to max_results
                remaining = max_results - len(all_emails)
                if remaining > 0:
                    all_emails.extend(emails[:remaining])
                
                # Check if there's a next page and we haven't reached the limit
                next_link = data.get("@odata.nextLink") if len(all_emails) < max_results else None
                print(f"Retrieved {len(all_emails)}/{max_results} emails...")
            else:
                print(f"Failed to get emails: {response.status_code} - {response.text}")
                break
        
        return all_emails
    
    def get_email_content(self, email_id: str) -> Optional[Dict]:
        """
        Get detailed content of a specific email
        
        Args:
            email_id: Email ID
            
        Returns:
            Dict: Email detailed information
        """
        url = f"{GRAPH_API_ENDPOINT}/me/messages/{email_id}"
        headers = {"Authorization": f"Bearer {self.access_token}"}
        params = {
            "$select": "id,subject,from,toRecipients,ccRecipients,bccRecipients,"
                      "receivedDateTime,sentDateTime,body,bodyPreview,hasAttachments,"
                      "importance,isRead,conversationId,uniqueBody,attachments"
        }
        
        response = requests.get(url, headers=headers, params=params)
        
        if response.status_code == 200:
            return response.json()
        else:
            print(f"Failed to get email content: {response.status_code} - {response.text}")
            return None
