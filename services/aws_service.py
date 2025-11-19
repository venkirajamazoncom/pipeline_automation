import subprocess
import boto3
from models.pipeline_models import FAILED_STATUSES, ROLLBACK_STATUSES

def update_credentials(account_id, role):
    """Update AWS credentials using ada."""
    try:
        cmd = f'ada credentials update --account {account_id} --role {role} --provider=conduit --profile default --once'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return result.returncode == 0
    except Exception:
        try:
            cmd = 'ada credentials update --account=531893900102 --provider=conduit --role=IibsAdminAccess-DO-NOT-DELETE --once'
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            return result.returncode == 0
        except Exception:
            return False

def list_stacks(account_id, region, role):
    """List CloudFormation stacks for a given account and region."""
    if not update_credentials(account_id, role):
        return []
    
    try:
        cf_client = boto3.Session(profile_name='default', region_name=region).client("cloudformation")
        
        # Include all relevant stack statuses
        stack_status_filter = [
            'CREATE_IN_PROGRESS', 'CREATE_FAILED', 'CREATE_COMPLETE',
            'ROLLBACK_IN_PROGRESS', 'ROLLBACK_FAILED', 'ROLLBACK_COMPLETE',
            'DELETE_IN_PROGRESS', 'DELETE_FAILED',
            'UPDATE_IN_PROGRESS', 'UPDATE_COMPLETE_CLEANUP_IN_PROGRESS',
            'UPDATE_COMPLETE', 'UPDATE_ROLLBACK_IN_PROGRESS',
            'UPDATE_ROLLBACK_FAILED', 'UPDATE_ROLLBACK_COMPLETE_CLEANUP_IN_PROGRESS',
            'UPDATE_ROLLBACK_COMPLETE', 'REVIEW_IN_PROGRESS',
            'IMPORT_IN_PROGRESS', 'IMPORT_COMPLETE', 'IMPORT_ROLLBACK_IN_PROGRESS',
            'IMPORT_ROLLBACK_FAILED', 'IMPORT_ROLLBACK_COMPLETE'
        ]
        
        all_stacks = []
        next_token = None
        
        while True:
            params = {'StackStatusFilter': stack_status_filter}
            if next_token:
                params['NextToken'] = next_token
                
            response = cf_client.list_stacks(**params)
            all_stacks.extend(response.get("StackSummaries", []))
            
            next_token = response.get("NextToken")
            if not next_token:
                break
        
        # Filter for failed and rollback stacks only
        filtered_stacks = []
        for stack in all_stacks:
            status = stack['StackStatus']
            if status in FAILED_STATUSES or status in ROLLBACK_STATUSES:
                filtered_stacks.append(stack)
        
        return filtered_stacks
    except Exception:
        return []

def get_stack_error_message(account_id, region, role, stack_name):
    """Get the root cause error message for a failed stack."""
    try:
        if not update_credentials(account_id, role):
            return "Failed to update credentials"
        
        cf_client = boto3.Session(profile_name='default', region_name=region).client("cloudformation")
        
        # Get all stack events with pagination
        events = []
        next_token = None
        
        while True:
            params = {'StackName': stack_name}
            if next_token:
                params['NextToken'] = next_token
                
            response = cf_client.describe_stack_events(**params)
            events.extend(response.get("StackEvents", []))
            
            next_token = response.get("NextToken")
            if not next_token:
                break
        
        # Sort events by timestamp (oldest first) to find the root cause
        events.sort(key=lambda x: x.get('Timestamp'))
        
        # Find the first failure event that caused the stack to fail
        for event in events:
            status = event.get('ResourceStatus', '')
            reason = event.get('ResourceStatusReason', '')
            
            if 'FAILED' in status and reason:
                resource = event.get('LogicalResourceId', 'Unknown')
                return f"Resource '{resource}' failed with status '{status}': {reason}"
        
        return "No specific root cause found in stack events"
    except Exception as e:
        return f"Error retrieving stack events: {str(e)}"

def get_rollback_root_cause(account_id, region, role, stack_name):
    """Get the root cause description for rollback status stacks."""
    try:
        if not update_credentials(account_id, role):
            return "Failed to update credentials"
        
        cf_client = boto3.Session(profile_name='default', region_name=region).client("cloudformation")
        
        # Get stack events with pagination
        events = []
        next_token = None
        
        while True:
            params = {'StackName': stack_name}
            if next_token:
                params['NextToken'] = next_token
                
            response = cf_client.describe_stack_events(**params)
            events.extend(response.get("StackEvents", []))
            
            next_token = response.get("NextToken")
            if not next_token:
                break
        
        # Sort events by timestamp (newest first) to find the most recent failure
        events.sort(key=lambda x: x.get('Timestamp'), reverse=True)
        
        # Look for the original failure that triggered the rollback
        for event in events:
            status = event.get('ResourceStatus', '')
            reason = event.get('ResourceStatusReason', '')
            
            # Look for CREATE_FAILED or UPDATE_FAILED events that triggered rollback
            if status in ['CREATE_FAILED', 'UPDATE_FAILED'] and reason:
                # Skip generic cancellation messages
                if 'cancelled' in reason.lower():
                    continue
                    
                # Return the first meaningful error immediately
                return f"Resource '{event.get('LogicalResourceId', 'Unknown')}' failed with status '{status}': {reason}"
        
        return "No specific root cause found for rollback"
    except Exception as e:
        return f"Error retrieving rollback root cause: {str(e)}"
