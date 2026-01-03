#!/bin/bash

# Setup script for Telegram Backup Relay Server

echo "==================================="
echo "Telegram Backup Relay Server Setup"
echo "==================================="
echo ""

# Check if .env exists
if [ -f .env ]; then
    echo "✓ .env file already exists"
else
    echo "Creating .env file from template..."
    cp .env.example .env

    # Generate encryption key
    echo "Generating encryption key..."
    ENCRYPTION_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")

    # Generate admin API key
    echo "Generating admin API key..."
    ADMIN_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")

    # Update .env file
    if [[ "$OSTYPE" == "darwin"* ]]; then
        # macOS
        sed -i '' "s|ENCRYPTION_KEY=.*|ENCRYPTION_KEY=$ENCRYPTION_KEY|" .env
        sed -i '' "s|ADMIN_API_KEY=.*|ADMIN_API_KEY=$ADMIN_KEY|" .env
    else
        # Linux
        sed -i "s|ENCRYPTION_KEY=.*|ENCRYPTION_KEY=$ENCRYPTION_KEY|" .env
        sed -i "s|ADMIN_API_KEY=.*|ADMIN_API_KEY=$ADMIN_KEY|" .env
    fi

    echo "✓ .env file created with generated keys"
    echo ""
    echo "IMPORTANT: Save your admin API key:"
    echo "$ADMIN_KEY"
    echo ""
fi

# Create data directories
echo "Creating data directories..."
mkdir -p data/queue data/uploads

echo "✓ Data directories created"
echo ""

# Build and start containers
echo "Building Docker image..."
docker-compose build

echo ""
echo "Starting containers..."
docker-compose up -d

echo ""
echo "==================================="
echo "Setup Complete!"
echo "==================================="
echo ""
echo "Relay server is running on http://localhost:8000"
echo ""
echo "Next steps:"
echo "1. Check logs: docker-compose logs -f"
echo "2. Test endpoint: curl http://localhost:8000"
echo "3. Configure your WordPress plugin with this server URL"
echo ""
echo "For Dockploy deployment:"
echo "1. Push this code to a Git repository"
echo "2. Create a new app in Dockploy from Git"
echo "3. Set the environment variables in Dockploy"
echo "4. Deploy!"
echo ""
