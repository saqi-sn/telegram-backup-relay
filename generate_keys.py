#!/usr/bin/env python3
"""
Generate encryption key and admin API key for relay server
"""

import secrets
from cryptography.fernet import Fernet

print("=" * 60)
print("Telegram Backup Relay Server - Key Generator")
print("=" * 60)
print()

# Generate encryption key
encryption_key = Fernet.generate_key().decode()
print("ENCRYPTION_KEY (for bot token encryption):")
print(encryption_key)
print()

# Generate admin API key
admin_api_key = secrets.token_urlsafe(32)
print("ADMIN_API_KEY (for admin access):")
print(admin_api_key)
print()

print("=" * 60)
print("Copy these values to your .env file or Dockploy environment!")
print("=" * 60)
print()

# Create .env file if it doesn't exist
import os
if not os.path.exists('.env'):
    response = input("Create .env file with these keys? (y/n): ")
    if response.lower() == 'y':
        with open('.env', 'w') as f:
            f.write(f"# Server Configuration\n")
            f.write(f"HOST=0.0.0.0\n")
            f.write(f"PORT=8000\n\n")
            f.write(f"# Security\n")
            f.write(f"ADMIN_API_KEY={admin_api_key}\n")
            f.write(f"ENCRYPTION_KEY={encryption_key}\n\n")
            f.write(f"# Upload Settings\n")
            f.write(f"MAX_UPLOAD_SIZE=2147483648\n")
            f.write(f"CHUNK_SIZE=10485760\n")
            f.write(f"TELEGRAM_SPLIT_SIZE=1610612736\n\n")
            f.write(f"# Logging\n")
            f.write(f"LOG_LEVEL=INFO\n")
        print("\n✓ .env file created successfully!")
    else:
        print("\nYou can manually create .env file with these values.")
else:
    print("Note: .env file already exists. Update manually if needed.")
