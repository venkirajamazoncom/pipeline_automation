import subprocess
import json
from utils.environment_detector import determine_environment_from_display_name, should_include_account_region

# Global socketio instance - will be set by analysis_service
socketio = None

def set_socketio(socketio_instance):
    """Set the socketio instance for logging."""
    global socketio
    socketio = socketio_instance

def emit_log(message, type='info'):
    """Emit log message to client"""
    if socketio:
        socketio.emit('log_message', {'message': message, 'type': type})

def get_pipeline_type(pipeline_name):
    """Determine if pipeline is NAWS or MAWS based on CloudFormation presence."""
    try:
        cmd = f"pipeline view --pipelineName '{pipeline_name}' --remote --json"
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        
        if result.returncode != 0:
            return "UNKNOWN"
        
        pipeline_data = json.loads(result.stdout)
        pipeline_json = json.dumps(pipeline_data).lower()
        
        pipeline_type = "NAWS" if "cloudformation" in pipeline_json else "MAWS"
        return pipeline_type
    except Exception:
        return "UNKNOWN"

def extract_pipeline_mappings(pipeline_info, pipeline_name):
    """Extract pipeline mappings from pipeline info using reference implementation."""
    if not pipeline_info:
        return []
    
    unique_mappings = {}
    targets = pipeline_info.get("targets", [])
    
    emit_log(f"Processing {len(targets)} targets")
    
    # Process DG targets (Deployment Groups) - Main logic for environment detection
    for target in targets:
        if target.get("type") == "DG":
            # PRIORITY 1: Get environment from target ID displayName (most reliable)
            target_id = target.get("id", {})
            environment = "UNKNOWN"
            
            if isinstance(target_id, dict) and "displayName" in target_id:
                id_display_name = target_id.get("displayName", "")
                if id_display_name:
                    env_from_id_display = determine_environment_from_display_name(id_display_name, debug=True)
                    if env_from_id_display != "UNKNOWN":
                        environment = env_from_id_display
                        emit_log(f"Found environment from DG target ID displayName: {environment} ('{id_display_name}')")
            
            # FALLBACK: Get environment from target displayName
            if environment == "UNKNOWN":
                display_name = target.get("displayName", "")
                if display_name:
                    env_from_display = determine_environment_from_display_name(display_name, debug=True)
                    if env_from_display != "UNKNOWN":
                        environment = env_from_display
                        emit_log(f"Found environment from DG target displayName: {environment} ('{display_name}')")
            
            # Process all subTargets with this environment
            sub_targets = target.get("subTargets", [])
            emit_log(f"Processing DG target with environment '{environment}' and {len(sub_targets)} subTargets")
            
            for sub_target in sub_targets:
                if sub_target.get("target", {}).get("type") == "CF":
                    stack_arn = sub_target.get("target", {}).get("id", {}).get("stackArn", "")
                    if stack_arn:
                        parts = stack_arn.split(":")
                        if len(parts) >= 5:
                            account = parts[4].zfill(12)  # Ensure account ID is 12 digits with leading zeros
                            region = parts[3]
                            role = "IibsAdminAccess-DO-NOT-DELETE"
                            
                            final_environment = environment
                            
                            # FALLBACK: If still unknown, try other methods
                            if final_environment == "UNKNOWN":
                                # Check tags for environment information
                                tags = sub_target.get("tags", {})
                                if isinstance(tags, dict):
                                    for key, value in tags.items():
                                        if key.lower() in ["environment", "env", "stage"]:
                                            final_environment = value.upper()
                                            emit_log(f"Found environment from subTarget tags: {final_environment}")
                                            break
                            
                            # Apply filtering based on environment and region
                            if should_include_account_region(final_environment, region, debug=True):
                                key = f"{region}:{account}:{final_environment}"
                                
                                if key not in unique_mappings:
                                    unique_mappings[key] = {
                                        "Pipeline": pipeline_name,
                                        "Environment": final_environment,
                                        "Region": region,
                                        "Account": account,
                                        "Role": role
                                    }
                                    emit_log(f"✓ Added DG mapping: {final_environment} - {region} - {account}", 'success')
                            else:
                                emit_log(f"Skipped DG mapping due to filtering: {final_environment} - {region}")
    
    # Process CF targets directly (CloudFormation) - for targets not in DG
    for target in targets:
        if target.get("type") == "CF":
            stack_arn = target.get("id", {}).get("stackArn", "")
            if stack_arn:
                parts = stack_arn.split(":")
                if len(parts) >= 5:
                    account = parts[4].zfill(12)
                    region = parts[3]
                    role = "IibsAdminAccess-DO-NOT-DELETE"
                    
                    # Environment detection for direct CF targets
                    environment = "UNKNOWN"
                    
                    # 1. Check displayName from CF target
                    display_name = target.get("displayName", "")
                    if display_name:
                        env_from_display = determine_environment_from_display_name(display_name, debug=True)
                        if env_from_display != "UNKNOWN":
                            environment = env_from_display
                            emit_log(f"Found environment from CF displayName: {environment}")
                    
                    # 2. Check displayName from target ID
                    if environment == "UNKNOWN":
                        target_id = target.get("id", {})
                        if isinstance(target_id, dict) and "displayName" in target_id:
                            id_display_name = target_id.get("displayName", "")
                            if id_display_name:
                                env_from_display = determine_environment_from_display_name(id_display_name, debug=True)
                                if env_from_display != "UNKNOWN":
                                    environment = env_from_display
                                    emit_log(f"Found environment from CF target ID displayName: {environment}")
                    
                    # Apply filtering based on environment and region
                    if should_include_account_region(environment, region, debug=True):
                        key = f"{region}:{account}:{environment}"
                        
                        if key not in unique_mappings:
                            unique_mappings[key] = {
                                "Pipeline": pipeline_name,
                                "Environment": environment,
                                "Region": region,
                                "Account": account,
                                "Role": role
                            }
                            emit_log(f"✓ Added CF mapping: {environment} - {region} - {account}", 'success')
                    else:
                        emit_log(f"Skipped CF mapping due to filtering: {environment} - {region}")
    
    mappings = list(unique_mappings.values())
    emit_log(f"Total mappings extracted: {len(mappings)}")
    return mappings
