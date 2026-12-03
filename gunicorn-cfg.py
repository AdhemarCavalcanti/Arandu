# -*- encoding: utf-8 -*-

import os

bind = '0.0.0.0:8000'
workers = int(os.getenv('GUNICORN_WORKERS', '3'))
timeout = 120
accesslog = '-'
loglevel = os.getenv('GUNICORN_LOG_LEVEL', 'info')
capture_output = True
enable_stdio_inheritance = True
