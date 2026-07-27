# Chase Travel Agent — LLM Use Case
## Use Case Overview

---

## 1. What Is the Chase Travel Agent

The Chase Travel Agent is an LLM-powered chatbot built for Chase travel advisors and internal agents. It uses a RAG-based GenAI architecture to generate personalized, high-level trip itinerary plans based on customer preferences — reducing the time advisors spend on manual research and enabling faster end-to-end trip lifecycle planning for customers.

---
Before the chatbot, the travel advisor's process was entirely manual. When a customer called in and said something like "I want a 5-day trip to Rome under $3,000", the advisor would have to:

Start by opening multiple browser tabs — Chase's internal vendor portal, partner hotel listings, flight aggregators — and manually search each one for Rome availability in that budget range. They'd have to cross-reference hotel options against the customer's preferences, look up activity recommendations separately, estimate costs per segment, and then stitch all of that together into a coherent day-by-day plan.

That process was taking anywhere from 20 to 30 minutes per customer request — just for the initial itinerary draft. If the customer came back and said "actually can we do 7 days instead of 5", the advisor was starting over on parts of that research.

With the chatbot, that same Rome request flows like this:

The advisor types "plan a 5-day trip to Rome for a couple, budget $3,000" into the Chase.com chatbot interface. That hits our ECS service. Immediately two things happen in parallel — Comprehend starts scanning the input for PII asynchronously, and we fire two Claude Sonnet 4 calls simultaneously on Bedrock.

The first call extracts the activity name — something like "Rome city exploration" — and the detailed query. The second call extracts structured filters — country Italy, city Rome, duration 5 days, usd_fare 3000. Both run in parallel so we're waiting on the slower of the two, roughly 5 seconds, not both sequentially.
Those outputs feed into Titan Embeddings v2 — again two parallel calls — embedding the activity name and the detailed query as separate vectors. Both vectors plus the structured filters go into our DSL Builder, which constructs a hybrid OpenSearch query combining semantic vector similarity with hard filter constraints. The $3,000 budget is a hard ceiling — not a preference. Rome is a hard filter. 5 days drives a duration range filter.
OpenSearch executes that against our historical travel embedding index in under half a millisecond and returns the most relevant historical trip records — real past itineraries, real vendor names, real pricing. That retrieved context goes into the final Claude call which generates a structured day-by-day itinerary grounded in that historical data.
The advisor has a complete Rome itinerary on screen in under 8 seconds. If the customer says "make it 7 days", the session state is in DynamoDB — the next turn picks up that context and adjusts without starting over.


---

## 2. The Two User Personas

| Detail | Travel Advisor | Chase Agent |
|---|---|---|
| **Who** | Chase-affiliated travel advisor | Internal Chase agent |
| **Access** | Chase.com chatbot interface | Same chatbot interface |
| **Primary task** | Build itinerary for a customer | Assist with trip planning requests |
| **Pain point before** | 20–30 minutes of manual vendor research per trip | High processing time per customer request |
| **Pain point after** | Sub-8-second AI-generated itinerary draft | Faster resolution, reduced research burden |

---

## 3. How the Travel Agent Works — End-to-End Flow

> The travel agent chatbot accepts a natural language travel request and returns a structured itinerary plan — covering destination activities, vendor options, and estimated costs — grounded in historical travel data.

```
Advisor enters travel request (e.g. "5-day Rome trip under $3,000")
        |
        v
ECS Service receives request via API gateway (Kong)
        |
        v
Parallel Redaction starts async (Comprehend PII scan — 160ms)
        |
        v
LLM Intent Classification — two parallel calls (Claude Sonnet 4)
  [Call 1] Activity + Query Extraction → activity_name, detailed_query
  [Call 2] Filter Extraction → city, country, duration, usd_fare, weather…
        |
        v
Embeddings Generation — two parallel calls (Titan Embeddings v2)
  [Call 1] Embed activity_name → vector
  [Call 2] Embed detailed_query → vector
        |
        v
DSL Builder — constructs dynamic OpenSearch query with structured filters
        |
        v
OpenSearch executes vector search → retrieves relevant historical records
        |
        v
Response Preparation — formats structured itinerary response
        |
        v
Formatted itinerary returned to advisor (target: sub-8 seconds)
```

---

## 4. Latency Profile — Per Stage

| Stage | Component | Latency |
|---|---|---|
| Parallel redaction | Amazon Comprehend | 160ms (async, non-blocking) |
| Activity + query extraction | Claude Sonnet 4 | 5,072ms |
| Filter extraction | Claude Sonnet 4 | 3,152ms |
| Embed activity_name | Titan Embeddings v2 | 97ms |
| Embed detailed_query | Titan Embeddings v2 | 103ms |
| DSL query construction | DSL Builder | 524ms |
| Vector search execution | Amazon OpenSearch | 0.45ms |
| Response formatting | Response Preparation service | 5,751ms |
| **End-to-end target** | **Full pipeline** | **~7–8 seconds** |

> Intent classification calls run in parallel — total wait is ~5,072ms, not 8,224ms combined. Same pattern for embeddings generation.

---

## 5. Architecture Components

| Component | Role |
|---|---|
| **Amazon Bedrock (Claude Sonnet 4)** | LLM inference — intent classification, activity extraction, filter extraction, response generation |
| **Amazon Bedrock (Titan Embeddings v2)** | Embedding generation for activity_name and detailed_query |
| **Amazon OpenSearch Service** | Vector store — stores historical travel embeddings, executes semantic search |
| **Amazon Comprehend** | Parallel PII redaction — scans input and output async throughout pipeline |
| **ECS Fargate** | Containerized compute hosting the core application services |
| **Amazon DynamoDB** | Session state and chat history across conversation turns |
| **PostgreSQL (Aurora)** | Structured trip and vendor data |
| **ElastiCache (Valkey/Redis)** | Low-latency cache for frequently accessed records |
| **Amazon MWAA (Airflow)** | Orchestration for historical data pipeline jobs |
| **AWS Glue** | ETL jobs for data processing and enrichment pipeline |
| **Amazon S3** | Raw data storage — historical travel records, pipeline artifacts |
| **AWS Secrets Manager / KMS** | Secrets management and encryption at rest |
| **Amazon Route 53 / ALB / NLB** | Traffic routing and load balancing |
| **Splunk** | Observability and logging |

---

## 6. RAG Design — What Gets Retrieved and Why

| RAG Element | Detail |
|---|---|
| **Data stored in OpenSearch** | Historical travel data — past trip records, vendor performance, destination popularity, pricing ranges |
| **Why historical, not live inventory** | Live inventory requires vendor API integration with real-time SLAs; historical data grounds the LLM reliably within pipeline latency targets |
| **What embeddings represent** | Semantic representation of activity types and detailed travel queries |
| **Retrieval purpose** | Personalization based on similar historical trips; grounding to prevent LLM hallucination on vendor names and pricing |
| **Fallback for missing fields** | If itinerary fields cannot be populated from the request, the RAG fetch already includes sufficient historical context to fill gaps — no second retrieval needed |

---

## 7. Filter Schema — Structured Fields Extracted per Request

| Field | Description |
|---|---|
| `city` | Destination city |
| `state` | Destination state (if domestic) |
| `country` | Destination country |
| `time_of_day` | Preferred activity timing |
| `activity_setting` | Indoor / outdoor / mixed |
| `weather` | Weather preference or constraint |
| `duration` | Trip length in days |
| `accessibility_info` | Accessibility requirements |
| `usd_fare` | Budget ceiling in USD |
| `coordinates` | Geo-coordinates for location-based filtering |

---

## 8. Engineering Decisions Tied to Design Reality

| Design Reality | Engineering Decision |
|---|---|
| Two extraction tasks (activity + filters) have different latency profiles | Run as parallel LLM calls — total wait is max of two, not sum |
| PII risk in advisor queries before reaching LLM | Comprehend redaction runs async throughout — no added critical path latency |
| Vague requests may leave itinerary fields unpopulated | Fallback fills from historical context already present in the RAG fetch — no second OpenSearch query |
| Conversation must retain context across turns | DynamoDB stores session state and chat history; injected into Bedrock prompt each turn |
| Sub-8-second latency target | Parallel execution at every independent stage; OpenSearch vector search at 0.45ms adds negligible overhead |
| Non-PCI data classification (HCD — Non PCI) | Architecture scoped to non-PCI data; separate compliance boundary from card transaction systems |
| Enterprise AWS deployment at JPMorgan Chase | VPC isolation, Transit Gateway, PrivateLink, KMS encryption, IAM least privilege, Secrets Manager |
| Multiple downstream modules (VP, CS, QR, LPTS) | Modular architecture — Vacation Planning, Call Summarization, Call Quality Review operate independently |

---

## 9. Interview Answer — Business Context

> "The Chase Travel Agent is an LLM-powered chatbot I helped build for Chase travel advisors and internal agents. The problem it solves is straightforward — before this, advisors were spending 20 to 30 minutes manually researching vendors, destinations, and pricing to build a trip itinerary for a customer. We replaced that with a sub-8-second AI-generated itinerary draft grounded in historical travel data.
>
> The architecture is RAG-based — we store historical trip and vendor data as embeddings in Amazon OpenSearch, and when an advisor submits a natural language travel request, we run two parallel LLM calls using Claude Sonnet 4 on Amazon Bedrock: one to extract the activity and query intent, and one to extract structured filters like destination, budget, duration, and accessibility requirements. Those outputs feed into Titan Embeddings v2 for vector generation, then into a DSL builder that constructs a dynamic OpenSearch query combining semantic similarity with structured filters. The retrieved context grounds the final response generation.
>
> I owned the end-to-end GenAI pipeline — from prompt engineering for the intent classification layer through embeddings, retrieval, and response preparation — as part of a three-engineer team that delivered this in three to four months."
>

---

| **Business KPI**                                             | **Baseline**                                        | **Target / Outcome**                                                         | **Business Value**                                                                                                           |
| ------------------------------------------------------------ | --------------------------------------------------- | ---------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| **Average Itinerary Creation Time**                          | 20–30 minutes per customer request                  | **< 8 seconds**                                                              | Dramatically improves advisor productivity and reduces customer wait times, enabling advisors to serve more customers.       |
| **Advisor Productivity (Trips Planned per Advisor per Day)** | Manual process limits throughput                    | **3–5× increase in itineraries completed per day**                           | Increases operational efficiency without increasing headcount, lowering cost per itinerary.                                  |
| **First-Response Resolution Rate**                           | Multiple follow-up searches and itinerary revisions | **Higher percentage of customer requests resolved in the first interaction** | Improves customer satisfaction and reduces repeat work by providing a complete, personalized itinerary on the first attempt. |

