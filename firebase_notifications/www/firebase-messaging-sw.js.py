
import frappe

def get_context(context):
    # This prevents Frappe from wrapping the file in HTML
    frappe.flags.extension = 'js'
    
    # Fetch the config from the DB to make it dynamic
    settings = frappe.get_doc("FCM Settings", "FCM Settings")
    
    context.api_key = settings.api_key
    context.auth_domain = settings.auth_domain
    context.project_id = settings.project_id
    context.storage_bucket = settings.storage_bucket
    context.messaging_sender_id = settings.messaging_sender_id
    context.app_id = settings.app_id
