# AWS Pipeline Analysis Application

A Flask-based web application for monitoring AWS pipeline health, analyzing CloudFormation stack failures, and generating AI-powered resolution recommendations.

## 🚀 Features

- **Real-time Pipeline Monitoring**: View pipeline status with live updates via WebSocket
- **Stack Failure Analysis**: Deep dive into CloudFormation stack failures and errors
- **AI-Powered Resolutions**: Generate intelligent solutions using Q chat integration
- **Excel Integration**: Export analysis reports and manage pipeline mappings
- **Performance Optimized**: Parallel API calls, caching, and batch processing
- **User-Friendly Interface**: Clean web UI with sorting, filtering, and pagination

## 📁 Project Structure

```
flask/
├── app.py                          # Main Flask application with routes
├── run.py                          # Application startup script
├── requirements.txt                # Python dependencies
├── .gitignore                      # Git ignore configuration
│
├── models/
│   └── pipeline_models.py          # Data models and constants
│
├── services/
│   ├── analysis_service.py         # Main analysis orchestration
│   ├── aws_service.py              # AWS CloudFormation operations
│   ├── excel_service.py            # Excel file operations
│   ├── pipeline_service.py         # Pipeline data extraction
│   ├── optimized_pipeline_service.py # Parallel pipeline processing
│   └── resolution_service.py       # Legacy resolution service
│
├── ai_service/
│   └── resolution_service.py       # AI-powered resolution generation
│
├── utils/
│   └── environment_detector.py     # AWS environment detection
│
├── templates/
│   ├── index.html                  # Home page
│   ├── pipelines.html              # Pipeline listing with filters
│   └── analysis_result.html        # Detailed analysis results
│
├── static/                         # CSS, JS, and other static assets
└── reference/
    └── pipeline_status.py          # Pipeline status utilities
```

## 🛠️ Installation

### Prerequisites
- Python 3.8+
- AWS CLI configured with appropriate credentials
- Access to AWS CodePipeline and CloudFormation services

### Setup

1. **Clone and navigate to the project:**
   ```bash
   cd /path/to/flask
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure AWS credentials:**
   ```bash
   aws configure
   # OR set environment variables:
   export AWS_ACCESS_KEY_ID=your_access_key
   export AWS_SECRET_ACCESS_KEY=your_secret_key
   export AWS_DEFAULT_REGION=your_region
   ```

## 🚀 Usage

### Quick Start
```bash
python run.py
```

### Manual Start
```bash
python app.py
```

The application will be available at: `http://localhost:8080`

### Using the Application

1. **Access the Application**
   - Open your browser to `http://localhost:8080`
   - Enter your AWS user alias in the input field

2. **View Pipeline Status**
   - Browse all pipelines or filter by status:
     - **Blocked**: Pipelines with failures requiring attention
     - **Manual**: Pipelines awaiting manual approval
     - **Healthy**: Pipelines running normally
     - **All**: Complete pipeline overview

3. **Analyze Failures**
   - Click on blocked pipelines to view detailed analysis
   - Get real-time progress updates via WebSocket
   - Review stack errors and failure root causes

4. **Get AI Resolutions**
   - Automatic generation of resolution recommendations
   - Context-aware suggestions based on error patterns
   - Export analysis reports to Excel format

## ⚡ Performance Features

- **Parallel Processing**: Concurrent API calls for faster data retrieval
- **Smart Caching**: 5-minute cache for pipeline data to reduce API load
- **Batch Operations**: Optimized data transmission and processing
- **Lazy Loading**: Templates load immediately while data streams in
- **Direct User Access**: Bypasses team owner lookup for faster response

## 🔧 Configuration

### Environment Variables
```bash
# Optional: Override default settings
FLASK_ENV=development          # or production
FLASK_DEBUG=True              # Enable debug mode
AWS_DEFAULT_REGION=us-east-1  # Default AWS region
```

### Cache Settings
- **Cache Duration**: 5 minutes (configurable in `app.py`)
- **Batch Size**: 10 pipelines per batch (optimizable based on load)
- **Max Workers**: 15 concurrent threads (adjustable for performance)

## 📊 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Home page with user input form |
| `/pipelines` | GET/POST | Pipeline listing with filters |
| `/analyze/<pipeline_name>` | GET | Detailed pipeline analysis |
| `/user` | GET | User information endpoint |

### WebSocket Events
- `load_pipelines`: Request pipeline data
- `start_analysis`: Initiate failure analysis
- `retry_with_role`: Retry analysis with different role

## 🐛 Troubleshooting

### Common Issues

1. **AWS Credentials Error**
   ```bash
   # Verify AWS configuration
   aws sts get-caller-identity
   ```

2. **Port Already in Use**
   ```bash
   # Change port in app.py or kill existing process
   lsof -ti:8080 | xargs kill -9
   ```

3. **Missing Dependencies**
   ```bash
   # Reinstall requirements
   pip install -r requirements.txt --force-reinstall
   ```

### Performance Optimization

- Increase `max_workers` for faster parallel processing
- Adjust `CACHE_DURATION` based on data freshness needs
- Monitor memory usage with large pipeline datasets

## 🤝 Contributing

1. Follow the existing code structure and naming conventions
2. Add appropriate error handling and logging
3. Update documentation for new features
4. Test with various AWS environments and pipeline configurations

## 📝 License

Internal AWS tool - refer to your organization's licensing guidelines.

## 🔗 Dependencies

- **Flask 2.3.3**: Web framework
- **Flask-SocketIO 5.3.6**: Real-time communication
- **boto3 1.34.0**: AWS SDK for Python
- **pandas 2.1.4**: Data manipulation and analysis
- **openpyxl 3.1.2**: Excel file operations

---

**Note**: This application requires appropriate AWS permissions for CodePipeline and CloudFormation access. Ensure your credentials have the necessary IAM policies attached.
