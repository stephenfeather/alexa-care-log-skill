#!/bin/bash
# Setup SES for Care Log skill
# This script helps verify your email sender identity

set -e

echo "=== Care Log SES Setup ==="
echo ""

# Check for AWS CLI
if ! command -v aws &> /dev/null; then
    echo "Error: AWS CLI is not installed"
    echo "Install it from: https://aws.amazon.com/cli/"
    exit 1
fi

# Get email address
read -p "Enter the email address to verify for sending reports: " EMAIL

if [[ -z "$EMAIL" ]]; then
    echo "Error: Email address is required"
    exit 1
fi

echo ""
echo "Verifying email identity: $EMAIL"
echo ""

# Verify email identity
aws ses verify-email-identity --email-address "$EMAIL"

echo "Verification email sent to $EMAIL"
echo ""
echo "IMPORTANT: Check your inbox and click the verification link!"
echo ""
echo "To check verification status, run:"
echo "  aws ses get-identity-verification-attributes --identities $EMAIL"
echo ""
echo "=== SES Sandbox Note ==="
echo ""
echo "By default, SES is in sandbox mode. This means:"
echo "  - You can only send to verified email addresses"
echo "  - Sending is limited to 200 emails per 24 hours"
echo ""
echo "For production use, request to move out of sandbox:"
echo "  1. Go to AWS Console > SES > Account Dashboard"
echo "  2. Click 'Request production access'"
echo "  3. Fill out the form describing your use case"
echo ""
echo "For development/testing, you can:"
echo "  - Verify additional recipient emails with:"
echo "    aws ses verify-email-identity --email-address recipient@example.com"
echo ""
