Here is everything you need to know about Chase Amazon cobrand specifically for your interview context:

---

# Chase Amazon Cobrand — Complete Overview

---

## What Is a Cobrand Card

> A cobrand card is a credit card issued through a partnership between a bank and a retail brand — in this case JPMorgan Chase and Amazon. Chase handles the credit, underwriting, and payments infrastructure. Amazon provides the brand, customer base, and rewards redemption channel.
>
> A "Chase Co-Branded Core Credit Card" is not a specific card name but rather a conceptual blending of two distinct card categories managed by Chase: Core Cards and Co-Branded Cards. The primary differences between these two categories include the following:

**Chase Core Cards**

Chase Core Cards are standard, proprietary credit cards branded exclusively by Chase, emphasizing flexibility. These cards earn Ultimate Rewards (UR) points or direct Chase cash back. The lineup includes the Chase Freedom Flex, Freedom Unlimited, and the Sapphire Preferred and Sapphire Reserve series. A key feature of Core Cards is the flexibility to combine and transfer points to various airline and hotel partners.

**Chase Co-Branded Cards**

Chase Co-Branded Cards are dual-partnership cards created through collaborations between Chase and external merchants or retail companies. These cards typically earn partner-specific loyalty points or miles (e.g., Marriott Bonvoy points, United MileagePlus miles, or Amazon rewards cash) rather than Chase UR points. The lineup includes popular open-loop options such as the Amazon Prime Visa, Southwest Rapid Rewards, United Explorer, and Marriott Bonvoy Boundless. Co-Branded Cards often provide hyper-specific discounts and elite loyalty status with the partner brand.

---

---

## The Two Chase Amazon Cobrand Cards

### Card 1 — Amazon Prime Visa
| Detail | Value |
|---|---|
| **Issuer** | Chase |
| **Requirement** | Active Amazon Prime membership |
| **Rewards on Amazon** | 5% cash back on Amazon.com and Whole Foods |
| **Rewards elsewhere** | 2% restaurants, gas stations, drugstores / 1% everything else |
| **Points type** | Cash back automatically applied to Amazon account |
| **Shop with Points** | Auto-enrolled — points tied directly to Amazon account |
| **Annual fee** | None — included with Prime membership |
| **Target customer** | Frequent Amazon shopper, Prime member |

---

### Card 2 — Amazon Visa (No Prime Required)
| Detail | Value |
|---|---|
| **Issuer** | Chase |
| **Requirement** | No Prime membership needed |
| **Rewards on Amazon** | 3% cash back on Amazon.com and Whole Foods |
| **Rewards elsewhere** | 2% restaurants, gas stations, drugstores / 1% everything else |
| **Points type** | Cash back applied to Amazon account |
| **Shop with Points** | Auto-enrolled |
| **Annual fee** | None |
| **Target customer** | Amazon shopper without Prime |

---

## Shop With Points — How It Works

> Shop with Points allows Chase cobrand cardmembers to use their accumulated rewards balance to pay for eligible Amazon purchases at checkout — either partially or fully covering the order total.

### At Amazon Checkout
```
Customer adds items to cart
        |
        v
Proceeds to checkout
        |
        v
Sees "Use your rewards points" option
        |
        v
Chooses how many points to apply
(full order or partial)
        |
        v
Remaining balance charged to card
        |
        v
Transaction complete
```

---

## The Redemption Rate — Critical Business Detail

This is the core economics of your use case:

| Card Type | Redemption Rate at Amazon | Redemption Rate Elsewhere |
|---|---|---|
| **Prime Visa / Amazon Visa** | $0.01 per point (1:1) | $0.01 per point via Chase portal |
| **Standard Chase UR cards** | $0.008 per point (suboptimal) | $0.01 per point via Chase portal |

### Why This Matters For Your Pipeline

> For Prime Visa and Amazon Visa cobrand holders — redeeming at Amazon is full value. Chase and Amazon both want this behavior — it drives checkout conversion for Amazon and card engagement for Chase.

> For standard Chase Ultimate Rewards cardholders — redeeming at Amazon costs them 20% of their points value. Chase would prefer these customers redeem through the UR portal at full value, protecting program economics.

---

## The Cobrand Partnership Economics

### What Amazon Gets
- Higher checkout conversion — customers with points balance are more likely to complete a purchase
- Increased basket size — points redemption often accompanies additional card spend on the same order
- Customer loyalty — cobrand card drives Amazon-first shopping behavior
- Prime membership retention — Prime Visa requires active Prime membership

### What Chase Gets
- Interchange revenue — every dollar spent on the cobrand card generates interchange fees for Chase
- Card engagement — active Shop with Points users are more engaged cardmembers
- Reduced churn — engaged cardmembers are less likely to close their account
- Partnership revenue — cobrand agreement with Amazon generates fees for Chase

### What The Customer Gets
- Seamless redemption — no need to leave Amazon checkout to redeem points
- Flexible redemption — can apply any amount of points from $1 minimum
- Instant gratification — points applied immediately at checkout

---

## Peak Season Context — Why It Matters

### Prime Day
- Amazon's annual members-only shopping event
- Typically held in July — two days
- Announced 1-2 weeks in advance
- Cobrand card spend spikes 2-3x normal volume
- Shop with Points redemption volume spikes correspondingly
- Chase and Amazon co-market to cobrand cardmembers ahead of the event

### Black Friday and Cyber Monday
- Highest retail spend window of the year
- Cobrand cardmembers concentrated Amazon spend in this window
- Shop with Points redemption peaks alongside spend
- Chase app and email campaigns target cobrand customers 1-2 weeks prior

### Holiday Season
- Extended window — November through December
- Sustained elevated cobrand spend
- Gift card and electronics categories drive highest basket sizes
- Points balance drawdown is highest of the year

---

## Customer Segments Relevant To Your Pipeline

| Segment | Description | Pipeline Relevance |
|---|---|---|
| **Active Shop with Points users** | Have used Shop with Points in prior peak season | Highest propensity — minimal nudge needed |
| **Lapsed users** | Used Shop with Points previously but not recently | Re-activation target — respond to reminder campaigns |
| **Never activated** | Have sufficient balance but never used Shop with Points | Awareness target — need education and incentive |
| **Near threshold** | Points balance approaching minimum redemption threshold | Monitor closely — may cross threshold during peak window |
| **High balance, low activity** | Large unredeemed balance, low Amazon spend | High value re-engagement target |
| **Prime members** | Active Prime Visa holders | Highest redemption rate — full 1:1 value |
| **Non-Prime cobrand** | Amazon Visa holders without Prime | Still full value — different engagement strategy |

---

## What Your Pipeline Captured From Each Source

### From Splunk
- Real-time balance enquiry events — customer checked their points balance at Amazon checkout
- Real-time redemption events — customer completed a Shop with Points transaction
- Session behavior — how many times a customer checked balance before redeeming or abandoning
- Hourly volume patterns — when during the day customers are most actively engaging with Shop with Points

### From OneView
- Customer origination data — when a customer was first enrolled in Shop with Points
- Core vs Prime classification — which cobrand product the customer holds
- Origination channel — how the customer came to hold the cobrand card
- Enrollment status — whether the customer is actively enrolled in Shop with Points

### From Snowflake
- Customer master — account details, card type, account open date, Prime membership status
- Points ledger — current balance, balance history, earn transactions, redemption transactions
- Historical Amazon spend — purchase frequency, average order value, category distribution
- Prior peak season behavior — did the customer shop on prior Prime Day, Black Friday

---

## How This Ties To Your Pipeline Design Decisions

| Business Reality | Your Engineering Decision |
|---|---|
| Customers check balance multiple times per hour before redeeming | Aggregate Splunk events at customer-hour level before joining |
| OneView tracks products not just customers | Resolution layer using Snowflake reference lookup |
| Peak season volume spikes 2-3x | EMR autoscaling, heightened monitoring, daily cadence shift |
| 5 minute Splunk flush buffer needed | Hourly trigger at :05 past the hour |
| Separate schemas per source | Separate S3 landing zones, unification job normalizes schema |
| JPMorgan Chase compliance requirements | Tokenized customer UUIDs, KMS encryption, least privilege IAM |
| Marketing campaign launch at 8am ET | Pipeline SLA — full run completes within 15 minutes per hour |
| Co-marketing with Amazon | Prediction scores fed to both Chase offer engine and Amazon co-marketing channel |

---

## Your Interview Answer When Asked About The Business

> "The Chase Amazon cobrand program is a partnership between JPMorgan Chase and Amazon — Chase issues two cobrand cards, the Prime Visa and the Amazon Visa, which earn cash back rewards automatically tied to the customer's Amazon account through the Shop with Points program. Cobrand cardmembers can use their accumulated rewards balance directly at Amazon checkout — either partially or fully covering their order. For these customers the redemption rate is a full $0.01 per point — the same value they would get through any other Chase redemption channel. The business opportunity is that during high-value shopping windows like Prime Day and Black Friday, these customers are already at Amazon checkout with purchase intent — and if they have a sufficient points balance and are aware of Shop with Points, they are highly likely to redeem. My pipeline captured the real-time balance enquiry and redemption signals from Splunk, combined with customer origination data from OneView and historical behavior from Snowflake, to build a complete picture of each cobrand customer's engagement with Shop with Points — feeding that into the ML pipeline to score customers ahead of each peak season window."

---

Ready for your next prompt.
