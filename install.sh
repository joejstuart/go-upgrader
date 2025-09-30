#!/bin/bash
# Installation script for go-upgrader

set -e

echo "Installing go-upgrader..."

# Check if Python is available
if ! command -v python3 &> /dev/null; then
    echo "Error: Python 3 is required but not installed."
    exit 1
fi

# Check if pip is available
if ! command -v pip3 &> /dev/null; then
    echo "Error: pip3 is required but not installed."
    exit 1
fi

# Install the package in development mode
echo "Installing go-upgrader package..."
pip3 install -e .

echo "✅ go-upgrader installed successfully!"
echo ""
echo "Usage:"
echo "  go-upgrader --help"
echo "  go-upgrader --dry-run"
echo ""
echo "Make sure you're in a directory with a go.mod file when running the tool."
