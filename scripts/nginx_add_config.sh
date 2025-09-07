#!/bin/bash
set -e
sudo cp "$1" "$2"
sudo ln -sf "$2" "/etc/nginx/sites-enabled/$3"
sudo nginx -s reload