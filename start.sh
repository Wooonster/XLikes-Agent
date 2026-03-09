#!/bin/bash
set -e

# Activate virtual environment
if [ -d "xlike" ]; then
    source xlike/bin/activate
else
    echo "Virtual environment not found. Please run 'python3 -m venv xlike' and install dependencies."
    exit 1
fi

# Run the script with arguments
python run.py "$@"
