#!/usr/bin/env python3
"""
Simple startup script for the Pipeline Analysis Flask application
"""
import os
import sys

def main():
    """Start the Flask application"""
    try:
        from app import socketio, app
        socketio.run(app, host='0.0.0.0', port=8080, debug=False, allow_unsafe_werkzeug=True)
    except ImportError as e:
        print("Please install requirements: pip install -r requirements.txt")
        sys.exit(1)
    except Exception as e:
        sys.exit(1)

if __name__ == '__main__':
    main()
