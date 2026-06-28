Let me build this systematically — one component at a time, in pipeline order.

---

# Code Snippets — Chase Travel Agent Vacation Planning Pipeline

---

## 1. ECS Request Handler — Entry Point

```python
import boto3
import json
import uuid
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()

bedrock_client    = boto3.client('bedrock-runtime', region_name='us-east-1')
comprehend_client = boto3.client('comprehend',       region_name='us-east-1')
dynamodb          = boto3.resource('dynamodb',       region_name='us-east-1')
session_table     = dynamodb.Table('travel-agent-sessions')

# --------------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------------
@app.get("/health")
def health():
    return {"status": "ok"}

# --------------------------------------------------------
# TRAVEL SEARCH ENDPOINT
# Receives advisor natural language travel request
# Returns structured itinerary response
# --------------------------------------------------------
@app.post("/travel/search")
async def travel_search(request: Request):
    body       = await request.json()
    user_query = body.get("query", "")
    session_id = body.get("session_id", str(uuid.uuid4()))

    # --------------------------------------------------------
    # FETCH CHAT HISTORY FROM DYNAMODB
    # Injects prior turns into prompt for multi-turn context
    # --------------------------------------------------------
    session_item = session_table.get_item(
        Key={"session_id": session_id}
    ).get("Item", {})

    chat_history = session_item.get("chat_history", [])

    # --------------------------------------------------------
    # START PARALLEL REDACTION ASYNC
    # Scans input for PII before LLM call
    # Non-blocking — result used for output redaction
    # --------------------------------------------------------
    pii_response = comprehend_client.detect_pii_entities(
        Text=user_query,
        LanguageCode='en'
    )
    pii_entities = pii_response.get("Entities", [])

    # Mask detected PII before sending to LLM
    redacted_query = user_query
    for entity in sorted(pii_entities,
                         key=lambda x: x['BeginOffset'],
                         reverse=True):
        redacted_query = (
            redacted_query[:entity['BeginOffset']]
            + f"[{entity['Type']}]"
            + redacted_query[entity['EndOffset']:]
        )

    print(f"session_id: {session_id}")
    print(f"original query length: {len(user_query)}")
    print(f"pii entities detected: {len(pii_entities)}")

    return {
        "session_id":     session_id,
        "redacted_query": redacted_query,
        "chat_history":   chat_history
    }
```

---

## 2. LLM Intent Classification — Parallel Calls (Claude Sonnet 4)

```python
import boto3
import json
import concurrent.futures

bedrock_client = boto3.client('bedrock-runtime', region_name='us-east-1')

MODEL_ID = "anthropic.claude-sonnet-4-5"

# --------------------------------------------------------
# SYSTEM PROMPT — ACTIVITY + QUERY EXTRACTION
# Extracts semantic intent from advisor's travel request
# --------------------------------------------------------
ACTIVITY_EXTRACTION_PROMPT = """
You are a travel intent extraction system for Chase Travel.
Given a travel advisor's natural language request, extract:
- activity_name: short label for the primary activity type
- detailed_query: full semantic description of what the customer wants

Return ONLY valid JSON. No preamble. No explanation.
Format:
{
  "activity_name": "<short activity label>",
  "detailed_query": "<full semantic description>"
}
"""

# --------------------------------------------------------
# SYSTEM PROMPT — FILTER EXTRACTION
# Extracts structured filters from advisor's travel request
# --------------------------------------------------------
FILTER_EXTRACTION_PROMPT = """
You are a travel filter extraction system for Chase Travel.
Given a travel advisor's natural language request, extract
structured filters for OpenSearch query construction.

Return ONLY valid JSON. No preamble. No explanation.
Format:
{
  "city":               "<destination city or null>",
  "state":              "<state or null>",
  "country":            "<destination country or null>",
  "time_of_day":        "<morning|afternoon|evening|null>",
  "activity_setting":   "<indoor|outdoor|mixed|null>",
  "weather":            "<preferred weather or null>",
  "duration":           <trip duration in days as integer or null>,
  "accessibility_info": "<accessibility requirements or null>",
  "usd_fare":           <budget ceiling in USD as integer or null>,
  "coordinates":        "<lat,lon or null>"
}
"""

# --------------------------------------------------------
# SINGLE BEDROCK CALL
# Used by both parallel extraction threads
# --------------------------------------------------------
def call_bedrock(system_prompt, user_message, call_label):
    """
    Calls Claude Sonnet 4 via Bedrock.
    Returns parsed JSON dict.
    Raises on parse failure.
    """
    print(f"[{call_label}] starting bedrock call")

    response = bedrock_client.invoke_model(
        modelId=MODEL_ID,
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 512,
            "system": system_prompt,
            "messages": [
                {"role": "user", "content": user_message}
            ]
        }),
        contentType="application/json",
        accept="application/json"
    )

    response_body = json.loads(
        response['body'].read()
    )
    raw_text = response_body['content'][0]['text']

    print(f"[{call_label}] response received")

    return json.loads(raw_text)

# --------------------------------------------------------
# PARALLEL INTENT CLASSIFICATION
# Runs activity extraction and filter extraction simultaneously
# Combined wait = max(call1, call2), not sum
# --------------------------------------------------------
def run_parallel_intent_classification(redacted_query):
    """
    Runs two LLM extraction calls in parallel.
    Returns (activity_result, filter_result) tuple.
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:

        future_activity = executor.submit(
            call_bedrock,
            ACTIVITY_EXTRACTION_PROMPT,
            redacted_query,
            "ACTIVITY_EXTRACTION"
        )

        future_filters = executor.submit(
            call_bedrock,
            FILTER_EXTRACTION_PROMPT,
            redacted_query,
            "FILTER_EXTRACTION"
        )

        activity_result = future_activity.result()
        filter_result   = future_filters.result()

    print(f"activity_name: {activity_result.get('activity_name')}")
    print(f"filters extracted: {list(filter_result.keys())}")

    return activity_result, filter_result
```

---

## 3. Embeddings Generation — Parallel (Titan Embeddings v2)

```python
import boto3
import json
import concurrent.futures

bedrock_client = boto3.client('bedrock-runtime', region_name='us-east-1')

EMBEDDING_MODEL_ID = "amazon.titan-embed-text-v2:0"

# --------------------------------------------------------
# SINGLE EMBEDDING CALL
# Used by both parallel embedding threads
# --------------------------------------------------------
def generate_embedding(text, label):
    """
    Generates dense vector embedding via Titan Embeddings v2.
    Returns embedding as list of floats.
    """
    print(f"[{label}] generating embedding for: {text[:80]}")

    response = bedrock_client.invoke_model(
        modelId=EMBEDDING_MODEL_ID,
        body=json.dumps({
            "inputText": text,
            "dimensions": 1024,
            "normalize": True
        }),
        contentType="application/json",
        accept="application/json"
    )

    response_body = json.loads(response['body'].read())
    embedding     = response_body['embedding']

    print(f"[{label}] embedding dim: {len(embedding)}")

    return embedding

# --------------------------------------------------------
# PARALLEL EMBEDDING GENERATION
# Embeds activity_name and detailed_query simultaneously
# Both vectors used in OpenSearch hybrid DSL query
# --------------------------------------------------------
def run_parallel_embeddings(activity_name, detailed_query):
    """
    Generates two embeddings in parallel.
    Returns (activity_embedding, query_embedding) tuple.
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:

        future_activity_emb = executor.submit(
            generate_embedding,
            activity_name,
            "ACTIVITY_NAME_EMBED"
        )

        future_query_emb = executor.submit(
            generate_embedding,
            detailed_query,
            "DETAILED_QUERY_EMBED"
        )

        activity_embedding = future_activity_emb.result()
        query_embedding    = future_query_emb.result()

    return activity_embedding, query_embedding
```

---

## 4. DSL Builder — Dynamic OpenSearch Query Construction

```python
# --------------------------------------------------------
# DSL BUILDER
# Constructs hybrid OpenSearch query combining:
#   - Vector similarity (kNN) on both embeddings
#   - Hard structured filters from LLM extraction
# Hard filters are non-negotiable constraints
# Vector similarity ranks within filtered results
# --------------------------------------------------------
def build_opensearch_dsl(
    activity_embedding,
    query_embedding,
    filters,
    top_k=10
):
    """
    Builds OpenSearch DSL query dict.
    Combines kNN vector search with structured filter clauses.
    Returns query dict ready for OpenSearch client.
    """

    # --------------------------------------------------------
    # HARD FILTER CLAUSES
    # Only applied if filter value is not null
    # --------------------------------------------------------
    filter_clauses = []

    if filters.get("country"):
        filter_clauses.append({
            "term": {"country.keyword": filters["country"]}
        })

    if filters.get("city"):
        filter_clauses.append({
            "term": {"city.keyword": filters["city"]}
        })

    if filters.get("usd_fare"):
        filter_clauses.append({
            "range": {"usd_fare": {"lte": filters["usd_fare"]}}
        })

    if filters.get("duration"):
        filter_clauses.append({
            "range": {
                "duration_days": {
                    "gte": filters["duration"] - 1,
                    "lte": filters["duration"] + 1
                }
            }
        })

    if filters.get("activity_setting"):
        filter_clauses.append({
            "term": {
                "activity_setting.keyword": filters["activity_setting"]
            }
        })

    if filters.get("accessibility_info"):
        filter_clauses.append({
            "term": {"accessibility_friendly": True}
        })

    # --------------------------------------------------------
    # HYBRID DSL — kNN + BOOL FILTER
    # kNN scores semantic similarity
    # Bool filter enforces hard constraints
    # --------------------------------------------------------
    dsl_query = {
        "size": top_k,
        "query": {
            "bool": {
                "must": [
                    {
                        "knn": {
                            "activity_name_vector": {
                                "vector": activity_embedding,
                                "k": top_k
                            }
                        }
                    },
                    {
                        "knn": {
                            "detailed_query_vector": {
                                "vector": query_embedding,
                                "k": top_k
                            }
                        }
                    }
                ],
                "filter": filter_clauses
            }
        },
        "_source": [
            "destination",
            "activity_name",
            "activity_description",
            "vendor_name",
            "vendor_category",
            "usd_fare",
            "duration_days",
            "activity_setting",
            "day_plan",
            "accessibility_friendly"
        ]
    }

    print(f"DSL built with {len(filter_clauses)} hard filters")
    print(f"top_k: {top_k}")

    return dsl_query
```

---

## 5. OpenSearch Retrieval — Vector Search Execution

```python
from opensearchpy import OpenSearch, RequestsHttpConnection
from requests_aws4auth import AWS4Auth
import boto3

# --------------------------------------------------------
# OPENSEARCH CLIENT SETUP
# Uses AWS4Auth for IAM-based authentication
# Runs within JPMC VPC via VPC endpoint
# --------------------------------------------------------
def get_opensearch_client(host, region='us-east-1'):
    """
    Returns authenticated OpenSearch client.
    Uses IAM role credentials — no hardcoded keys.
    """
    credentials = boto3.Session().get_credentials()
    awsauth = AWS4Auth(
        credentials.access_key,
        credentials.secret_key,
        region,
        'es',
        session_token=credentials.token
    )

    client = OpenSearch(
        hosts=[{'host': host, 'port': 443}],
        http_auth=awsauth,
        use_ssl=True,
        verify_certs=True,
        connection_class=RequestsHttpConnection
    )
    return client

# --------------------------------------------------------
# EXECUTE SEARCH QUERY
# Returns list of hit source documents
# --------------------------------------------------------
def execute_opensearch_query(client, index_name, dsl_query):
    """
    Executes DSL query against OpenSearch index.
    Returns retrieved source documents as list.
    Raises on empty result set.
    """
    response = client.search(
        index=index_name,
        body=dsl_query
    )

    hits = response['hits']['hits']

    print(f"OpenSearch hits returned: {len(hits)}")
    print(f"Max score: {response['hits'].get('max_score')}")

    if len(hits) == 0:
        raise Exception(
            "OpenSearch returned zero hits — "
            "check index, filters, or embedding alignment"
        )

    return [hit['_source'] for hit in hits]
```

---

## 6. Response Preparation — Itinerary Generation (Claude Sonnet 4)

```python
import boto3
import json

bedrock_client = boto3.client('bedrock-runtime', region_name='us-east-1')

MODEL_ID = "anthropic.claude-sonnet-4-5"

# --------------------------------------------------------
# SYSTEM PROMPT — ITINERARY GENERATION RUBRIC
# Defines persona, output format, and field requirements
# Instructs model to ground claims in retrieved context
# --------------------------------------------------------
ITINERARY_SYSTEM_PROMPT = """
You are a Chase Travel Agent AI assistant helping travel advisors
build personalized trip itineraries for Chase customers.

You will receive:
1. The advisor's original travel request
2. Retrieved historical travel records from our database

Your task is to generate a structured day-by-day itinerary.

RULES:
- Base all vendor names, pricing, and destination details
  on the retrieved context provided. Do not invent details.
- If a required field cannot be populated from the context,
  use the most relevant historical record available as a default.
- Always return valid JSON matching the rubric below.
- Do not include preamble, explanation, or markdown.

OUTPUT RUBRIC (return exactly this structure):
{
  "destination": "<city, country>",
  "duration_days": <integer>,
  "estimated_total_usd": <integer>,
  "days": [
    {
      "day": <integer>,
      "theme": "<day theme>",
      "activities": [
        {
          "time_of_day":   "<morning|afternoon|evening>",
          "activity":      "<activity description>",
          "vendor":        "<vendor name>",
          "category":      "<vendor category>",
          "estimated_usd": <integer>
        }
      ]
    }
  ],
  "accessibility_notes": "<notes or null>",
  "advisor_notes":       "<anything the advisor should flag to customer>"
}
"""

# --------------------------------------------------------
# BUILD USER MESSAGE
# Injects retrieved context + original query + chat history
# --------------------------------------------------------
def build_itinerary_prompt(
    original_query,
    retrieved_docs,
    chat_history
):
    """
    Builds the user message for itinerary generation.
    Combines advisor query, retrieved context, and prior turns.
    """
    context_block = json.dumps(retrieved_docs, indent=2)

    history_block = ""
    if chat_history:
        history_block = "\n\nPRIOR CONVERSATION:\n"
        for turn in chat_history[-4:]:   # last 4 turns only
            role    = turn.get("role", "")
            content = turn.get("content", "")
            history_block += f"{role.upper()}: {content}\n"

    user_message = f"""
ADVISOR REQUEST:
{original_query}
{history_block}
RETRIEVED HISTORICAL TRAVEL CONTEXT:
{context_block}

Generate the itinerary now.
"""
    return user_message

# --------------------------------------------------------
# GENERATE ITINERARY
# Final LLM call — returns structured itinerary JSON
# --------------------------------------------------------
def generate_itinerary(original_query, retrieved_docs, chat_history):
    """
    Calls Claude Sonnet 4 to generate structured itinerary.
    Returns parsed itinerary dict.
    """
    user_message = build_itinerary_prompt(
        original_query,
        retrieved_docs,
        chat_history
    )

    response = bedrock_client.invoke_model(
        modelId=MODEL_ID,
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 2048,
            "system": ITINERARY_SYSTEM_PROMPT,
            "messages": [
                {"role": "user", "content": user_message}
            ]
        }),
        contentType="application/json",
        accept="application/json"
    )

    response_body = json.loads(response['body'].read())
    raw_text      = response_body['content'][0]['text']

    itinerary = json.loads(raw_text)

    print(f"itinerary generated for: {itinerary.get('destination')}")
    print(f"duration: {itinerary.get('duration_days')} days")
    print(f"estimated total: ${itinerary.get('estimated_total_usd')}")

    return itinerary
```

---

## 7. Session State — DynamoDB Read and Write

```python
import boto3
from datetime import datetime, timezone

dynamodb      = boto3.resource('dynamodb', region_name='us-east-1')
session_table = dynamodb.Table('travel-agent-sessions')

# --------------------------------------------------------
# WRITE SESSION STATE
# Appends current turn to chat history
# DynamoDB TTL set to 24 hours for session cleanup
# --------------------------------------------------------
def save_session(session_id, user_query, itinerary_response):
    """
    Saves current turn to DynamoDB session record.
    Appends to existing chat_history list.
    Sets TTL for automatic expiry after 24 hours.
    """
    now     = datetime.now(timezone.utc)
    ttl     = int(now.timestamp()) + (24 * 60 * 60)

    new_turns = [
        {"role": "user",      "content": user_query},
        {"role": "assistant", "content": str(itinerary_response)}
    ]

    session_table.update_item(
        Key={"session_id": session_id},
        UpdateExpression=(
            "SET chat_history = list_append("
            "  if_not_exists(chat_history, :empty), :new_turns"
            "), updated_at = :ts, #ttl = :ttl"
        ),
        ExpressionAttributeNames={"#ttl": "ttl"},
        ExpressionAttributeValues={
            ":new_turns": new_turns,
            ":empty":     [],
            ":ts":        now.isoformat(),
            ":ttl":       ttl
        }
    )

    print(f"session saved: {session_id}")

# --------------------------------------------------------
# READ SESSION STATE
# Returns chat history for prompt injection
# Returns empty list if session does not exist
# --------------------------------------------------------
def load_session(session_id):
    """
    Loads chat history from DynamoDB.
    Returns list of turn dicts.
    Returns empty list if no session found.
    """
    item = session_table.get_item(
        Key={"session_id": session_id}
    ).get("Item", {})

    chat_history = item.get("chat_history", [])

    print(f"session loaded: {session_id} "
          f"— {len(chat_history)} prior turns")

    return chat_history
```

---

## 8. SNS Alerting — Pipeline Failure and Completion

```python
import boto3

sns_client = boto3.client('sns', region_name='us-east-1')

ALERT_TOPIC_ARN    = "arn:aws:sns:us-east-1:123456789:travel-agent-alerts"
COMPLETE_TOPIC_ARN = "arn:aws:sns:us-east-1:123456789:travel-agent-complete"

# --------------------------------------------------------
# ALERT ON PIPELINE FAILURE
# Triggered on any unhandled exception in the pipeline
# --------------------------------------------------------
def alert_on_failure(session_id, stage, error_message):
    """
    Publishes failure alert to SNS.
    Includes session_id, failed stage, and error detail.
    """
    message = (
        f"Travel Agent Pipeline FAILED\n"
        f"session_id : {session_id}\n"
        f"stage      : {stage}\n"
        f"error      : {error_message}"
    )

    sns_client.publish(
        TopicArn=ALERT_TOPIC_ARN,
        Subject="Travel Agent Pipeline Failure",
        Message=message
    )

    print(f"alert published for session: {session_id} at stage: {stage}")

# --------------------------------------------------------
# NOTIFY ON COMPLETION
# Published after itinerary successfully returned
# --------------------------------------------------------
def notify_on_completion(session_id, destination, duration_days):
    """
    Publishes completion notification to SNS.
    Downstream monitoring consumes this for SLA tracking.
    """
    message = (
        f"Travel Agent itinerary complete\n"
        f"session_id    : {session_id}\n"
        f"destination   : {destination}\n"
        f"duration_days : {duration_days}"
    )

    sns_client.publish(
        TopicArn=COMPLETE_TOPIC_ARN,
        Subject="Travel Agent Pipeline Complete",
        Message=message
    )

    print(f"completion notification sent for session: {session_id}")
```

---

## Summary — What Each Snippet Covers

| Snippet | File | What It Demonstrates |
|---|---|---|
| 1 | `request_handler.py` | ECS entry point, DynamoDB session load, Comprehend PII redaction |
| 2 | `intent_classification.py` | Parallel Claude Sonnet 4 calls, activity extraction, filter extraction |
| 3 | `embeddings.py` | Parallel Titan Embeddings v2, dual vector generation |
| 4 | `dsl_builder.py` | Hybrid OpenSearch DSL, hard filter clauses, kNN vector query |
| 5 | `opensearch_retrieval.py` | AWS4Auth, VPC endpoint, vector search execution |
| 6 | `response_preparation.py` | Itinerary generation, rubric-based system prompt, context injection |
| 7 | `session_state.py` | DynamoDB read/write, chat history, TTL session expiry |
| 8 | `sns_alerting.py` | Failure alerts, completion notifications, SLA monitoring |

---

Ready for your next prompt.
