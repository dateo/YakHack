#!/bin/bash
# SeaweedFS S3 API - List All Buckets and Files

# Configuration
SEAWEED_ENDPOINT="http://10.209.11.100:8333"
ACCESS_KEY="admin-PcVuGw1dRqD2"
SECRET_KEY="4gdgP7g9AZKrAK8XtStsdtFfo7OYEDNb"
REGION="us-east-1"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
PURPLE='\033[0;35m'
NC='\033[0m' # No Color

echo -e "${BLUE}🌊 SeaweedFS S3 Storage Explorer${NC}"
echo "================================="

# Function to create AWS v4 signature
create_aws_signature() {
    local METHOD="$1"
    local URI="$2"
    local QUERY_STRING="$3"
    local PAYLOAD="$4"

    local DATE=$(date -u +'%Y%m%d')
    local TIMESTAMP=$(date -u +'%Y%m%dT%H%M%SZ')
    local HOST=$(echo "$SEAWEED_ENDPOINT" | sed 's|http://||' | sed 's|https://||' | cut -d'/' -f1)

    # Step 1: Create canonical request
    local CANONICAL_HEADERS="host:${HOST}"$'\n'"x-amz-date:${TIMESTAMP}"$'\n'
    local SIGNED_HEADERS="host;x-amz-date"

    local PAYLOAD_HASH
    if [[ -n "$PAYLOAD" ]]; then
        PAYLOAD_HASH=$(echo -n "$PAYLOAD" | sha256sum | awk '{print $1}')
    else
        PAYLOAD_HASH=$(echo -n "" | sha256sum | awk '{print $1}')
    fi

    local CANONICAL_REQUEST="${METHOD}"$'\n'"${URI}"$'\n'"${QUERY_STRING}"$'\n'"${CANONICAL_HEADERS}"$'\n'"${SIGNED_HEADERS}"$'\n'"${PAYLOAD_HASH}"

    # Step 2: Create string to sign
    local ALGORITHM="AWS4-HMAC-SHA256"
    local CREDENTIAL_SCOPE="${DATE}/${REGION}/s3/aws4_request"
    local CANONICAL_REQUEST_HASH=$(echo -n "$CANONICAL_REQUEST" | sha256sum | awk '{print $1}')

    local STRING_TO_SIGN="${ALGORITHM}"$'\n'"${TIMESTAMP}"$'\n'"${CREDENTIAL_SCOPE}"$'\n'"${CANONICAL_REQUEST_HASH}"

    # Step 3: Calculate signature
    local DATE_KEY=$(echo -n "${DATE}" | openssl dgst -sha256 -mac HMAC -macopt "key:AWS4${SECRET_KEY}" -binary | xxd -p -c 256)
    local DATE_REGION_KEY=$(echo -n "${REGION}" | openssl dgst -sha256 -mac HMAC -macopt "hexkey:${DATE_KEY}" -binary | xxd -p -c 256)
    local DATE_REGION_SERVICE_KEY=$(echo -n "s3" | openssl dgst -sha256 -mac HMAC -macopt "hexkey:${DATE_REGION_KEY}" -binary | xxd -p -c 256)
    local SIGNING_KEY=$(echo -n "aws4_request" | openssl dgst -sha256 -mac HMAC -macopt "hexkey:${DATE_REGION_SERVICE_KEY}" -binary | xxd -p -c 256)
    local SIGNATURE=$(echo -n "$STRING_TO_SIGN" | openssl dgst -sha256 -mac HMAC -macopt "hexkey:${SIGNING_KEY}" | awk '{print $2}')

    # Export variables instead of echoing them
    export REQUEST_TIMESTAMP="$TIMESTAMP"
    export REQUEST_SIGNATURE="$SIGNATURE"
    export REQUEST_CREDENTIAL_SCOPE="$CREDENTIAL_SCOPE"
    export REQUEST_SIGNED_HEADERS="$SIGNED_HEADERS"
    export REQUEST_HOST="$HOST"
}

# Function to make authenticated S3 request
make_s3_request() {
    local METHOD="$1"
    local URI="$2"
    local QUERY_STRING="$3"
    local PAYLOAD="$4"

    # Create signature
    create_aws_signature "$METHOD" "$URI" "$QUERY_STRING" "$PAYLOAD"

    # Build authorization header
    local AUTH_HEADER="AWS4-HMAC-SHA256 Credential=${ACCESS_KEY}/${REQUEST_CREDENTIAL_SCOPE}, SignedHeaders=${REQUEST_SIGNED_HEADERS}, Signature=${REQUEST_SIGNATURE}"

    # Make request
    local URL="${SEAWEED_ENDPOINT}${URI}"
    if [[ -n "$QUERY_STRING" ]]; then
        URL="${URL}?${QUERY_STRING}"
    fi

    curl -s -X "$METHOD" "$URL" \
        -H "Host: ${REQUEST_HOST}" \
        -H "x-amz-date: ${REQUEST_TIMESTAMP}" \
        -H "Authorization: ${AUTH_HEADER}"
}

# Function to format file size
format_size() {
    local size=$1
    if [[ -z "$size" ]] || [[ "$size" == "0" ]]; then
        echo "0 B"
        return
    fi

    local units=("B" "KB" "MB" "GB" "TB")
    local unit=0

    while [[ $size -gt 1024 ]] && [[ $unit -lt 4 ]]; do
        size=$((size / 1024))
        unit=$((unit + 1))
    done

    echo "${size} ${units[$unit]}"
}

# Function to extract bucket names from XML
extract_bucket_names() {
    local xml="$1"
    # Extract bucket names using grep and sed
    echo "$xml" | grep -o '<Name>[^<]*</Name>' | sed 's/<Name>//g' | sed 's/<\/Name>//g'
}

# Function to extract file info from XML
extract_file_info() {
    local xml="$1"
    # Use xmllint if available, otherwise use grep/sed
    if command -v xmllint &>/dev/null; then
        echo "$xml" | xmllint --format - 2>/dev/null | grep -A 4 '<Contents>' | while IFS= read -r line; do
            if [[ "$line" == *"<Key>"* ]]; then
                key=$(echo "$line" | sed 's/.*<Key>\([^<]*\)<\/Key>.*/\1/')
                echo -n "KEY:$key;"
            elif [[ "$line" == *"<Size>"* ]]; then
                size=$(echo "$line" | sed 's/.*<Size>\([^<]*\)<\/Size>.*/\1/')
                echo -n "SIZE:$size;"
            elif [[ "$line" == *"<LastModified>"* ]]; then
                modified=$(echo "$line" | sed 's/.*<LastModified>\([^<]*\)<\/LastModified>.*/\1/')
                echo "MODIFIED:$modified"
            fi
        done
    else
        # Fallback method using grep/sed
        echo "$xml" | grep -o '<Key>[^<]*</Key>\|<Size>[^<]*</Size>\|<LastModified>[^<]*</LastModified>' |
            sed 's/<Key>/KEY:/g; s/<\/Key>/;/g; s/<Size>/SIZE:/g; s/<\/Size>/;/g; s/<LastModified>/MODIFIED:/g; s/<\/LastModified>//g' |
            paste -d '' - - - | sed 's/;SIZE/;SIZE/g; s/;MODIFIED/;MODIFIED/g'
    fi
}

# Function to parse date
parse_date() {
    local iso_date="$1"
    if command -v date &>/dev/null; then
        # Try to parse ISO date
        date -d "$iso_date" '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo "$iso_date"
    else
        echo "$iso_date"
    fi
}

echo -e "${CYAN}📡 Connecting to SeaweedFS S3 API...${NC}"
echo "Endpoint: $SEAWEED_ENDPOINT"
echo ""

# Step 1: Get list of buckets
echo -e "${YELLOW}📋 Fetching bucket list...${NC}"
BUCKET_RESPONSE=$(make_s3_request "GET" "/" "" "")

if [[ "$BUCKET_RESPONSE" == *"<Error>"* ]]; then
    echo -e "${RED}❌ Failed to list buckets${NC}"
    echo "Error: $BUCKET_RESPONSE"
    exit 1
fi

# Extract bucket names
BUCKET_NAMES=$(extract_bucket_names "$BUCKET_RESPONSE")

if [[ -z "$BUCKET_NAMES" ]]; then
    echo -e "${YELLOW}📭 No buckets found${NC}"
    echo ""
    echo -e "${BLUE}💡 To create a bucket, you can use:${NC}"
    echo "aws s3 mb s3://my-bucket --endpoint-url=$SEAWEED_ENDPOINT"
    echo ""
    echo -e "${GREEN}✅ S3 API is working correctly!${NC}"
    exit 0
fi

# Count buckets
BUCKET_COUNT=$(echo "$BUCKET_NAMES" | wc -l)
echo -e "${GREEN}✅ Found $BUCKET_COUNT bucket(s)${NC}"
echo ""

TOTAL_FILES=0
TOTAL_SIZE=0

# Step 2: List contents of each bucket
while IFS= read -r bucket_name; do
    [[ -z "$bucket_name" ]] && continue

    echo -e "${PURPLE}📁 Bucket: ${bucket_name}${NC}"
    echo "   └── Contents:"

    # Get bucket contents
    CONTENT_RESPONSE=$(make_s3_request "GET" "/${bucket_name}" "" "")

    if [[ "$CONTENT_RESPONSE" == *"<Error>"* ]]; then
        echo -e "       ${RED}❌ Error accessing bucket${NC}"
        echo "       $CONTENT_RESPONSE"
        continue
    fi

    # Extract file information
    FILE_COUNT=0
    BUCKET_SIZE=0

    if [[ "$CONTENT_RESPONSE" == *"<Contents>"* ]]; then
        # Process each file
        extract_file_info "$CONTENT_RESPONSE" | while IFS= read -r line; do
            [[ -z "$line" ]] && continue

            # Parse the line
            KEY=$(echo "$line" | grep -o 'KEY:[^;]*' | cut -d: -f2)
            SIZE=$(echo "$line" | grep -o 'SIZE:[^;]*' | cut -d: -f2)
            MODIFIED=$(echo "$line" | grep -o 'MODIFIED:.*' | cut -d: -f2-)

            if [[ -n "$KEY" ]]; then
                FILE_COUNT=$((FILE_COUNT + 1))
                TOTAL_FILES=$((TOTAL_FILES + 1))

                if [[ -n "$SIZE" ]] && [[ "$SIZE" =~ ^[0-9]+$ ]]; then
                    BUCKET_SIZE=$((BUCKET_SIZE + SIZE))
                    TOTAL_SIZE=$((TOTAL_SIZE + SIZE))
                    FORMATTED_SIZE=$(format_size "$SIZE")
                else
                    FORMATTED_SIZE="Unknown"
                fi

                FORMATTED_DATE=$(parse_date "$MODIFIED")

                echo -e "       ${CYAN}📄 ${KEY}${NC}"
                echo -e "           Size: ${FORMATTED_SIZE}"
                echo -e "           Modified: ${FORMATTED_DATE}"
            fi
        done

        # Count files in this bucket
        FILE_COUNT=$(echo "$CONTENT_RESPONSE" | grep -c '<Contents>')
        if [[ $FILE_COUNT -gt 0 ]]; then
            echo -e "   ${GREEN}└── Total: $FILE_COUNT file(s)${NC}"
        fi
    else
        echo -e "       ${YELLOW}📭 Empty bucket${NC}"
    fi

    echo ""

done <<<"$BUCKET_NAMES"

# Summary
echo -e "${BLUE}📊 Summary${NC}"
echo "==========="
echo -e "Total Buckets: ${GREEN}$BUCKET_COUNT${NC}"
echo -e "Total Files: ${GREEN}$TOTAL_FILES${NC}"
if [[ $TOTAL_SIZE -gt 0 ]]; then
    FORMATTED_TOTAL_SIZE=$(format_size "$TOTAL_SIZE")
    echo -e "Total Size: ${GREEN}$FORMATTED_TOTAL_SIZE${NC}"
fi
echo ""
echo -e "${GREEN}✅ SeaweedFS S3 storage exploration complete!${NC}"

# Provide usage examples
echo ""
echo -e "${BLUE}💡 Useful Commands:${NC}"
echo "List buckets:"
echo "  aws s3 ls --endpoint-url=$SEAWEED_ENDPOINT"
echo ""
echo "List files in bucket:"
echo "  aws s3 ls s3://BUCKET_NAME --endpoint-url=$SEAWEED_ENDPOINT"
echo ""
echo "Upload file:"
echo "  aws s3 cp file.mp3 s3://BUCKET_NAME/ --endpoint-url=$SEAWEED_ENDPOINT"
echo ""
echo "Download file:"
echo "  aws s3 cp s3://BUCKET_NAME/file.mp3 . --endpoint-url=$SEAWEED_ENDPOINT"
