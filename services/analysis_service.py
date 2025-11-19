import subprocess
import json
import threading
from models.pipeline_models import ROLLBACK_STATUSES
from services.pipeline_service import get_pipeline_type, extract_pipeline_mappings, set_socketio as set_pipeline_socketio
from services.excel_service import check_existing_pipeline_info, save_pipeline_mappings, create_stack_report
from services.aws_service import list_stacks, get_stack_error_message, get_rollback_root_cause, update_credentials
from services.resolution_service import ResolutionGenerator

# Global socketio instance - will be set by app.py
socketio = None

def set_socketio(socketio_instance):
    """Set the socketio instance for logging."""
    global socketio
    socketio = socketio_instance
    # Also set it for pipeline service
    set_pipeline_socketio(socketio_instance)

def get_failed_stage_details(pipeline_name):
    """Get detailed information about all failed stages from pipeline overview."""
    try:
        import sys
        import os
        sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from Api_test import PipelineAPIClient
        
        client = PipelineAPIClient()
        pipeline_data = client.get_pipeline_overview(pipeline_name)
        print(pipeline_data)
        if not pipeline_data:
            return []
            
        stages = pipeline_data.get('overviewPageInfo', {}).get('stages', [])
        failed_stages = []
        
        for stage in stages:
            stage_name = stage.get('name', '')
            workflows = stage.get('workflows', [])
            
            for workflow in workflows:
                display_status = workflow.get('displayStatus', '')
                if display_status == 'FAILED':
                    # Extract region and environment from stage name and target
                    region = "us-west-2"  # default from API base URL
                    environment = stage_name.lower()
                    
                    # Look for specific environment patterns
                    if 'beta' in environment:
                        environment = 'Beta'
                    elif 'gamma' in environment:
                        environment = 'Gamma'
                    elif 'prod' in environment:
                        environment = 'Prod'
                    elif 'onebox' in environment:
                        environment = 'OneBox'
                    else:
                        environment = stage_name
                    
                    failed_stages.append({
                        'region': region,
                        'stage': environment,
                        'workflow_name': workflow.get('name', ''),
                        'stage_name': stage_name
                    })
        
        return failed_stages
        
    except Exception as e:
        emit_log(f"Failed to get failed stage details: {str(e)}", "error")
        return []

def extract_region_and_stage_from_name(stage_name, description=""):
    """Extract region and stage/environment from stage name and description."""
    text = f"{stage_name} {description}".lower()
    
    # Extract region
    region = "us-west-2"  # default
    if "us-east-1" in text:
        region = "us-east-1"
    elif "us-west-2" in text:
        region = "us-west-2"
    elif "eu-west-1" in text:
        region = "eu-west-1"
    elif "ap-southeast-1" in text:
        region = "ap-southeast-1"
    
    # Extract stage/environment
    stage = "prod"  # default
    if "beta" in text:
        stage = "beta"
    elif "gamma" in text:
        stage = "gamma"
    elif "prod" in text:
        stage = "prod"
    elif "development" in text or "dev" in text:
        stage = "development"
    
    return {"region": region, "stage": stage}

def get_maws_region_info(pipeline_name, stage_name):
    """Get region and stage information for MAWS deployment failures."""
    try:
        # First try to get from failed stage details in pipeline overview
        failed_details = get_failed_stage_details(pipeline_name)
        if failed_details:
            # Extract unique stages and region
            stages = [detail['stage'] for detail in failed_details]
            region = failed_details[0]['region']
            
            if len(stages) == 1:
                stage_text = stages[0]
            else:
                stage_text = ", ".join(stages[:-1]) + " and " + stages[-1]
            
            return {
                'region': region,
                'stage': stage_text
            }
        
        # Fallback to stage name extraction
        if stage_name:
            return extract_region_and_stage_from_name(stage_name)
        
        # Final fallback
        return {"region": "us-west-2", "stage": "prod"}
        
    except Exception as e:
        emit_log(f"Failed to get MAWS region info: {str(e)}", "error")
        return {"region": "us-west-2", "stage": "prod"}

def emit_log(message, type='info'):
    """Emit log message to client"""
    if socketio:
        socketio.emit('log_message', {'message': message, 'type': type})

def analyze_pipeline_async(pipeline_name):
    """Analyze pipeline asynchronously with real-time updates."""
    try:
        emit_log(f"Starting analysis for pipeline: {pipeline_name}", "info")
        
        # Step 1: Check for failed stages first
        emit_log("Checking for failed stages...", "info")
        failed_stages = get_pipeline_failed_stages(pipeline_name)
        print(failed_stages)
        if failed_stages:
            emit_log(f"Found {len(failed_stages)} failed stages", "info")
            stage_reports = []
            
            for stage in failed_stages:
                stage_name = stage['stage_name']
                failure_type = stage['failure_type']
                target_type = stage['target_type']

                emit_log(f"Analyzing {failure_type}: {stage_name}", "info")
                
                if target_type in ['VS', 'BATS', 'PROMOTION', 'WORKFLOW']:  # Version Set, Packaging, or Workflow failure
                    # Check pipeline type for VS/BATS stages
                    pipeline_type = get_pipeline_type(pipeline_name)
                    
                    if target_type == 'VS':
                        stage_type = "Version Set"
                    elif target_type == "PROMOTION":
                        stage_type = "PROMOTION"
                    elif target_type == "WORKFLOW":
                        stage_type = "WORKFLOW"
                    else:
                        stage_type = "Packaging (BATS)"
                    
                    # Generate AI resolution using error logs
                    emit_log(f"Generating AI resolution for {stage_name}...", "info")
                    if stage_type == "PROMOTION":
                        resolution = "Manual conflict resolution is required to merge."
                    else:
                        resolution = get_stage_resolution(target_type, stage.get('error_logs', ''))
                    
                    report = {
                        'pipeline': pipeline_name,
                        'stage_name': stage_name,
                        'stage_type': stage_type,
                        'status': 'FAILED',
                        'failure_reason': stage['description'],
                        'error_logs': json.dumps(stage.get('error_logs', 'No error logs available'), indent=2) if isinstance(stage.get('error_logs'), dict) else stage.get('error_logs', 'No error logs available'),
                        'build_url': stage.get('build_url', ''),
                        'log_url': stage.get('log_url', ''),
                        'resolution': resolution
                    }
                    stage_reports.append(report)
                    
                elif target_type == 'CF':  # CloudFormation failure
                    emit_log(f"CloudFormation failure detected: {stage_name}", "info")
                    
                    # Extract stack details from description
                    description = stage['description']
                    stack_arn = None
                    
                    # Extract stack ARN from description
                    import re
                    arn_match = re.search(r'arn:aws:cloudformation:[^:]+:[^:]+:stack/[^/]+/[^\s]+', description)
                    if arn_match:
                        stack_arn = arn_match.group(0)
                        arn_parts = stack_arn.split(':')
                        if len(arn_parts) >= 5:
                            region = arn_parts[3]
                            account = arn_parts[4]
                            role = "IibsAdminAccess-DO-NOT-DELETE"
                            
                            emit_log(f"Getting CloudFormation stack error for {stage_name}...", "info")
                            
                            # Update credentials and get stack error
                            from services.aws_service import update_credentials, get_stack_error_message
                            if update_credentials(account, role):
                                stack_error = get_stack_error_message(account, region, role, stage_name)
                                resolution = get_stage_resolution('CF', stack_error)
                            else:
                                stack_error = description
                                resolution = "Failed to retrieve detailed stack error. Check CloudFormation console."
                    else:
                        stack_error = description
                        resolution = get_stage_resolution('CF', description)
                    
                    report = {
                        'pipeline': pipeline_name,
                        'stage_name': stage_name,
                        'stage_type': "CloudFormation",
                        'status': 'FAILED',
                        'failure_reason': description,
                        'error_logs': stack_error,
                        'build_url': stage.get('build_url', ''),
                        'log_url': stage.get('log_url', ''),
                        'resolution': resolution
                    }
                    stage_reports.append(report)
                    
                elif target_type == 'DG':  # Deployment Group failure
                    # Use existing NAWS/MAWS logic for deployment groups
                    emit_log(f"Deployment Group failure detected: {stage_name}", "info")
                    pipeline_type = get_pipeline_type(pipeline_name)
                    
                    if pipeline_type == "MAWS":
                        # Get region and stage info for MAWS failures
                        emit_log(f"Getting MAWS region info for {pipeline_name}, stage: {stage_name}", "info")
                        failed_details = get_failed_stage_details(pipeline_name)
                        emit_log(f"Failed stage details: {failed_details}", "info")
                        
                        failure_message = f"Pipeline {pipeline_name} failed in MAWS deployment group. We are working on it."
                        
                        report = {
                            'pipeline': pipeline_name,
                            'stage_name': stage_name,
                            'stage_type': 'MAWS Deployment',
                            'status': 'FAILED',
                            'failure_reason': failure_message,
                            'error_logs': json.dumps(stage.get('error_logs', 'MAWS deployment failure'), indent=2) if isinstance(stage.get('error_logs'), dict) else stage.get('error_logs', 'MAWS deployment failure'),
                            'build_url': stage.get('build_url', ''),
                            'resolution': 'MAWS deployment failed. Check MAWS deployment logs and configuration.',
                            'failed_stages': failed_details  # Add failed stages table data
                        }
                        stage_reports.append(report)
                    else:
                        # NAWS - proceed with existing stack analysis
                        emit_log("NAWS deployment detected - proceeding with stack analysis", "info")
                        return analyze_naws_stacks(pipeline_name)
            
            # Return stage analysis results
            socketio.emit('analysis_complete', {
                'pipeline_name': pipeline_name,
                'pipeline_type': pipeline_type,
                'stage_reports': stage_reports
            })
            return
        
        # No failed stages found - proceed with existing logic
        emit_log("No failed stages found, proceeding with pipeline deployment group failure analysis", "info")
        analyze_by_pipeline_type(pipeline_name)
        
    except Exception as e:
        emit_log(f"Analysis failed: {str(e)}", 'error')
        socketio.emit('analysis_complete', {
            'pipeline_name': pipeline_name,
            'error': str(e)
        })

def get_pipeline_failed_stages(pipeline_name):
    """Get failed stages using Api_test.py logic"""
    try:
        import sys
        import os
        sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from Api_test import get_pipeline_failed_stages as get_stages
        return get_stages(pipeline_name)
    except Exception as e:
        emit_log(f"Failed to get pipeline stages: {str(e)}", "error")
        return []

def get_stage_resolution(target_type, error_logs):
    """Get AI-powered resolution message based on stage type and error logs"""
    try:
        import json
        # Initialize resolution generator
        resolution_generator = ResolutionGenerator()
        
        # Convert error_logs to string if it's a dict
        if isinstance(error_logs, dict):
            error_logs_str = json.dumps(error_logs, indent=2)
        else:
            error_logs_str = str(error_logs)
        
        # Create context for the resolution
        if target_type == 'VS':
            context = f"Version Set failure with error logs: {error_logs_str}"
        elif target_type == 'BATS':
            context = f"Packaging (BATS) stage failure with error logs: {error_logs_str}"
        else:
            context = f"Stage failure with error logs: {error_logs_str}"
        
        # Get AI resolution
        resolution = resolution_generator.get_resolution(context)
        return resolution
        
    except Exception as e:
        # Fallback to static resolutions if AI fails
        static_resolutions = {
            'VS': 'Check version set configuration and dependencies. Review error logs for specific issues.',
            'BATS': 'Check packaging configuration and build dependencies. Review error logs for compilation or packaging issues.'
        }
        return static_resolutions.get(target_type, 'Review error logs and check stage configuration.')

def analyze_by_pipeline_type(pipeline_name):
    """Analyze pipeline by type (existing logic)"""
    # Check existing pipeline info first
    existing_mappings = check_existing_pipeline_info(pipeline_name)
    
    if existing_mappings:
        emit_log(f"Using existing mappings from pipeline_info.xlsx")
        mappings = []
        for key, mapping_data in existing_mappings.items():
            mappings.append({
                "Pipeline": pipeline_name,
                "Environment": mapping_data['environment'],
                "Region": mapping_data['region'],
                "Account": mapping_data['account'],
                "Role": mapping_data['role']
            })
    else:
        # Check pipeline type
        emit_log(f"Checking pipeline type for {pipeline_name}...")
        pipeline_type = get_pipeline_type(pipeline_name)
        emit_log(f"Pipeline type detected: {pipeline_type}")
        
        if pipeline_type == "MAWS":
            # Get region and stage info for MAWS failures
            emit_log(f"Getting MAWS region info for {pipeline_name} (general case)", "info")
            failed_details = get_failed_stage_details(pipeline_name)
            emit_log(f"Failed stage details: {failed_details}", "info")
            
            failure_message = f'Pipeline {pipeline_name} failed in MAWS deployment group. We are working on it.'
            
            socketio.emit('analysis_complete', {
                'pipeline_name': pipeline_name,
                'pipeline_type': 'MAWS Deployment',
                'message': failure_message,
                'failed_stages': failed_details  # Add failed stages table data
            })
            return
        
        # Continue with existing NAWS analysis logic...
        analyze_naws_stacks(pipeline_name)

def analyze_naws_stacks(pipeline_name):
    """Analyze NAWS stacks (existing stack analysis logic)"""
    try:
        # Check existing pipeline info first
        existing_mappings = check_existing_pipeline_info(pipeline_name)
        
        if existing_mappings:
            emit_log(f"Using existing mappings from pipeline_info.xlsx")
            mappings = []
            for key, mapping_data in existing_mappings.items():
                mappings.append({
                    "Pipeline": pipeline_name,
                    "Environment": mapping_data['environment'],
                    "Region": mapping_data['region'],
                    "Account": mapping_data['account'],
                    "Role": mapping_data['role']
                })
        else:
            # Get pipeline info and extract mappings
            emit_log("Retrieving pipeline information...")
            cmd = f"pipeline view --pipelineName '{pipeline_name}' --remote --json"
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            
            if result.returncode != 0:
                emit_log(f"Failed to get pipeline info: {result.stderr}", 'error')
                socketio.emit('analysis_complete', {
                    'pipeline_name': pipeline_name,
                    'error': 'Failed to retrieve pipeline information'
                })
                return
            
            pipeline_info = json.loads(result.stdout)
            emit_log("Extracting pipeline mappings...")
            mappings = extract_pipeline_mappings(pipeline_info, pipeline_name)
            emit_log(f"Found {len(mappings)} pipeline mappings")
            
            # Save mappings for future use
            if mappings:
                save_pipeline_mappings(pipeline_name, mappings)
                emit_log("✓ Pipeline mappings saved to Excel", 'success')
        
        # Initialize resolution generator
        resolution_generator = ResolutionGenerator()
        
        # Analyze stacks
        stack_reports = []
        
        for mapping in mappings:
            account = str(mapping['Account']).zfill(12)  # Ensure 12-digit account format
            region = mapping['Region']
            role = mapping['Role']
            environment = mapping['Environment']
            
            emit_log(f"Processing {environment} environment in {region}...")
            
            # Try default role first if not specified
            if not role or role == "":
                role = "IibsAdminAccess-DO-NOT-DELETE"
                mapping['Role'] = role
            
            # Check credentials and prompt for new role if needed
            emit_log(f"Updating credentials for account {account} with role {role}...")
            if not update_credentials(account, role):
                emit_log(f"✗ Credential update failed for account {account}", 'error')
                socketio.emit('credential_prompt', {
                    'account': account,
                    'region': region,
                    'current_role': role,
                    'pipeline': pipeline_name
                })
                return
            
            emit_log("✓ Credentials updated successfully", 'success')
            emit_log(f"Listing stacks in region {region}...")
            stacks = list_stacks(account, region, role)
            emit_log(f"Found {len(stacks)} failed/rollback stacks")
            
            for stack in stacks:
                stack_name = stack['StackName']
                stack_status = stack['StackStatus']
                
                emit_log(f"Analyzing stack: {stack_name} ({stack_status})")
                
                # Determine if it's a rollback or failed stack and get appropriate root cause
                if stack_status in ROLLBACK_STATUSES:
                    emit_log(f"Getting rollback root cause for {stack_name}...")
                    root_cause = get_rollback_root_cause(account, region, role, stack_name)
                else:
                    emit_log(f"Getting error details for {stack_name}...")
                    root_cause = get_stack_error_message(account, region, role, stack_name)
                
                # Get resolution from Q chat
                emit_log(f"Getting AI resolution for {stack_name}...")
                resolution = resolution_generator.get_resolution(root_cause)
                
                stack_reports.append({
                    'pipeline': pipeline_name,
                    'stack_name': stack_name,
                    'status': stack_status,
                    'environment': environment,
                    'region': region,
                    'account': account,
                    'root_cause': root_cause,
                    'resolution': resolution
                })
        
        # Create Excel file
        if stack_reports:
            emit_log("Generating Excel report...")
            excel_path = create_stack_report(pipeline_name, stack_reports)
            if excel_path:
                emit_log(f"✓ Excel report saved: {pipeline_name}_stack_report.xlsx", 'success')
        
        socketio.emit('analysis_complete', {
            'pipeline_name': pipeline_name,
            'pipeline_type': 'NAWS Deployment',
            'stack_reports': stack_reports
        })
        
    except Exception as e:
        emit_log(f"Analysis failed: {str(e)}", 'error')
        socketio.emit('analysis_complete', {
            'pipeline_name': pipeline_name,
            'error': str(e)
        })
            
        # Get pipeline info and extract mappings
        emit_log("Retrieving pipeline information...")
        cmd = f"pipeline view --pipelineName '{pipeline_name}' --remote --json"
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        
        if result.returncode != 0:
            emit_log(f"Failed to get pipeline info: {result.stderr}", 'error')
            socketio.emit('analysis_complete', {
                'pipeline_name': pipeline_name,
                'error': 'Failed to retrieve pipeline information'
            })
            return
        
        pipeline_info = json.loads(result.stdout)
        emit_log("Extracting pipeline mappings...")
        mappings = extract_pipeline_mappings(pipeline_info, pipeline_name)
        emit_log(f"Found {len(mappings)} pipeline mappings")
        
        # Save mappings for future use
        if mappings:
            save_pipeline_mappings(pipeline_name, mappings)
            emit_log("✓ Pipeline mappings saved to Excel", 'success')
        
        # Initialize resolution generator
        resolution_generator = ResolutionGenerator()
        
        # Analyze stacks
        stack_reports = []
        
        for mapping in mappings:
            account = str(mapping['Account']).zfill(12)  # Ensure 12-digit account format
            region = mapping['Region']
            role = mapping['Role']
            environment = mapping['Environment']
            
            emit_log(f"Processing {environment} environment in {region}...")
            
            # Try default role first if not specified
            if not role or role == "":
                role = "IibsAdminAccess-DO-NOT-DELETE"
                mapping['Role'] = role
            
            # Check credentials and prompt for new role if needed
            emit_log(f"Updating credentials for account {account} with role {role}...")
            if not update_credentials(account, role):
                emit_log(f"✗ Credential update failed for account {account}", 'error')
                socketio.emit('credential_prompt', {
                    'account': account,
                    'region': region,
                    'current_role': role,
                    'pipeline': pipeline_name
                })
                return
            
            emit_log("✓ Credentials updated successfully", 'success')
            emit_log(f"Listing stacks in region {region}...")
            stacks = list_stacks(account, region, role)
            emit_log(f"Found {len(stacks)} failed/rollback stacks")
            
            for stack in stacks:
                stack_name = stack['StackName']
                stack_status = stack['StackStatus']
                
                emit_log(f"Analyzing stack: {stack_name} ({stack_status})")
                
                # Determine if it's a rollback or failed stack and get appropriate root cause
                if stack_status in ROLLBACK_STATUSES:
                    emit_log(f"Getting rollback root cause for {stack_name}...")
                    root_cause = get_rollback_root_cause(account, region, role, stack_name)
                else:
                    emit_log(f"Getting error details for {stack_name}...")
                    root_cause = get_stack_error_message(account, region, role, stack_name)
                
                # Get resolution from Q chat
                emit_log(f"Getting AI resolution for {stack_name}...")
                resolution = resolution_generator.get_resolution(root_cause)
                
                stack_reports.append({
                    'pipeline': pipeline_name,
                    'stack_name': stack_name,
                    'status': stack_status,
                    'environment': environment,
                    'region': region,
                    'account': account,
                    'root_cause': root_cause,
                    'resolution': resolution
                })
        
        # Create Excel file
        if stack_reports:
            emit_log("Generating Excel report...")
            excel_path = create_stack_report(pipeline_name, stack_reports)
            if excel_path:
                emit_log(f"✓ Excel report saved: {pipeline_name}_stack_report.xlsx", 'success')
        
        socketio.emit('analysis_complete', {
            'pipeline_name': pipeline_name,
            'pipeline_type': 'NAWS Deployment',
            'stack_reports': stack_reports
        })
        
    except Exception as e:
        emit_log(f"Analysis failed: {str(e)}", 'error')
        socketio.emit('analysis_complete', {
            'pipeline_name': pipeline_name,
            'error': str(e)
        })

def start_analysis(pipeline_name):
    """Start pipeline analysis in background thread."""
    thread = threading.Thread(target=analyze_pipeline_async, args=(pipeline_name,))
    thread.daemon = True
    thread.start()
