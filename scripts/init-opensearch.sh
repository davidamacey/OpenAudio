#!/bin/bash

# OpenAudio OpenSearch Initialization Script
# Creates indices for speakers, events, and audio embeddings
# Usage: ./scripts/init-opensearch.sh

set -e

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Source common functions
# shellcheck source=common.sh
if [ -f "$SCRIPT_DIR/common.sh" ]; then
    source "$SCRIPT_DIR/common.sh"
else
    # Inline definitions
    RED='\033[0;31m'
    GREEN='\033[0;32m'
    YELLOW='\033[1;33m'
    BLUE='\033[0;34m'
    NC='\033[0m'

    log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
    log_success() { echo -e "${GREEN}[OK]${NC} $1"; }
    log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
    log_error() { echo -e "${RED}[ERROR]${NC} $1"; }
fi

# Change to project directory
cd "$PROJECT_DIR"

# Load environment
if [ -f ".env" ]; then
    set -a
    # shellcheck source=../.env
    source ./.env
    set +a
fi

# OpenSearch configuration
OPENSEARCH_HOST="${OPENSEARCH_HOST:-localhost}"
OPENSEARCH_PORT="${OPENSEARCH_PORT:-9200}"
OPENSEARCH_URL="http://${OPENSEARCH_HOST}:${OPENSEARCH_PORT}"
OPENSEARCH_USER="${OPENSEARCH_USER:-admin}"
OPENSEARCH_PASSWORD="${OPENSEARCH_INITIAL_ADMIN_PASSWORD:-admin}"

# Index names
SPEAKERS_INDEX="openaudio_speakers"
EVENTS_INDEX="openaudio_events"
EMBEDDINGS_INDEX="openaudio_audio_embeddings"

#######################
# HELPER FUNCTIONS
#######################

# Wait for OpenSearch to be healthy
wait_for_opensearch() {
    log_info "Waiting for OpenSearch to be ready..."

    local MAX_WAIT=120
    local INTERVAL=5
    local ELAPSED=0

    while [ $ELAPSED -lt $MAX_WAIT ]; do
        if curl -sf -u "${OPENSEARCH_USER}:${OPENSEARCH_PASSWORD}" \
            "${OPENSEARCH_URL}/_cluster/health" > /dev/null 2>&1; then
            log_success "OpenSearch is ready"
            return 0
        fi

        sleep $INTERVAL
        ELAPSED=$((ELAPSED + INTERVAL))
        echo -n "."
    done

    echo ""
    log_error "OpenSearch failed to start within ${MAX_WAIT}s"
    return 1
}

# Create index with mapping
create_index() {
    local INDEX_NAME="$1"
    local MAPPING="$2"

    log_info "Creating index: $INDEX_NAME"

    # Check if index exists
    HTTP_CODE=$(curl -sf -o /dev/null -w "%{http_code}" \
        -u "${OPENSEARCH_USER}:${OPENSEARCH_PASSWORD}" \
        "${OPENSEARCH_URL}/${INDEX_NAME}" 2>/dev/null || echo "000")

    if [ "$HTTP_CODE" = "200" ]; then
        log_warn "Index $INDEX_NAME already exists"
        return 0
    fi

    # Create index
    RESPONSE=$(curl -sf -X PUT \
        -u "${OPENSEARCH_USER}:${OPENSEARCH_PASSWORD}" \
        -H "Content-Type: application/json" \
        "${OPENSEARCH_URL}/${INDEX_NAME}" \
        -d "$MAPPING" 2>&1) || {
        log_error "Failed to create index $INDEX_NAME"
        echo "$RESPONSE"
        return 1
    }

    log_success "Created index: $INDEX_NAME"
}

#######################
# INDEX DEFINITIONS
#######################

# Speaker embeddings index (256-dimensional pyannote embeddings)
SPEAKERS_MAPPING='{
  "settings": {
    "index": {
      "knn": true,
      "knn.algo_param.ef_search": 100
    },
    "number_of_shards": 1,
    "number_of_replicas": 0
  },
  "mappings": {
    "properties": {
      "speaker_id": {
        "type": "keyword"
      },
      "collection_id": {
        "type": "keyword"
      },
      "audio_file_id": {
        "type": "keyword"
      },
      "name": {
        "type": "text",
        "fields": {
          "keyword": {
            "type": "keyword"
          }
        }
      },
      "embedding": {
        "type": "knn_vector",
        "dimension": 256,
        "method": {
          "name": "hnsw",
          "space_type": "cosinesimil",
          "engine": "nmslib",
          "parameters": {
            "ef_construction": 128,
            "m": 24
          }
        }
      },
      "created_at": {
        "type": "date"
      },
      "updated_at": {
        "type": "date"
      },
      "metadata": {
        "type": "object",
        "enabled": false
      }
    }
  }
}'

# Sound events index
EVENTS_MAPPING='{
  "settings": {
    "number_of_shards": 1,
    "number_of_replicas": 0,
    "analysis": {
      "analyzer": {
        "event_analyzer": {
          "type": "custom",
          "tokenizer": "standard",
          "filter": ["lowercase", "snowball"]
        }
      }
    }
  },
  "mappings": {
    "properties": {
      "event_id": {
        "type": "keyword"
      },
      "collection_id": {
        "type": "keyword"
      },
      "audio_file_id": {
        "type": "keyword"
      },
      "event_type": {
        "type": "keyword"
      },
      "label": {
        "type": "text",
        "analyzer": "event_analyzer",
        "fields": {
          "keyword": {
            "type": "keyword"
          }
        }
      },
      "confidence": {
        "type": "float"
      },
      "start_time": {
        "type": "float"
      },
      "end_time": {
        "type": "float"
      },
      "source": {
        "type": "keyword"
      },
      "created_at": {
        "type": "date"
      },
      "metadata": {
        "type": "object",
        "enabled": false
      }
    }
  }
}'

# Audio embeddings index (512-dimensional CLAP embeddings)
EMBEDDINGS_MAPPING='{
  "settings": {
    "index": {
      "knn": true,
      "knn.algo_param.ef_search": 100
    },
    "number_of_shards": 1,
    "number_of_replicas": 0
  },
  "mappings": {
    "properties": {
      "embedding_id": {
        "type": "keyword"
      },
      "collection_id": {
        "type": "keyword"
      },
      "audio_file_id": {
        "type": "keyword"
      },
      "chunk_index": {
        "type": "integer"
      },
      "start_time": {
        "type": "float"
      },
      "end_time": {
        "type": "float"
      },
      "embedding": {
        "type": "knn_vector",
        "dimension": 512,
        "method": {
          "name": "hnsw",
          "space_type": "cosinesimil",
          "engine": "nmslib",
          "parameters": {
            "ef_construction": 128,
            "m": 24
          }
        }
      },
      "text_description": {
        "type": "text"
      },
      "created_at": {
        "type": "date"
      },
      "metadata": {
        "type": "object",
        "enabled": false
      }
    }
  }
}'

#######################
# MAIN
#######################

main() {
    echo ""
    echo "=========================================="
    echo "   OpenAudio OpenSearch Initialization   "
    echo "=========================================="
    echo ""

    log_info "OpenSearch URL: $OPENSEARCH_URL"

    # Wait for OpenSearch
    wait_for_opensearch || exit 1

    # Create indices
    create_index "$SPEAKERS_INDEX" "$SPEAKERS_MAPPING"
    create_index "$EVENTS_INDEX" "$EVENTS_MAPPING"
    create_index "$EMBEDDINGS_INDEX" "$EMBEDDINGS_MAPPING"

    # Verify indices
    echo ""
    log_info "Verifying indices..."

    INDICES=$(curl -sf -u "${OPENSEARCH_USER}:${OPENSEARCH_PASSWORD}" \
        "${OPENSEARCH_URL}/_cat/indices?v" 2>/dev/null | grep openaudio || echo "")

    if [ -n "$INDICES" ]; then
        echo "$INDICES"
        echo ""
        log_success "OpenSearch initialization complete"
    else
        log_warn "Could not verify indices"
    fi
}

# Run main
main "$@"
