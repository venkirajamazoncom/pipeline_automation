import time
import concurrent.futures
from typing import List, Dict
from reference.pipeline_status import Pipeline

class OptimizedPipelineService:
    """Optimized pipeline service with parallel processing"""
    
    @staticmethod
    def get_pipelines_for_user_parallel(user: str, max_workers: int = 10) -> List[Dict]:
        """Get pipeline data with parallel status calls"""
        start_time = time.time()

        # Get pipeline list (fast call)
        resp = Pipeline.call_cd_service(
            Pipeline.API_URL,
            "com.amazon.buildertools.cdservice.ContinuousDeploymentService.getPipelinesRelevantToUser",
            {"user": user},
        )

        if not resp or "pipelines" not in resp:
            return []
        
        # Filter pipelines owned by user
        owned_pipelines = []
        for pipeline in resp["pipelines"]:
            if ("name" in pipeline and "owningManager" in pipeline):
                owned_pipelines.append(pipeline["name"])
        
        list_time = time.time() - start_time
        
        if not owned_pipelines:
            return []
        
        # Parallel status fetching
        status_start = time.time()
        pipelines_with_status = []
        
        def get_pipeline_status(pipeline_name):
            """Get status for a single pipeline"""
            try:
                status = Pipeline.call_cd_service(
                    Pipeline.API_URL,
                    "com.amazon.buildertools.cdservice.ContinuousDeploymentService.getPipelineStatus",
                    {"name": pipeline_name, "recalculate": True},
                )
                return {pipeline_name: status}
            except Exception as e:
                return None
        
        # Use ThreadPoolExecutor for parallel API calls
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_pipeline = {
                executor.submit(get_pipeline_status, name): name 
                for name in owned_pipelines
            }
            
            for future in concurrent.futures.as_completed(future_to_pipeline):
                result = future.result()
                if result:
                    pipelines_with_status.append(result)
                
        return pipelines_with_status
    
    @staticmethod
    def get_pipelines_for_user_batch(user: str, batch_size: int = 20) -> List[Dict]:
        """Get pipeline data with batched processing"""
        start_time = time.time()
        
        # Get pipeline list
        resp = Pipeline.call_cd_service(
            Pipeline.API_URL,
            "com.amazon.buildertools.cdservice.ContinuousDeploymentService.getPipelinesRelevantToUser",
            {"user": user},
        )
        
        if not resp or "pipelines" not in resp:
            return []
        
        # Filter owned pipelines
        owned_pipelines = []
        for pipeline in resp["pipelines"]:
            if ("name" in pipeline and "owningManager" in pipeline and 
                pipeline["owningManager"] == user):
                owned_pipelines.append(pipeline["name"])
        
        if not owned_pipelines:
            return []
                
        # Process in batches with parallel calls per batch
        all_pipelines = []
        for i in range(0, len(owned_pipelines), batch_size):
            batch = owned_pipelines[i:i+batch_size]
            
            # Parallel processing within batch
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(10, len(batch))) as executor:
                def get_status(name):
                    return {name: Pipeline.call_cd_service(
                        Pipeline.API_URL,
                        "com.amazon.buildertools.cdservice.ContinuousDeploymentService.getPipelineStatus",
                        {"name": name, "recalculate": True},
                    )}
                
                batch_results = list(executor.map(get_status, batch))
                all_pipelines.extend(batch_results)
        
        return all_pipelines
