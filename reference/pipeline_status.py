"""Pipeline management utilities for Amazon's internal pipeline system.

This module provides utilities for interacting with Amazon's internal pipeline
system, including status checking, deployment tracking, and team management.
"""

from __future__ import absolute_import, annotations, print_function

import json
import ssl
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Union
from urllib.request import Request, urlopen

# Constants for date formatting
PRETTY_PRINT_DATETIME_FORMAT = "%m/%d %I:%M %p"
PRETTY_PRINT_DATE_FORMAT = "%m/%d/%Y"


def pretty_print_datetime_from_str(dt: Optional[datetime]) -> str:
    """Convert datetime string to pretty formatted string.
    
    Args:
        dt: Datetime object or None
        
    Returns:
        Formatted datetime string or "N/A" if None
    """
    if dt is None:
        return "N/A"
    return datetime.fromisoformat(str(dt)).strftime(PRETTY_PRINT_DATETIME_FORMAT)


def pretty_print_datetime(dt: datetime) -> str:
    """Format datetime object to pretty string.
    
    Args:
        dt: Datetime object to format
        
    Returns:
        Formatted datetime string
    """
    return dt.strftime(PRETTY_PRINT_DATETIME_FORMAT)


def pretty_print_date(dt: datetime) -> str:
    """Format datetime object to pretty date string.
    
    Args:
        dt: Datetime object to format
        
    Returns:
        Formatted date string
    """
    return dt.strftime(PRETTY_PRINT_DATE_FORMAT)


def future_epoch_to_days_remaining(future_epoch_time: float) -> int:
    """Calculate days remaining from current time to future epoch time.
    
    Args:
        future_epoch_time: Future time as epoch timestamp
        
    Returns:
        Number of days remaining
    """
    future_date = datetime.fromtimestamp(future_epoch_time, tz=timezone.utc)
    now = datetime.now(tz=timezone.utc)
    days_remaining = future_date - now
    return days_remaining.days


def amz_post(url: str, target: str, data: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Make a POST request to an Amazon service.
    
    Args:
        url: Service URL
        target: Service target
        data: Optional data payload
        
    Returns:
        Parsed JSON response or None on failure
    """
    json_data = json.dumps(data).encode("utf-8") if data else None
    req = Request(url, data=json_data)
    req.add_header("Content-Encoding", "amz-1.0")
    req.add_header("Content-Type", "application/json; charset=UTF-8")
    req.add_header("X-Amz-Target", target)

    # Handle SSL context for different Python versions
    try:
        context = ssl._create_unverified_context()
        kwargs = {"url": req, "context": context}
    except Exception:
        kwargs = {"url": req}

    try:
        response = urlopen(**kwargs)
        return json.loads(response.read().decode("utf-8"))
    except Exception as e:
        return None


class Pipeline:
    """Represents an Amazon pipeline with methods to query its status and properties."""
    
    API_URL: str = "http://cdservice.amazon.com/"
    PIPELINE_URL_PREFIX: str = "https://pipelines.amazon.com/pipelines"

    def __init__(self, pipeline: str) -> None:
        """Initialize Pipeline instance.
        
        Args:
            pipeline: Name of the pipeline
        """
        self.pipeline: str = pipeline
        self.pipeline_structure: Optional[Dict[str, Any]] = None
        
        if pipeline:  # Only fetch structure if pipeline name is provided
            self._fetch_pipeline_structure()

    def _fetch_pipeline_structure(self) -> None:
        """Fetch the pipeline's structure with detailed information."""
        data = {
            "name": self.pipeline,
            "detailed": True,
            "omitWorkflowInstances": True,
            "omitTargetEvents": True,
            "omitPromotionInfo": True,
        }

        self.pipeline_structure = self.call_cd_service(
            self.API_URL,
            "com.amazon.buildertools.cdservice.ContinuousDeploymentService.getPipelineOverviewPageInfo",
            data,
        )

    @staticmethod
    def call_cd_service(api_url: str, service_path: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Call the CD service with given parameters.
        
        Args:
            api_url: API URL
            service_path: Service path
            data: Request data
            
        Returns:
            Service response or None on failure
        """
        return amz_post(api_url, service_path, data)

    @staticmethod
    def get_pipelines_for_user(user: str) -> List[str]:
        """Get pipeline names associated with a user.
        
        Args:
            user: Username
            
        Returns:
            List of pipeline names
        """
        resp = Pipeline.call_cd_service(
            Pipeline.API_URL,
            "com.amazon.buildertools.cdservice.ContinuousDeploymentService.getPipelinesRelevantToUser",
            {"user": user},
        )
        pipelines = []
        if resp and "pipelines" in resp:
            for pipeline in resp["pipelines"]:
                if "name" in pipeline: 
                    if "owningManager" in pipeline and pipeline["owningManager"] == user:
                        pipeline_status = Pipeline.call_cd_service(
                        Pipeline.API_URL,
                        "com.amazon.buildertools.cdservice.ContinuousDeploymentService.getPipelineStatus",
                        {"name": pipeline["name"], "recalculate":True},
                    )
                        pipelines.append({pipeline["name"]: pipeline_status})

        return pipelines

    @staticmethod
    def get_team_owner(team: str) -> str:
        """Get the manager who owns the majority of team's pipelines.
        
        Args:
            team: Team name
            
        Returns:
            Manager username or "None" if not found
        """
        resp = Pipeline.call_cd_service(
            Pipeline.API_URL,
            "com.amazon.buildertools.cdservice.ContinuousDeploymentService.getPipelinesForTeamName",
            {"teamName": team, "teamType": "OWNERSHIP"},
        )

        managers = []
        if resp and "teamPipelines" in resp:
            for pipeline in resp["teamPipelines"]:
                if "owningManager" in pipeline:
                    managers.append(pipeline["owningManager"])

        return max(managers, key=managers.count, default="None")

    @staticmethod
    def get_pipelines_for_team(team: str) -> List[str]:
        """Get pipeline names associated with a team.
        
        Args:
            team: Team name
            
        Returns:
            List of pipeline names
        """
        resp = Pipeline.call_cd_service(
            Pipeline.API_URL,
            "com.amazon.buildertools.cdservice.ContinuousDeploymentService.getPipelinesForTeamName",
            {"teamName": team, "teamType": "OWNERSHIP"},
        )

        pipelines = []
        if resp and "teamPipelines" in resp:
            for pipeline in resp["teamPipelines"]:
                if "name" in pipeline:
                    pipelines.append(pipeline["name"])

        return pipelines

    def merge_from_live_enabled(self) -> bool:
        """Check if merge from live is enabled.
        
        Returns:
            True if merge from live is enabled, False otherwise
        """
        if not self.pipeline_structure:
            return False
            
        for adjacency in self.pipeline_structure["adjacencies"]:
            if (adjacency["promotionType"] == "MERGE_VS" and 
                adjacency["state"] == "ON"):
                return True

        return False

    def vs_promotion_blocker(self) -> bool:
        """Check if there's a promotional blocker for merge from live.
        
        Returns:
            True if merge from live will be blocked, False otherwise
        """
        if not self.pipeline_structure:
            return False
            
        for adjacency in self.pipeline_structure["adjacencies"]:
            if ("sourceTargetType" in adjacency and 
                "syncNote" in adjacency and
                adjacency["syncNote"] == "Manual conflict resolution is required to merge."):
                return True

        return False

    def next_merge_from_live(self) -> Optional[int]:
        """Get days remaining to next merge from live.
        
        Returns:
            Number of days remaining or None if no schedule found
        """
        if not self.pipeline_structure:
            return None
            
        for adjacency in self.pipeline_structure["adjacencies"]:
            if "schedule" in adjacency:
                return future_epoch_to_days_remaining(
                    future_epoch_time=int(adjacency["schedule"]["nextScheduledTime"])
                )

        return None

    def autobuild_disabled_packages(self) -> List[str]:
        """Get list of packages with auto-build disabled.
        
        Returns:
            List of disabled package names
        """
        if not self.pipeline_structure:
            return []
            
        disabled_packages = []
        for adjacency in self.pipeline_structure["adjacencies"]:
            if (adjacency["promotionType"] == "BUILD_PACKAGE" and 
                "disabledBy" in adjacency):
                disabled_packages.append(adjacency["sourceTargetName"])

        return disabled_packages

    def get_pipeline_status(self) -> Optional[Dict[str, bool]]:
        """Get pipeline status information.
        
        Returns:
            Dictionary with pipeline status flags or None on failure
        """
        return self.call_cd_service(
            self.API_URL,
            "com.amazon.buildertools.cdservice.ContinuousDeploymentService.getPipelineStatus",
            {"name": self.pipeline, "recalculate": True},
        )

    def get_oldest_approved_revision_on_prod(self) -> str:
        """Get time since last production deployment.
        
        Returns:
            String describing time since last deployment or "Never"
        """
        if not self.pipeline_structure:
            return "Never"
            
        pipeline_prod_oldest_timestamp = None
        pipeline_prod_stages = [
            stage for stage in self.pipeline_structure["stages"] 
            if stage["prod"]
        ]
        
        for stage in pipeline_prod_stages:
            for target in stage["targetsWithRevisions"]:
                if "latestRev" in target:
                    timestamp = target["latestRev"]["timestamp"]
                    if (pipeline_prod_oldest_timestamp is None or 
                        timestamp < pipeline_prod_oldest_timestamp):
                        pipeline_prod_oldest_timestamp = timestamp

        if pipeline_prod_oldest_timestamp is None:
            return "Never"

        elapsed = datetime.now() - datetime.fromtimestamp(pipeline_prod_oldest_timestamp)
        return f"{elapsed.days} day{'s' if elapsed.days != 1 else ''} ago"

    def get_pipeline_failed_tests(self) -> int:
        """Get number of failed tests.
        
        Returns:
            Number of failed tests
        """
        if not self.pipeline_structure:
            return 0
        return self.pipeline_structure["pipeline"]["fitness"]["failedTests"]

    def get_pipeline_failed_builds(self) -> int:
        """Get number of failed builds.
        
        Returns:
            Number of failed builds
        """
        if not self.pipeline_structure:
            return 0
        return self.pipeline_structure["pipeline"]["fitness"]["failedBuilds"]

    def get_pipeline_failed_deployments(self) -> int:
        """Get number of failed deployments.
        
        Returns:
            Number of failed deployments
        """
        if not self.pipeline_structure:
            return 0
        return self.pipeline_structure["pipeline"]["fitness"]["failedDeployments"]

    def get_pipeline_failed_prod_deployments(self) -> int:
        """Get number of failed production deployments.
        
        Returns:
            Number of failed production deployments
        """
        if not self.pipeline_structure:
            return 0
        return self.pipeline_structure["pipeline"]["fitness"]["failedProdDeployments"]

    def get_pipeline_failed_prod_tests(self) -> int:
        """Get number of failed production tests.
        
        Returns:
            Number of failed production tests
        """
        if not self.pipeline_structure:
            return 0
        return self.pipeline_structure["pipeline"]["fitness"]["failedProdTests"]
    
    def get_pipeline_structure(self) -> Optional[Dict[str, Any]]:
        """Get the complete pipeline structure.
        
        Returns:
            Pipeline structure dictionary or None if not available
        """
        return self.pipeline_structure

    def get_pipeline_health_status(self) -> str:
        """Get overall pipeline health status.
        
        Returns:
            Health status string: "Healthy", "Blocked", or "Disabled"
        """
        pipeline_status = self.get_pipeline_status()
        if not pipeline_status:
            return "Unknown"
            
        if pipeline_status.get("blocked", False):
            return "Blocked"
        if pipeline_status.get("disabled", False):
            return "Disabled"
        return "Healthy"

    def get_pipeline_link(self) -> str:
        """Get URL link to the pipeline.
        
        Returns:
            Pipeline URL
        """
        return f"{self.PIPELINE_URL_PREFIX}/{self.pipeline}"
    
    def get_pipeline_manual_approvals(self) -> bool:
        """Check if pipeline has pending manual approvals.
        
        Returns:
            True if there are pending manual approvals, False otherwise
        """
        if not self.pipeline_structure:
            return False
        return bool(self.pipeline_structure["pipeline"]["fitness"]["pendingManualApprovals"])

    def get_pipeline_type(self) -> str:
        """Determine if pipeline is NAWS or MAWS based on CloudFormation presence.
        
        Returns:
            "NAWS" if CloudFormation found, "MAWS" otherwise, "UNKNOWN" on error
        """
        try:
            cmd = f"pipeline view --pipelineName '{self.pipeline}' --remote --json"
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            
            if result.returncode != 0:
                return "UNKNOWN"
            
            pipeline_data = json.loads(result.stdout)
            pipeline_json = json.dumps(pipeline_data).lower()
            
            return "NAWS" if "cloudformation" in pipeline_json else "MAWS"
        except Exception:
            return "UNKNOWN"


    def get_pipeline_stages(self) -> List[str]:
        """Get list of pipeline stage names.
        
        Returns:
            List of stage names
        """
        if not self.pipeline_structure:
            return []
            
        return [stage["name"] for stage in self.pipeline_structure["stages"]]


def main() -> None:
    """Main function demonstrating pipeline usage."""
    # Example usage
    pipeline = Pipeline("")
    

if __name__ == "__main__":
    main()

