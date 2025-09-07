#!/bin/bash

# Check if the correct number of arguments are provided
if [ "$#" -ne 1 ]; then
    echo "Usage: $0 <service_name>"
    exit 1
fi

SERVICE_NAME=$1

# Reload systemd daemon to pick up new service files
sudo systemctl daemon-reload

# Enable and start the service
sudo systemctl enable "$SERVICE_NAME".service
sudo systemctl start "$SERVICE_NAME".service

echo "Systemd service $SERVICE_NAME reloaded and started."
