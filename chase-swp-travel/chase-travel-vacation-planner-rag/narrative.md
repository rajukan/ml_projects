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

The Chase Travel Agent is an LLM-powered chatbot built for Chase travel advisors and internal agents. The problem it solves is that before this system existed, advisors were spending 20 to 30 minutes manually researching vendors, destinations, and pricing to build a trip itinerary for a customer. We replaced that manual research workflow with a GenAI pipeline that returns a structured, personalized itinerary draft in under 8 seconds, grounded in historical travel data so the output is accurate, defendable, and not hallucinated.

The core use case is vacation planning: an advisor types a natural-language request such as "plan a 5-day Rome trip under $3,000 for a couple," and the system extracts intent, retrieves relevant historical travel context from OpenSearch, and returns a day-level itinerary with vendor options and estimated costs. The business value is twofold: faster trip planning for customers and significantly reduced research time for advisors.

The architecture is RAG-based — Retrieval Augmented Generation. Instead of asking the LLM to invent itinerary details from its training data, we retrieve relevant historical travel records from Amazon OpenSearch and use those as grounding context for the response. This eliminates hallucination around vendor names, pricing ranges, and destination details; the LLM generates structure and language while the retrieved data provides the factual basis.

The request flow works like this. A travel advisor submits a natural-language request through the Chase.com chatbot interface. That request hits the ECS service running behind API Gateway with Kong. As soon as it arrives, parallel redaction via Amazon Comprehend scans input and output for PII throughout the pipeline asynchronously, adding effectively zero latency to the critical path.

At the same time, two parallel LLM calls run using Claude Sonnet 4 on Amazon Bedrock. The first extracts the activity name and detailed query—the semantic intent of the request. The second extracts structured filters such as city, country, duration, budget, weather preference, and accessibility requirements. Running these in parallel means the combined wait time is the slower of the two calls, not the sum of both.

The extracted activity name and detailed query are each embedded independently using Titan Embeddings v2, again in parallel. Those vectors feed into the DSL Builder, which constructs a dynamic OpenSearch query combining semantic vector similarity with structured filters. OpenSearch executes that query in under half a millisecond against the historical travel embedding index. The retrieved context then goes to the Response Preparation service, which formats the final structured itinerary. The total end-to-end latency target is 7 to 8 seconds.

We chose Claude Sonnet 4 on Amazon Bedrock for intent classification and response generation because it offered the instruction-following fidelity and structured output reliability needed for a production travel planning use case, with better latency than Opus at a workable cost profile. Bedrock also gave us the enterprise controls JPMorgan Chase requires—VPC endpoints, KMS, and IAM—without managing LLM infrastructure ourselves.

For prompt engineering, we used a system prompt to define the travel agent persona, establish the response rubric, and constrain the output format. The rubric specified required itinerary fields such as destination, day-by-day activities, vendor categories, estimated cost per segment, and accessibility notes. This produced consistent structured output across diverse natural-language inputs.

We intentionally used two separate LLM calls rather than one combined prompt. A focused prompt for activity and query extraction performs better than a single prompt trying to do two things at once, and separating the calls allows independent retry scopes so filter extraction failures do not block or invalidate the activity extraction result. This improved both accuracy and resilience.

The OpenSearch index stores historical travel data as dense vector embeddings—past trip records, destination profiles, vendor performance history, and pricing distributions. We chose historical data rather than live inventory for a reason: live inventory would require real-time vendor API integrations with their own latency and availability SLAs, which would have made the sub-8-second target impossible to guarantee. Historical data gives us stable, reliable retrieval with sub-millisecond search latency.

The DSL Builder is a key component that often gets overlooked in architecture discussions. It does more than a pure vector similarity search; it constructs a hybrid query combining vector similarity with hard structured filters. If a customer specifies a budget ceiling of $3,000, that is a hard filter, not a soft preference. The DSL Builder ensures the retrieved documents respect those constraints before semantic ranking applies, making the retrieval output directly usable rather than requiring a post-retrieval filtering pass.

For vague or incomplete requests, we fill missing itinerary fields from the retrieved historical context already present in the RAG fetch. The initial retrieval is broad enough to cover both the primary recommendation and fallback fill material, so no second retrieval call is needed and latency remains within target.

The historical data feeding OpenSearch comes from a separate data pipeline orchestrated by Amazon MWAA with Airflow, using AWS Glue for ETL and enrichment jobs landing to S3. The pipeline processes historical trip records, vendor performance data, and destination metadata, transforming raw records into embedding-ready documents and indexing them into OpenSearch on a scheduled cadence.

The storage layer beneath the application has three components serving different latency and access patterns. DynamoDB stores session state and chat history to support multi-turn conversations with prior-turn context injected into the Bedrock prompt on each subsequent message. PostgreSQL Aurora stores structured trip and vendor data for cases where relational queries are needed. ElastiCache with Valkey provides sub-millisecond cache hits for frequently accessed records such as popular destination profiles.

The entire architecture runs within JPMorgan Chase's VPC with PrivateLink endpoints—no traffic to Bedrock, OpenSearch, or any AWS service traverses the public internet. This is a non-PCI data classification, HCD Non-PCI, which defines the compliance boundary and data handling requirements. Customer-facing data in the pipeline uses tokenized identifiers; no raw account numbers or PII enter the LLM context. PII detection via Comprehend runs as an additional guardrail on both input and output.

AWS Secrets Manager holds all API credentials and connection strings, with no hardcoded secrets in the codebase. KMS encryption applies at rest across S3 buckets and DynamoDB tables. IAM roles follow least privilege per service; the ECS task role has exactly the permissions needed to call Bedrock and OpenSearch, nothing more. Infrastructure is managed as code through the standard JPMC change management process.

This was a three-engineer team delivering the core GenAI pipeline over three to four months from architecture design through UAT. I owned the end-to-end GenAI pipeline: prompt engineering for the intent classification layer, embeddings pipeline design, DSL Builder and OpenSearch retrieval, and response preparation. The other engineers owned the application service layer and the historical data pipeline feeding OpenSearch.

The cross-functional stakeholders included the Chase travel product team, who defined the itinerary rubric requirements; the security and compliance team, who established the non-PCI boundary and PII handling requirements; and the infrastructure team, who provisioned the VPC and PrivateLink endpoints. Alignment with security was front-loaded; the Comprehend redaction layer and tokenization requirements were defined before LLM integration code was written.

A strong resume bullet for this work is: "Built end-to-end GenAI inference pipeline for Chase Travel Agent—a RAG-based LLM chatbot for travel advisors—using Amazon Bedrock (Claude Sonnet 4), Titan Embeddings v2, and Amazon OpenSearch Service, with parallel intent classification, vector retrieval, and structured itinerary generation achieving sub-8-second end-to-end latency."

---

Ready for your next prompt.
