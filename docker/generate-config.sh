#!/bin/bash
# Save as: seaweed/generate-config.sh

# Create the seaweedfs-config directory if it doesn't exist
mkdir -p seaweed/seaweedfs-config

env_file="./.env"

# Function to generate secure random string
generate_secure_string() {
    local length=${1:-32}
    if command -v openssl >/dev/null 2>&1; then
        openssl rand -base64 $length | tr -d "=+/" | cut -c1-$length
    elif [ -r /dev/urandom ]; then
        head -c $length /dev/urandom | base64 | tr -d "=+/" | cut -c1-$length
    elif command -v python3 >/dev/null 2>&1; then
        python3 -c "import secrets, string; print(''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range($length)))"
    else
        # Fallback method
        echo "$(date +%s%N)$(whoami)$(hostname)$(cat /proc/sys/kernel/random/uuid 2>/dev/null || echo 'fallback')" | sha256sum | cut -d' ' -f1 | head -c $length
    fi
}

# Function to generate JWT secret key (base64 encoded)
generate_jwt_key() {
    if command -v openssl >/dev/null 2>&1; then
        openssl rand -base64 32
    elif [ -r /dev/urandom ]; then
        head -c 32 /dev/urandom | base64
    elif command -v python3 >/dev/null 2>&1; then
        python3 -c "import secrets, base64; print(base64.b64encode(secrets.token_bytes(32)).decode())"
    elif command -v node >/dev/null 2>&1; then
        node -e "console.log(require('crypto').randomBytes(32).toString('base64'))"
    else
        # Fallback method
        echo "$(date +%s%N)$(whoami)$(hostname)$(cat /proc/sys/kernel/random/uuid 2>/dev/null || echo 'fallback')" | sha256sum | cut -d' ' -f1 | head -c 32 | base64
    fi
}

# Function to generate a secure password (8+ chars with mixed case, digits, special chars)
generate_secure_password() {
    local length=${1:-16}
    if command -v openssl >/dev/null 2>&1; then
        openssl rand -base64 $length | tr -d "=+/" | head -c $length
    elif command -v python3 >/dev/null 2>&1; then
        python3 -c "
import secrets, string
chars = string.ascii_letters + string.digits + '!@#$%^&*'
password = ''.join(secrets.choice(chars) for _ in range($length))
# Ensure it has at least one of each required type
if not any(c.isupper() for c in password):
    password = password[:-1] + secrets.choice(string.ascii_uppercase)
if not any(c.islower() for c in password):
    password = password[:-1] + secrets.choice(string.ascii_lowercase)
if not any(c.isdigit() for c in password):
    password = password[:-1] + secrets.choice(string.digits)
if not any(c in '!@#$%^&*' for c in password):
    password = password[:-1] + secrets.choice('!@#$%^&*')
print(password)
"
    else
        # Fallback method
        local base=$(generate_secure_string $length)
        echo "${base}1A!" # Ensure it meets requirements
    fi
}

# Function to update or add environment variable in .env file
update_env_var() {
    local var_name=$1
    local var_value=$2

    if [ ! -f "$env_file" ]; then
        touch "$env_file"
    fi

    if grep -q "^${var_name}=" "$env_file"; then
        # Replace existing variable
        sed -i "s/^${var_name}=.*/${var_name}=${var_value}/" "$env_file"
    else
        # Add new variable
        echo "${var_name}=${var_value}" >>"$env_file"
    fi
}

echo "=== Generating SeaweedFS and OpenSearch Secrets ==="
echo ""

# Generate or check OpenSearch password
if [ -f "$env_file" ]; then
    source $env_file
fi

if [ -z "$OPENSEARCH_INITIAL_ADMIN_PASSWORD" ] || [ "$OPENSEARCH_INITIAL_ADMIN_PASSWORD" = "MySecurePass123!" ]; then
    echo "Generating OpenSearch admin password..."
    OPENSEARCH_INITIAL_ADMIN_PASSWORD=$(generate_secure_password 16)
    update_env_var "OPENSEARCH_INITIAL_ADMIN_PASSWORD" "$OPENSEARCH_INITIAL_ADMIN_PASSWORD"
    echo "✓ Generated OpenSearch password"
else
    echo "✓ OpenSearch password already set"
fi

# Generate JWT secret key
if [ -z "$SEAWEED_JWT_SECRET_KEY" ] || [ "$SEAWEED_JWT_SECRET_KEY" = "your-very-secure-jwt-secret-key-256-bits-long" ]; then
    echo "Generating SeaweedFS JWT secret key..."
    SEAWEED_JWT_SECRET_KEY=$(generate_jwt_key)
    update_env_var "SEAWEED_JWT_SECRET_KEY" "$SEAWEED_JWT_SECRET_KEY"
    echo "✓ Generated JWT secret key"
else
    echo "✓ JWT secret key already set"
fi

# Generate S3 Admin credentials
if [ -z "$SEAWEED_S3_ACCESS_KEY" ] || [ "$SEAWEED_S3_ACCESS_KEY" = "admin-access-key" ]; then
    echo "Generating S3 admin credentials..."
    SEAWEED_S3_ACCESS_KEY="admin-$(generate_secure_string 12)"
    SEAWEED_S3_SECRET_KEY=$(generate_secure_string 32)
    update_env_var "SEAWEED_S3_ACCESS_KEY" "$SEAWEED_S3_ACCESS_KEY"
    update_env_var "SEAWEED_S3_SECRET_KEY" "$SEAWEED_S3_SECRET_KEY"
    echo "✓ Generated S3 admin credentials"
else
    echo "✓ S3 admin credentials already set"
fi

# Generate S3 User credentials
if [ -z "$SEAWEED_S3_USER_ACCESS_KEY" ] || [ "$SEAWEED_S3_USER_ACCESS_KEY" = "user-access-key" ]; then
    echo "Generating S3 user credentials..."
    SEAWEED_S3_USER_ACCESS_KEY="user-$(generate_secure_string 12)"
    SEAWEED_S3_USER_SECRET_KEY=$(generate_secure_string 32)
    update_env_var "SEAWEED_S3_USER_ACCESS_KEY" "$SEAWEED_S3_USER_ACCESS_KEY"
    update_env_var "SEAWEED_S3_USER_SECRET_KEY" "$SEAWEED_S3_USER_SECRET_KEY"
    echo "✓ Generated S3 user credentials"
else
    echo "✓ S3 user credentials already set"
fi

# Re-source the .env file to get all updated values
source $env_file

# Generate security.toml with environment variables
cat >seaweed/seaweedfs-config/security.toml <<EOF
[jwt.signing]
key = "${SEAWEED_JWT_SECRET_KEY}"
expires_after_seconds = 3600

[jwt.signing.read]
key = "${SEAWEED_JWT_SECRET_KEY}"
expires_after_seconds = 3600

[jwt.signing.write]
key = "${SEAWEED_JWT_SECRET_KEY}" 
expires_after_seconds = 3600

[jwt.filer_signing]
key = "${SEAWEED_JWT_SECRET_KEY}"
expires_after_seconds = 3600

[jwt.filer_signing.read]
key = "${SEAWEED_JWT_SECRET_KEY}"
expires_after_seconds = 3600

[jwt.filer_signing.write]
key = "${SEAWEED_JWT_SECRET_KEY}"
expires_after_seconds = 3600
EOF

# Generate s3.json with environment variables
cat >seaweed/seaweedfs-config/s3.json <<EOF
{
  "identities": [
    {
      "name": "admin",
      "credentials": [
        {
          "accessKey": "${SEAWEED_S3_ACCESS_KEY}",
          "secretKey": "${SEAWEED_S3_SECRET_KEY}"
        }
      ],
      "actions": [
        "Admin",
        "Read",
        "ReadAcp",
        "List",
        "Tagging",
        "Write",
        "WriteAcp"
      ]
    },
    {
      "name": "user",
      "credentials": [
        {
          "accessKey": "${SEAWEED_S3_USER_ACCESS_KEY}",
          "secretKey": "${SEAWEED_S3_USER_SECRET_KEY}"
        }
      ],
      "actions": [
        "Read",
        "List",
        "Write"
      ]
    }
  ]
}
EOF

echo ""
echo "=== Configuration Summary ==="
echo "OpenSearch Admin Password: $OPENSEARCH_INITIAL_ADMIN_PASSWORD"
echo "SeaweedFS JWT Secret: $SEAWEED_JWT_SECRET_KEY"
echo "S3 Admin Access Key: $SEAWEED_S3_ACCESS_KEY"
echo "S3 Admin Secret Key: $SEAWEED_S3_SECRET_KEY"
echo "S3 User Access Key: $SEAWEED_S3_USER_ACCESS_KEY"
echo "S3 User Secret Key: $SEAWEED_S3_USER_SECRET_KEY"
echo ""
echo "✅ All secrets generated and saved to $env_file"
echo ""
echo "=== Starting Configuration File Generation ==="
