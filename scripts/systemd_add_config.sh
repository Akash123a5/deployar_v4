#!/bin/bash

# Check if the correct number of arguments are provided
if [ "$#" -ne 2 ]; then
    echo "Usage: $0 <temp_config_path> <service_file_path>"
    exit 1
fi

TEMP_CONFIG_PATH=$1
SERVICE_FILE_PATH=$2

# Copy the temporary service file to the systemd directory
sudo cp "$TEMP_CONFIG_PATH" "$SERVICE_FILE_PATH"

# Set appropriate permissions
sudo chmod 644 "$SERVICE_FILE_PATH"

echo "Systemd service file copied to $SERVICE_FILE_PATH"
