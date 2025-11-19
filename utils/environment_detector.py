from models.pipeline_models import ENVIRONMENT_KEYWORDS

def determine_environment_from_display_name(display_name, debug=False):
    """Determine environment from displayName field."""
    if not display_name:
        return "UNKNOWN"
    
    display_lower = display_name.lower()
    
    # Check each environment in order (most specific first)
    for env_name, keywords in ENVIRONMENT_KEYWORDS:
        for keyword in keywords:
            if keyword in display_lower:
                # Special handling for prod- pattern
                if keyword == 'prod-' and display_lower.startswith('prod-'):
                    return env_name
                elif keyword == 'prod' and (display_lower == 'prod' or display_lower.startswith('prod') or display_lower.endswith('prod') or 'prod' in display_lower):
                    return env_name
                elif keyword != 'prod' and keyword != 'prod-':
                    return env_name
    
    return "UNKNOWN"

def should_include_account_region(environment, region, debug=False):
    """Determine if account/region should be included based on filtering."""
    if debug:
        print(f"Checking inclusion: environment={environment}, region={region}")
    
    # Skip UNKNOWN environments
    if environment == "UNKNOWN":
        if debug:
            print(f"Skipping UNKNOWN environment")
        return False
    
    # Include all environments in all regions for debugging
    if debug:
        print(f"Including account/region: environment={environment}, region={region}")
    
    return True
