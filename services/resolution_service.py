import subprocess
import re

class ResolutionGenerator:
    """Generate resolutions for stack failures using Q chat."""
    
    def __init__(self):
        self.prompt = "Based on the following CloudFormation stack error, provide a concise resolution: "
    
    def get_resolution(self, error_message: str) -> str:
        """Get resolution for the given error message."""
        try:
            escaped_error = error_message.replace('"', '\\"')
            command = f"echo '/quit' | q chat \"{self.prompt}{escaped_error}\" --trust-all-tools"
            result = subprocess.run(command, shell=True, capture_output=True, text=True)
            
            if result.returncode != 0:
                return f"Command failed: {result.stderr}"
            
            output = result.stdout
            ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
            clean_text = ansi_escape.sub('', output)
            clean_text = re.sub(r'\n\s*\n', '\n\n', clean_text)
            clean_text = clean_text.replace('\\n', '\n').replace('\\t', '\t')
            
            return clean_text.strip() if clean_text.strip() else "No resolution available"
        except Exception as e:
            return f"Error: {str(e)}"
