import subprocess
import re

class ResolutionGenerator:
    """Generate resolutions for stack failures using Q chat."""
    
    def __init__(self):
        self.prompt = "Based on the following CloudFormation stack error, provide a concise resolution: "
    
    def _filter_logs(self, logs: str) -> str:
        """Filter out unwanted log lines containing specified patterns."""
        if not logs:
            return logs
        
        # List of patterns to filter out (case-insensitive)
        filter_patterns = [
            'caching',
            'reconstructed args',
            '[echo]',
            '[property]',
            '[info ]',
            '[info]',
            '[mkdir]',
            '[ht:scalac]',
            '[macrodef]',
            '[cmake]',
            'brazil-pkg-cache',
            'cmake'
        ]
        
        lines = logs.split('\n')
        filtered_lines = []
        
        for line in lines:
            # Skip lines containing any of the unwanted patterns
            if any(pattern in line.lower() for pattern in filter_patterns):
                continue
            else:
                filtered_lines.append(line)
        
        return '\n'.join(filtered_lines)
    
    def get_build_resolution(self, task_id: str, error_logs: str) -> str:
        """Get resolution for build failure using task ID and error logs."""
        try:
            # Filter out unwanted log lines
            filtered_logs = self._filter_logs(error_logs)
            file_path = "my_output.txt"

            with open(file_path, 'w') as file:
                file.write(filtered_logs)

            prompt = f"""Analyze this build failure log and provide:
1. ERROR SUMMARY: Key error messages and failure points
2. ROOT CAUSE: What caused the failure
3. SOLUTION: Step-by-step fix recommendations
4. PACKAGE INFO: Extract package names and version sets mentioned
5. DEPENDENCIES: Any dependency conflicts or missing packages

Format the response clearly with these sections.

Task ID: {task_id}

Log Content:
{filtered_logs}"""
            
            return self.get_resolution(prompt)
        except Exception as e:
            return f"Error analyzing build failure: {str(e)}"
    
    def get_approval_resolution(self, view_results_url: str, log_content: str) -> str:
        """Get resolution for approval workflow failure using view results URL and log content."""
        try:
            # Filter out unwanted log lines
            filtered_content = self._filter_logs(log_content)
                        
            prompt = f"""Analyze this approval workflow failure and provide:
1. ERROR SUMMARY: What approval step failed and key error messages
2. ROOT CAUSE: Why the approval was rejected or failed
3. SOLUTION: Steps to resolve the approval issue
4. PACKAGE INFO: Any packages or components involved
5. DEPENDENCIES: Related systems or dependencies affected

Format the response clearly with these sections.

Log Content:
{filtered_content}"""
            
            return self.get_resolution(prompt)
        except Exception as e:
            return f"Error analyzing approval failure: {str(e)}"
    
    def get_resolution(self, error_message: str) -> str:
        """Get resolution for the given error message."""
        try:
            result = subprocess.run(
                ['q', 'chat', error_message, '--trust-all-tools'],
                input='/quit\n',
                capture_output=True,
                text=True,
                timeout=60
            )

            
            if result.returncode != 0:
                return "AI analysis failed. Please check logs manually."
            
            result = result.stderr if '1. ERROR SUMMARY' in result.stderr or 'ERROR SUMMARY' in  result.stderr else result.stdout
            
            # Clean ANSI codes and extract content from stderr (where q chat outputs)
            ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
            clean_text = ansi_escape.sub('', result)

            lines = clean_text.split('\n')
            content_lines = []
            found_content = False
            
            for line in lines:
                if '1. ERROR SUMMARY' in line or 'ERROR SUMMARY' in line:
                    found_content = True
                
                if found_content and not any(skip in line.lower() for skip in 
                    ['thinking', 'amazon q', 'ctrl', 'mcp', '⢠', '╭', '│', '╰', 'did you know']):
                    content_lines.append(line.strip())
            
            result_text = '\n'.join(content_lines)
            return result_text if result_text else "Analysis completed - check logs for details."
            
        except subprocess.TimeoutExpired:
            return "Analysis taking too long - check logs manually."
        except Exception as e:
            return f"AI service unavailable - check logs manually."
