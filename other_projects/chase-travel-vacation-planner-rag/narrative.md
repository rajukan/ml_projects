# Complete Interview Narrative
## GenAI Engineer — Chase Travel Agent LLM Use Case

---

```mermaid
flowchart TD
    U["👤 Travel Advisor / Agent\nChase.com Chatbot\nNatural language travel request"]
    ECS["⚙️ ECS Service\nAPI Gateway + Kong\nRequest routing"]

    subgraph REDACT["PARALLEL REDACTION — async throughout"]
        CP["Amazon Comprehend\nPII Detection + Redaction\n160ms total"]
    end

    subgraph INTENT["INTENT CLASSIFICATION — Parallel LLM Calls (Claude Sonnet 4)"]
        direction LR
        AQ["LLM Call 1\nActivity + Query Extraction\nactivity_name, detailed_query\n5,072ms"]
        FE["LLM Call 2\nFilter Extraction\ncity, country, duration\nusd_fare, weather…\n3,152ms"]
    end

    subgraph EMBED["EMBEDDINGS GENERATION — Parallel (Titan Embeddings v2)"]
        direction LR
        E1["Embed activity_name\nVector embedding\n97ms"]
        E2["Embed detailed_query\nVector embedding\n103ms"]
    end

    subgraph RETRIEVE["RETRIEVAL LAYER"]
        DSL["DSL Builder\nDynamic OpenSearch query\nStructured filters + vector\n524ms"]
        OS["Amazon OpenSearch\nVector search execution\n0.45ms"]
    end

    subgraph STORAGE["STATE + DATA LAYER"]
        direction LR
        DDB["Amazon DynamoDB\nSession state\nChat history"]
        PG["PostgreSQL Aurora\nStructured trip data"]
        EC["ElastiCache Valkey\nLow-latency cache"]
    end

    subgraph DATAPIPE["HISTORICAL DATA PIPELINE"]
        direction LR
        AF["Amazon MWAA Airflow\nOrchestration"]
        GL["AWS Glue\nETL + enrichment"]
        S3["Amazon S3\nHistorical travel records\nEmbedding artifacts"]
    end

    subgraph RESP["RESPONSE PREPARATION"]
        RP["Response Preparation Service\nFormatted itinerary\n5,751ms"]
    end

    subgraph SEC["SECURITY + INFRASTRUCTURE"]
        direction LR
        SM["Secrets Manager"]
        KMS["KMS Encryption"]
        IAM["IAM Least Privilege"]
        VPC["VPC + PrivateLink\nJPMC network boundary"]
    end

    U --> ECS
    ECS --> REDACT
    ECS --> INTENT
    AQ --> E1
    FE --> E2
    E1 --> DSL
    E2 --> DSL
    DSL --> OS
    OS --> RP
    RP --> U
    DATAPIPE --> OS
    ECS --> STORAGE
```

---

## 1. What Is the Chase Travel Agent
*Use when asked to introduce the project or describe what you built*

> "The Chase Travel Agent is an LLM-powered chatbot built for Chase travel advisors and internal agents. The problem it solves is that before this system existed, advisors were spending 20 to 30 minutes manually researching vendors, destinations, and pricing to build a trip itinerary for a customer. We replaced that manual research process with a GenAI pipeline that returns a structured, personalized itinerary draft in under 8 seconds — grounded in historical travel data so the output is accurate and defensible, not hallucinated."

> "The core use case is vacation planning — an advisor types a natural language request like 'plan a 5-day Rome trip under $3,000 for a couple' and the system extracts the intent, retrieves relevant historical travel context from OpenSearch, and returns a day-level itinerary with vendor options and estimated costs. The business value is dual: faster trip lifecycle planning for customers, and significantly reduced research and processing time for advisors."

---

## 2. Architecture and Data Flow
*Use when asked to walk through the system design or architecture*

> "The architecture is RAG-based — Retrieval Augmented Generation. The core idea is that instead of asking the LLM to invent itinerary details from its training data, we retrieve relevant historical travel records from Amazon OpenSearch and use those as grounding context for the LLM's response. This eliminates hallucination on vendor names, pricing ranges, and destination details — the LLM generates structure and language, the retrieved data provides facts."

> "The request flow works like this. A travel advisor submits a natural language travel request through the Chase.com chatbot interface. That hits our ECS service running behind API Gateway with Kong. As soon as the request arrives, we kick off parallel redaction via Amazon Comprehend — that scans input and output for PII throughout the pipeline asynchronously, so it adds zero latency to the critical path."

> "Simultaneously we run two parallel LLM calls using Claude Sonnet 4 on Amazon Bedrock. The first extracts activity name and detailed query — the semantic intent of the request. The second extracts structured filters — city, country, duration, budget, weather preference, accessibility requirements. Running these in parallel means the combined wait is the slower of the two, roughly 5 seconds, not the sum of both."

> "The extracted activity name and detailed query each get embedded independently using Titan Embeddings v2 — again in parallel. Those vectors feed into the DSL Builder, which constructs a dynamic OpenSearch query combining semantic vector similarity with the structured filters. OpenSearch executes that query in under half a millisecond against our historical travel embedding index. The retrieved context then goes to the Response Preparation service which formats the final structured itinerary. Total end-to-end latency target is 7 to 8 seconds."

---

## 3. LLM and Prompt Design
*Use when asked about LLM choice, prompt engineering, or model behavior*

> "We chose Claude Sonnet 4 on Amazon Bedrock for intent classification and response generation. The reasoning was practical — Sonnet 4 offered the instruction-following fidelity and structured output reliability we needed for a production travel planning use case, with better latency than Opus at the cost profile that made sense for a per-request inference workload. Bedrock gave us the enterprise controls JPMorgan Chase requires — VPC endpoints, KMS, IAM — without managing LLM infrastructure ourselves."

> "For prompt engineering, we used a system prompt to define the travel agent persona, establish the response rubric, and constrain the output format. The rubric told the model what fields a complete itinerary must contain — destination, day-by-day activities, vendor categories, estimated cost per segment, accessibility notes. This gave us consistent structured output across diverse natural language inputs."

> "We ran two separate LLM calls rather than one combined prompt for a deliberate reason. A focused prompt for activity and query extraction performs better than a combined prompt trying to do two things at once — and more importantly, separating the calls means if filter extraction needs a retry, it doesn't block or invalidate the activity extraction result. Independent retry scopes with parallel execution gave us both accuracy and resilience."

> "For Titan Embeddings v2, we embedded two representations of the request separately — the activity name as a short semantic anchor, and the detailed query as the full semantic context. Using both in the OpenSearch query gave us better retrieval precision than embedding the full request as a single vector."

---

## 4. Retrieval Design and RAG
*Use when asked about OpenSearch, vector search, or RAG architecture*

> "The OpenSearch index stores historical travel data as dense vector embeddings — past trip records, destination profiles, vendor performance history, and pricing distributions. We chose historical data rather than live inventory for a deliberate reason: live inventory would require real-time vendor API integrations with their own latency and availability SLAs, which would have made our sub-8-second target impossible to guarantee. Historical data gives us stable, reliable retrieval with sub-millisecond search latency."

> "The DSL Builder is a key component that often gets overlooked when describing this architecture. It doesn't just execute a pure vector similarity search — it constructs a hybrid query combining vector similarity with hard structured filters. If a customer specifies a budget ceiling of $3,000, that is a hard filter, not a soft preference. The DSL Builder ensures the retrieved documents respect those constraints before semantic ranking applies. This is what makes the retrieval output directly usable rather than requiring a post-retrieval filtering pass."

> "For missing itinerary fields — cases where the advisor's request is vague and doesn't supply all required information — we fill from the retrieved historical context already present in the RAG fetch. We designed the initial retrieval to be broad enough to cover both the primary recommendation and fallback fill material. This means no second retrieval call is needed, which keeps latency within target."

---

## 5. Data Sources and Historical Pipeline
*Use when asked about data engineering, data sources, or the pipeline feeding OpenSearch*

> "The historical data feeding OpenSearch comes from a separate data pipeline orchestrated by Amazon MWAA with Airflow, using AWS Glue for ETL and enrichment jobs landing to S3. The pipeline processes historical trip records, vendor performance data, and destination metadata — transforming raw records into embedding-ready documents and indexing them into OpenSearch on a scheduled cadence."

> "The storage layer beneath the application has three components serving different latency and access patterns. DynamoDB stores session state and chat history — this is what enables multi-turn conversation, with the prior turn's context injected into the Bedrock prompt on each subsequent message. PostgreSQL Aurora stores structured trip and vendor data for cases where relational queries are needed. ElastiCache with Valkey provides sub-millisecond cache hits for frequently accessed records like popular destination profiles."

---

## 6. Security and Infrastructure
*Use when asked about engineering practices, compliance, or security*

> "The entire architecture runs within JPMorgan Chase's VPC with PrivateLink endpoints — no traffic to Bedrock, OpenSearch, or any AWS service traverses the public internet. This is a non-PCI data classification, HCD Non-PCI, which defines the compliance boundary and data handling requirements. Customer-facing data in the pipeline uses tokenized identifiers — no raw account numbers or PII enter the LLM context. PII detection via Comprehend runs as an additional guardrail on both input and output."

> "AWS Secrets Manager holds all API credentials and connection strings — no hardcoded secrets anywhere in the codebase. KMS encryption applies at rest across all S3 buckets and DynamoDB tables. IAM roles follow least privilege per service — the ECS task role has exactly the permissions needed to call Bedrock and OpenSearch, nothing more. Infrastructure is managed as code through the standard JPMC change management process."

---

## 7. Collaboration and Delivery
*Use when asked about team structure, delivery, or cross-functional work*

> "This was a three-engineer team delivering the core GenAI pipeline over three to four months — from architecture design through UAT. I owned the end-to-end GenAI pipeline: prompt engineering for the intent classification layer, embeddings pipeline design, DSL Builder and OpenSearch retrieval, and response preparation. The other engineers owned the application service layer and the historical data pipeline feeding OpenSearch."

> "The cross-functional stakeholders included the Chase travel product team who defined the itinerary rubric requirements, the security and compliance team who established the non-PCI boundary and PII handling requirements, and the infrastructure team who provisioned the VPC and PrivateLink endpoints. Alignment with security was particularly front-loaded — we had the Comprehend redaction layer and tokenization requirements defined before writing any LLM integration code."

---

## 8. Resume Bullet — Final Version
*What is on your resume*

> "Built end-to-end GenAI inference pipeline for Chase Travel Agent — a RAG-based LLM chatbot for travel advisors — using Amazon Bedrock (Claude Sonnet 4), Titan Embeddings v2, and Amazon OpenSearch Service, with parallel intent classification, vector retrieval, and structured itinerary generation achieving sub-8-second end-to-end latency."

---

## JD Coverage Checklist

| JD Requirement | Your Evidence | Strength |
|---|---|---|
| LLM / GenAI pipeline experience | Bedrock, Claude Sonnet 4, Titan Embeddings, RAG architecture end-to-end | ✅ Strong |
| RAG architecture design | OpenSearch vector index, DSL Builder hybrid query, historical data pipeline | ✅ Strong |
| Prompt engineering | System prompt, rubric-based output format, dual parallel LLM call design | ✅ Strong |
| AWS services — GenAI stack | Bedrock, OpenSearch, ECS, MWAA, Glue, S3, DynamoDB, ElastiCache | ✅ Strong |
| Embedding models and vector search | Titan Embeddings v2, dual embedding strategy, OpenSearch DSL hybrid query | ✅ Strong |
| Latency optimization | Parallel LLM calls, parallel embeddings, async redaction, sub-8s target | ✅ Strong |
| LLM output quality and reliability | Rubric-based prompting, structured filter extraction, fallback fill from RAG | ✅ Strong |
| Security and compliance | PII redaction, VPC + PrivateLink, KMS, Secrets Manager, IAM least privilege | ✅ Strong |
| Cross-functional collaboration | Product, security, compliance, infrastructure stakeholders | ✅ Strong |
| End-to-end ML/GenAI pipeline ownership | Full pipeline from request ingestion to itinerary response | ✅ Strong |
| Small team delivery under timeline | 3 engineers, 3–4 months, UAT delivery | ✅ Strong |

---

## Three Questions You Must Be Ready For

**Question 1 — "Why did you use two parallel LLM calls instead of one?"**
> "Two separate calls outperform one combined call on three dimensions. First, accuracy — a prompt focused on a single extraction task produces more reliable structured output than a combined prompt doing two things at once. Second, resilience — if filter extraction needs a retry, it doesn't invalidate or block the activity extraction result; they fail and retry independently. Third, latency — running them in parallel means the combined wait time is the slower of the two calls, roughly 5 seconds, not the sequential sum of both which would have been over 8 seconds by itself. All three factors pointed to the same design."

**Question 2 — "How did you handle cases where the advisor's request was vague or incomplete?"**
> "We handled missing itinerary fields through the RAG fetch itself rather than a separate fallback call. The initial OpenSearch query was designed to be broad enough to retrieve context covering both the primary recommendation and potential fill material for missing fields — destination options, typical durations, price ranges for that destination type. If the advisor said 'plan a Europe trip' without specifying a city, the retrieved historical context gave Claude enough grounding to populate reasonable defaults. This kept latency within target by avoiding a second retrieval round trip."

**Question 3 — "How did you ensure the LLM didn't hallucinate vendor details or pricing?"**
> "Hallucination was controlled at the retrieval layer, not the prompt layer. By grounding every response in retrieved historical records from OpenSearch — actual past trip data with real vendor names, real pricing ranges, and real destination profiles — we gave Claude factual context to reference rather than asking it to generate details from training data. The system prompt explicitly instructed the model to base vendor and pricing claims on the retrieved context, not prior knowledge. The DSL Builder's hard structured filters — budget ceiling, destination, duration — further constrained the retrieval so the context Claude received was always relevant to the specific request."

---

Ready for your next prompt.
