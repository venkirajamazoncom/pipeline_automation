from flask import Flask, jsonify, render_template, request
from flask_socketio import SocketIO, emit
from services.optimized_pipeline_service import OptimizedPipelineService
from services.analysis_service import start_analysis, set_socketio
from ai_service.resolution_service import ResolutionGenerator
import boto3
import json
from datetime import datetime, timedelta
import logging
import sys

# Configure logging for Docker
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


class ForwardedUserMiddleware(object):
    def __init__(self, app):
        self.app = app
    
    def __call__(self, environ, start_response):
        user = environ.pop('HTTP_X_FORWARDED_USER', None)
        if user is not None:
            environ['REMOTE_USER'] = user
        return self.app(environ, start_response)
    
app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret!'
app.wsgi_app = ForwardedUserMiddleware(app.wsgi_app)
socketio = SocketIO(app, cors_allowed_origins="*")

# Cache for pipeline data
_cache = {
    'pipeline_data': {},
    'cache_timestamps': {}
}
CACHE_DURATION = 300  # 5 minutes

# Set socketio instance for analysis service
set_socketio(socketio)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/fetch-cloudwatch-logs', methods=['POST'])
def fetch_cloudwatch_logs():
    """API endpoint to fetch CloudWatch logs using boto3."""
    logger.info("CloudWatch logs API called")
    try:
        data = request.get_json()
        logger.info(f"Request data: {data}")
        
        log_group = data.get('log_group', '')
        log_stream = data.get('log_stream', '')
        region = data.get('region', 'us-east-1')
        account_id = data.get('account_id', '')
        role_name = data.get('role_name', 'IibsAdminAccess-DO-NOT-DELETE')
        
        logger.info(f"Parameters - Group: {log_group}, Stream: {log_stream}, Region: {region}, Account: {account_id}, Role: {role_name}")
        
        if not log_group or not log_stream or not account_id:
            logger.error("Missing required parameters")
            return jsonify({'error': 'log_group, log_stream, and account_id are required'}), 400
        
        # Try AWS CLI directly first, then ada if needed
        import subprocess
        escaped_log_stream = log_stream.replace('$', '\\$')
        aws_cmd = f'aws logs get-log-events --log-group-name "{log_group}" --log-stream-name "{escaped_log_stream}" --region {region} --output json'
        
        logger.info(f"Trying AWS CLI directly: {aws_cmd}")
        try:
            result = subprocess.run(aws_cmd, shell=True, capture_output=True, text=True, timeout=60)
            logger.info(f"Direct AWS result: {result.returncode}")
            
            if result.returncode != 0:
                logger.warning(f"Direct AWS failed with stderr: {result.stderr}")
                logger.info("Attempting ada credential refresh...")
                
                # Try ada credentials refresh
                ada_cmd = f'ada credentials update --account="{account_id}" --provider=conduit --role={role_name} --once'
                logger.info(f"Running ada command: {ada_cmd}")
                
                ada_result = subprocess.run(ada_cmd, shell=True, capture_output=True, text=True, timeout=30)
                logger.info(f"Ada result: {ada_result.returncode}")
                if ada_result.stderr:
                    logger.warning(f"Ada stderr: {ada_result.stderr}")
                
                # Continue with AWS CLI regardless of ada result
                logger.info("Retrying AWS CLI after ada attempt...")
                result = subprocess.run(aws_cmd, shell=True, capture_output=True, text=True, timeout=60)
                logger.info(f"AWS after ada result: {result.returncode}")
                
                if result.returncode != 0:
                    logger.error(f"AWS CLI failed: {result.stderr}")
                    return jsonify({'error': f'AWS CLI failed: {result.stderr}. Ada also failed: {ada_result.stderr}'}), 500

            
            if result.returncode != 0:
                return jsonify({'error': f'AWS CLI failed: {result.stderr}'}), 500
            
            # Parse JSON output from stdout
            log_messages = []
            if result.stdout.strip():
                try:
                    aws_response = json.loads(result.stdout)
                    for event in aws_response.get('events', []):
                        log_messages.append({
                            'timestamp': datetime.fromtimestamp(event['timestamp'] / 1000).isoformat(),
                            'message': event['message']
                        })
                except json.JSONDecodeError as e:
                    return jsonify({'error': f'Failed to parse AWS JSON response: {str(e)}'}), 500
            else:
                return jsonify({'error': 'No log data returned from AWS CLI'}), 500
                        
        except subprocess.TimeoutExpired:
            return jsonify({'error': 'AWS CLI timed out'}), 500
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        
        # Combine all messages for AI analysis
        combined_logs = '\n'.join([msg['message'] for msg in log_messages])
        # Use AI to analyze the logs
        resolution_generator = ResolutionGenerator()
        ai_analysis = resolution_generator.get_build_resolution(f"{log_group}/{log_stream}", combined_logs)
        
        return jsonify({
            'log_group': log_group,
            'log_stream': log_stream,
            'region': region,
            'account_id': account_id,
            'log_count': len(log_messages),
            'logs': log_messages,
            'ai_analysis': ai_analysis,
            'status': 'success'
        })
        
    except Exception as e:
        logger.error(f"CloudWatch fetch error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/analyze-build-failure', methods=['POST'])
def analyze_build_failure():
    """API endpoint for AI analysis of build failures."""
    try:
        data = request.get_json()
        task_id = data.get('task_id', '')
        error_logs = data.get('error_logs', '')
        
        if not error_logs:
            return jsonify({'error': 'No error logs provided'}), 400
        
        # Use existing resolution generator
        resolution_generator = ResolutionGenerator()
        resolution = resolution_generator.get_build_resolution(task_id, error_logs)
        
        return jsonify({
            'task_id': task_id,
            'resolution': resolution,
            'status': 'success'
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/analyze-approval-failure', methods=['POST'])
def analyze_approval_failure():
    """API endpoint for AI analysis of approval workflow failures."""
    try:
        data = request.get_json()
        
        log_url = data.get('view_results_url', '') if data else ''
        log_content = data.get('log_content', '') if data else ''

        if not log_url:
            return jsonify({'error': 'No view results URL provided'}), 400
        
        if not log_content:
            return jsonify({'error': 'No log content provided'}), 400
        
        # Use existing resolution generator with log content
        resolution_generator = ResolutionGenerator()
        resolution = resolution_generator.get_approval_resolution(log_url, log_content)
        return jsonify({
            'view_results_url': log_url,
            'resolution': resolution,
            'status': 'success'
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    
@app.route('/pipelines', methods=['POST', 'GET'])
def get_pipelines():
    if request.method == 'POST':
        user_alias = request.form['user_alias']
        sort_by = request.form.get('sort_by', 'all')
    else:
        user_alias = request.args.get('user_alias')
        sort_by = request.args.get('sort_by', 'all')
    
    # Return template immediately for lazy loading
    return render_template('pipelines.html', user_alias=user_alias, sort_by=sort_by)

def get_cached_pipeline_data(user_alias):
    """Get pipeline data with caching and optimization"""
    import time
    current_time = time.time()
    cache_key = f"pipeline_data_{user_alias}"
    
    if (cache_key in _cache['pipeline_data'] and 
        cache_key in _cache['cache_timestamps'] and
        current_time - _cache['cache_timestamps'][cache_key] < CACHE_DURATION):
        return _cache['pipeline_data'][cache_key]
    
    # Cache miss - use optimized parallel API calls
    api_start = time.time()
    
    # Try parallel approach first (fastest)
    try:
        pipeline_data = OptimizedPipelineService.get_pipelines_for_user_parallel(user_alias, max_workers=15)
    except Exception as e:
        # Fallback to batched approach
        pipeline_data = OptimizedPipelineService.get_pipelines_for_user_batch(user_alias, batch_size=10)
    
    api_time = time.time() - api_start
    
    _cache['pipeline_data'][cache_key] = pipeline_data
    _cache['cache_timestamps'][cache_key] = current_time
    
    return pipeline_data

@socketio.on('load_pipelines')
def handle_load_pipelines(data):
    import time
    start_time = time.time()
    
    user_alias = data['user_alias']
    sort_by = data.get('sort_by', 'all')
    page = data.get('page', 1)
    page_size = data.get('page_size', 50)
    
    emit('pipeline_loading_started')
    
    try:
        # Time pipeline data fetch
        fetch_start = time.time()
        pipeline_data = get_cached_pipeline_data(user_alias)
        fetch_time = time.time() - fetch_start
        emit('pipeline_status', {'message': f'Pipeline data fetch: {fetch_time:.2f}s - Count: {len(pipeline_data)}'})
        
        if not pipeline_data:
            emit('pipeline_status', {'message': 'No pipeline data available'})
            emit('pipelines_complete')
            return
        
        # Time categorization
        categorize_start = time.time()
        categorized_pipelines = {'blocked': [], 'manual': [], 'healthy': [], 'all': []}
        
        for pipeline_dict in pipeline_data:
            for pipeline_name, status in pipeline_dict.items():
                is_blocked = status.get('blocked')
                is_manual = status.get('requiresAttention')
                is_healthy = not any([status.get('blocked'), status.get('disabled'), 
                                    status.get('prodBlocked'), status.get('prodDisabled'), 
                                    status.get('requiresAttention'), status.get('prodRequiresAttention')])
                
                pipeline_item = {pipeline_name: status}
                categorized_pipelines['all'].append(pipeline_item)
                
                if is_blocked:
                    categorized_pipelines['blocked'].append(pipeline_item)
                elif is_manual:
                    categorized_pipelines['manual'].append(pipeline_item)
                elif is_healthy:
                    categorized_pipelines['healthy'].append(pipeline_item)
        
        categorize_time = time.time() - categorize_start
        emit('pipeline_status', {'message': f'Categorization: {categorize_time:.2f}s'})
        
        # Time filtering and pagination
        filter_start = time.time()
        if sort_by == 'blocked_manual':
            filtered_pipelines = categorized_pipelines['blocked'] + categorized_pipelines['manual']
        else:
            filtered_pipelines = categorized_pipelines.get(sort_by, categorized_pipelines['all'])
        
        total_pipelines = len(filtered_pipelines)
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        page_pipelines = filtered_pipelines[start_idx:end_idx]
        filter_time = time.time() - filter_start
        emit('pipeline_status', {'message': f'Filtering/Pagination: {filter_time:.2f}s'})
        
        # Send counts
        counts = {
            'blocked': len(categorized_pipelines['blocked']),
            'manual': len(categorized_pipelines['manual']),
            'healthy': len(categorized_pipelines['healthy']),
            'total': len(categorized_pipelines['all']),  # Always total pipeline count
            'total_all': total_pipelines,  # Filtered count for pagination
            'page': page,
            'has_more': end_idx < total_pipelines
        }
        emit('pipeline_counts', counts)
        
        # Time data transmission
        transmit_start = time.time()
        batch_size = 10
        for i in range(0, len(page_pipelines), batch_size):
            batch = page_pipelines[i:i+batch_size]
            for pipeline_dict in batch:
                emit('pipeline_data', pipeline_dict)
            socketio.sleep(0.05)
        
        transmit_time = time.time() - transmit_start
        total_time = time.time() - start_time
        
        emit('pipeline_status', {'message': f'Data transmission: {transmit_time:.2f}s'})
        emit('pipeline_status', {'message': f'TOTAL TIME: {total_time:.2f}s'})
        emit('pipelines_complete')
        
    except Exception as e:
        emit('pipeline_status', {'message': f'Error: {str(e)}'})
        emit('pipelines_complete')

@app.route('/analyze/<pipeline_name>')
def analyze_pipeline(pipeline_name):
    return render_template('analysis_result.html', pipeline_name=pipeline_name)

@app.route('/user')
def main():
    return "Hello " + request.remote_user

@socketio.on('start_analysis')
def handle_start_analysis(data):
    pipeline_name = data['pipeline_name']
    start_analysis(pipeline_name)

@socketio.on('retry_with_role')
def handle_retry_with_role(data):
    pipeline_name = data['pipeline_name']
    new_role = data['new_role']
    # Update role logic would go here
    start_analysis(pipeline_name)

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=8082, debug=True, allow_unsafe_werkzeug=True)

def main():
    """Entry point for Poetry script."""
    socketio.run(app, host='0.0.0.0', port=8082, debug=True, allow_unsafe_werkzeug=True)
