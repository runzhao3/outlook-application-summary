#!/usr/bin/env python3
"""
Main integration script to process Outlook emails and sync to Notion
Combines: email reading, summarization, deduplication, and Notion sync
"""

import os
import sys
import argparse
from typing import List, Optional
from dotenv import load_dotenv

# Load environment variables from .env file
try:
    load_dotenv()
except Exception:
    # .env file might not be accessible, continue with environment variables
    pass

from src.read_outlook_emails import OutlookEmailReader
from src.summarize_emails import EmailSummarizer
from src.notion_writer import NotionWriter
from src.deduplicate import EmailDeduplicator, ApplicationEntry
from src.email_summary import EmailSummary
from src.cache import EmailCache


def get_user_email(reader: OutlookEmailReader) -> Optional[str]:
    """
    Get user's email address from Microsoft Graph API
    
    Args:
        reader: OutlookEmailReader instance (must be authenticated)
        
    Returns:
        User's email address or None
    """
    import requests
    from src.read_outlook_emails import GRAPH_API_ENDPOINT
    
    url = f"{GRAPH_API_ENDPOINT}/me"
    headers = {"Authorization": f"Bearer {reader.access_token}"}
    
    try:
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            user_data = response.json()
            return user_data.get("mail") or user_data.get("userPrincipalName")
    except Exception as e:
        print(f"Warning: Could not fetch user email: {e}")
    
    return None


def main():
    """Main processing function"""
    parser = argparse.ArgumentParser(
        description="Process Outlook emails and sync to Notion",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process 10 emails
  python scripts/process_emails.py --limit 10
  
  # Process all emails (default: 100)
  python scripts/process_emails.py
  
  # Process emails from a specific folder
  python scripts/process_emails.py --folder "Applications" --limit 20
        """
    )
    
    parser.add_argument(
        "--limit",
        type=int,
        default=100,
        help="Maximum number of emails to process (default: 100)"
    )
    
    parser.add_argument(
        "--folder",
        type=str,
        default="Applications",
        help="Outlook folder name to read emails from (default: 'Applications')"
    )
    
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run without writing to Notion (for testing)"
    )
    
    args = parser.parse_args()
    
    # Step 1: Load environment variables
    print("=" * 60)
    print("Outlook Application Summary - Email Processing")
    print("=" * 60)
    
    tenant_id = os.getenv("TENANT_ID")
    client_id = os.getenv("CLIENT_ID")
    user_email = os.getenv("USER_EMAIL")  # Optional
    
    if not tenant_id or not client_id:
        print("Error: TENANT_ID and CLIENT_ID must be set as environment variables")
        print("Please check your .env file or environment configuration")
        sys.exit(1)
    
    # Step 2: Authenticate with Outlook and read emails
    print("\n[Step 1/4] Authenticating with Outlook...")
    reader = OutlookEmailReader(tenant_id, client_id)
    
    if not reader.authenticate():
        print("Error: Authentication failed")
        sys.exit(1)
    
    print("Authentication successful!")
    
    # Get user email if not provided
    if not user_email:
        print("Fetching user email address...")
        user_email = get_user_email(reader)
        if user_email:
            print(f"Found user email: {user_email}")
    
    # Find Applications folder
    print(f"\n[Step 2/4] Finding '{args.folder}' folder...")
    folder_id = reader.get_folder_id_by_name(args.folder)
    if not folder_id:
        print(f"Error: Folder '{args.folder}' not found")
        sys.exit(1)
    
    print(f"Folder found: {folder_id}")
    
    # Initialize cache
    cache = EmailCache()
    cache_stats = cache.get_cache_stats()
    print(f"Cache: {cache_stats['cached_emails']} emails, {cache_stats['cached_summaries']} summaries")
    
    # ============================================================
    # STAGE 1 → STAGE 2: Fetch emails from Outlook and cache them
    # ============================================================
    print(f"\n[Stage 1→2] Fetching emails from Outlook...")
    emails = reader.get_emails_from_folder(folder_id, max_results=args.limit)
    
    if not emails:
        print("No emails found in the folder")
        sys.exit(0)
    
    print(f"Retrieved {len(emails)} emails from Outlook")
    
    # Stage 2: Cache emails that aren't cached yet
    emails_to_cache = [e for e in emails if e.get("id") and not cache.has_email(e.get("id"))]
    if emails_to_cache:
        print(f"  Caching {len(emails_to_cache)} new emails...")
        for email in emails_to_cache:
            cache.save_email(email)
        print(f"  Cached {len(emails_to_cache)} emails")
    else:
        print(f"  All {len(emails)} emails already cached")
    
    # Load all emails from cache (prefer cached versions)
    all_cached_emails = []
    for email in emails:
        email_id = email.get("id")
        if email_id:
            cached_email = cache.get_email(email_id) or email
            all_cached_emails.append(cached_email)
    
    print(f"  Loaded {len(all_cached_emails)} emails (from cache where available)")
    
    # ============================================================
    # STAGE 2 → STAGE 3: Summarize emails using cache
    # ============================================================
    print(f"\n[Stage 2→3] Summarizing emails...")
    summarizer = EmailSummarizer()
    
    # Filter emails that need summarization
    emails_to_summarize = [e for e in all_cached_emails if e.get("id") and not cache.has_summary(e.get("id"))]
    
    if emails_to_summarize:
        print(f"  Summarizing {len(emails_to_summarize)} emails using OpenAI...")
        for i, email in enumerate(emails_to_summarize, 1):
            email_id = email.get("id", "")
            email_subject = email.get("subject", "No Subject")[:50]
            
            print(f"    Processing {i}/{len(emails_to_summarize)}: {email_subject}...")
            
            try:
                summary = summarizer.summarize_email(email, user_email)
                cache.save_summary(summary)
                print(f"      Summarized successfully")
            except Exception as e:
                print(f"      Warning: Failed to summarize email: {e}")
                continue
        print(f"  Summarized {len(emails_to_summarize)} emails")
    else:
        print(f"  All emails already summarized (using cache)")
    
    # Load all summaries from cache
    all_summaries = []
    for email in all_cached_emails:
        email_id = email.get("id")
        if email_id:
            cached_summary = cache.get_summary(email_id)
            if cached_summary:
                all_summaries.append(cached_summary)
            else:
                print(f"  Warning: Email {email_id} has no summary cache")
    
    print(f"  Loaded {len(all_summaries)} summaries (from cache)")
    
    # Ensure all summaries have required fields
    for summary in all_summaries:
        if not summary.company:
            summary.company = "Unknown Company"
        if not summary.role:
            summary.role = summary.subject[:100] if summary.subject else "Position"
    
    valid_summaries = all_summaries
    print(f"  Processing {len(valid_summaries)} valid summaries")
    
    # ============================================================
    # STAGE 3 → STAGE 4: Sync to Notion (filter by synced email IDs)
    # ============================================================
    print(f"\n[Stage 3→4] Preparing to sync to Notion...")
    
    notion_writer = None
    synced_email_ids = set()  # Track all email IDs already synced to Notion
    
    if not args.dry_run:
        try:
            notion_writer = NotionWriter()
            notion_entries = notion_writer.fetch_all_applications()
            print(f"  Found {len(notion_entries)} existing entries in Notion")
            
            # Collect all email IDs that are already synced to Notion
            for notion_entry in notion_entries:
                entry_email_ids = notion_entry.get("email_ids", [])
                if entry_email_ids:
                    synced_email_ids.update(entry_email_ids)
            
            print(f"  Found {len(synced_email_ids)} email IDs already synced to Notion")
            
        except Exception as e:
            print(f"Warning: Failed to fetch Notion entries: {e}")
            print("Will create all entries as new")
            notion_writer = NotionWriter()
    else:
        print("  Dry-run mode: Skipping Notion fetch")
    
    # Filter summaries to only those not yet synced
    summaries_to_sync = [s for s in valid_summaries if s.email_id not in synced_email_ids]
    already_synced_count = len(valid_summaries) - len(summaries_to_sync)
    
    if already_synced_count > 0:
        print(f"  {already_synced_count} summaries already synced (skipped)")
    
    if not summaries_to_sync:
        print("  No new summaries to sync - all already in Notion")
        sys.exit(0)
    
    print(f"  {len(summaries_to_sync)} summaries need to be synced")
    
    # Fetch existing entries for deduplication
    existing_entries = []
    if not args.dry_run and notion_writer:
        try:
            notion_entries = notion_writer.fetch_all_applications()
            deduplicator = EmailDeduplicator()
            for notion_entry in notion_entries:
                try:
                    company_id = notion_entry.get("company_id")
                    if not company_id:
                        continue
                    
                    company_name = notion_writer.fetch_company_name(company_id)
                    if not company_name:
                        continue
                    
                    entry = EmailDeduplicator.from_notion_entry(notion_entry, company_name)
                    existing_entries.append(entry)
                except Exception as e:
                    continue
        except Exception:
            pass
    
    # Deduplicate and aggregate summaries to sync
    print(f"\n  Deduplicating {len(summaries_to_sync)} summaries...")
    deduplicator = EmailDeduplicator()
    
    aggregated_entries, new_application_emails = deduplicator.aggregate_emails(
        summaries_to_sync,
        existing_entries if existing_entries else None
    )
    
    print(f"  Aggregated into {len(aggregated_entries)} application entries")
    print(f"    - {len(new_application_emails)} new applications to create")
    print(f"    - {len(aggregated_entries) - len(new_application_emails)} existing applications to update")
    
    # ============================================================
    # STAGE 4: Write to Notion
    # ============================================================
    if args.dry_run:
        print(f"\n[DRY RUN] Would sync {len(aggregated_entries)} entries to Notion")
        print("\nSummary of entries:")
        for entry in aggregated_entries[:10]:  # Show first 10
            print(f"  - {entry.company} | {entry.role} | Status: {entry.status} | Emails: {len(entry.email_ids)}")
        if len(aggregated_entries) > 10:
            print(f"  ... and {len(aggregated_entries) - 10} more")
        print("\nRun without --dry-run to actually write to Notion")
    else:
        print(f"\n[Stage 4] Syncing to Notion...")
        
        created_count = 0
        updated_count = 0
        failed_count = 0
        
        for entry in aggregated_entries:
            if entry.notion_page_id:
                # Update existing entry
                status = entry.status or "Applied"
                print(f"  Updating: {entry.company} - {entry.role} (Status: {status}, {len(entry.email_ids)} emails)")
                
                # Get company ID
                company_id = None
                if entry.company:
                    company_id = notion_writer.find_or_create_company(entry.company, entry.location)
                
                # Convert ApplicationEntry to EmailSummary for the last email
                # But pass all email IDs to update
                summary = entry.to_email_summary()
                
                success = notion_writer.update_job_application(
                    entry.notion_page_id,
                    summary,
                    company_id,
                    status=status,
                    application_date=entry.application_date,
                    email_ids=entry.email_ids  # Pass all email IDs to update
                )
                
                if success:
                    updated_count += 1
                    print(f"    Updated successfully")
                else:
                    failed_count += 1
                    print(f"    Failed to update")
            else:
                # Create new entry
                status = entry.status or "Applied"
                print(f"  Creating: {entry.company} - {entry.role} (Status: {status}, {len(entry.email_ids)} emails)")
                
                # Get company ID
                company_id = None
                if entry.company:
                    company_id = notion_writer.find_or_create_company(entry.company, entry.location)
                
                # For new entries, use the aggregated summary
                summary = entry.to_email_summary()
                
                application_id = notion_writer.create_job_application(
                    summary,
                    company_id,
                    status=status,
                    application_date=entry.application_date,
                    email_ids=entry.email_ids  # Pass all email IDs for the entry
                )
                
                if application_id:
                    created_count += 1
                    entry.notion_page_id = application_id
                    print(f"    Created successfully")
                else:
                    failed_count += 1
                    print(f"    Failed to create")
        
        # Print summary
        print("\n" + "=" * 60)
        print("Processing Complete!")
        print("=" * 60)
        print(f"Stage 1: Fetched {len(emails)} emails from Outlook")
        print(f"Stage 2: Cached {len(all_cached_emails)} emails")
        print(f"Stage 3: Summarized {len(all_summaries)} emails")
        print(f"Stage 4: Synced {created_count + updated_count} entries to Notion")
        print(f"  - Created: {created_count}")
        print(f"  - Updated: {updated_count}")
        print(f"  - Failed: {failed_count}")
        print("=" * 60)


if __name__ == "__main__":
    main()

