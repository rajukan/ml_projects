## 📊 Probabilistic Asset Allocation and Risk Profiling

### 1. Objective: Quantifying Uncertainty for Portfolio Allocation

This project builds a robust, probabilistic framework for asset selection and portfolio weighting. Instead of using single-point estimates, I implemented a Bayesian CAPM model to quantify uncertainty in two key parameters:

- Systemic risk (beta)
- True market excess return (alpha)

The model produces full posterior distributions, allowing questions such as:

- What is the 95% credible interval for beta?
- What is the probability that alpha is greater than zero?

---

### 2. Methodology: Bayesian Inference for Decision-Making

#### Data and Preprocessing

The model uses daily excess returns for a target asset (e.g., AAPL) relative to a benchmark (SPY) and the risk-free rate (TNX).

Excess Return = asset return − risk-free rate

This isolates market-driven vs. asset-specific performance.

#### Bayesian Model Implementation

Built using PyMC with a simple linear CAPM structure.

**Priors (plain text, no LaTeX):**
- alpha ~ Normal(mean=0, sd=10)
- beta ~ Normal(mean=0, sd=10)
- sigma ~ HalfCauchy(scale=10)

**Inference Method:**
- Used the NUTS sampler (a type of MCMC algorithm)
- Generated thousands of mapping the complete posterior distribution for α and β.

## Portfolio Advice: Actionable Insights

The key value of this project is the translation of statistical output into concrete investment guidance.

### A. Systemic Risk Assessment (beta)

| Statistical Output | Portfolio Advice |
| --- | --- |
| High beta credible interval (e.g., 1.1 to 1.3) | Suitable for Growth or Aggressive portfolios. The asset tends to amplify returns in strong markets but should be underweighted during expected downturns to help control volatility. |
| Low beta credible interval (e.g., 0.5 to 0.7) | Suitable for Defensive or Conservative portfolios. The asset behaves as a stabilizing buffer and can be overweighted when market uncertainty is elevated. |


# Machine Learning Interview Questionnaire

This questionnaire covers both the specifics of your **Probabilistic Asset Allocation Project** and core **Machine Learning Operations (MLOps)** concepts.

## Part 1: Your Portfolio Advice Project Deep Dive

| Section | Question | Answer based on Bayesian CAPM Project |
| :--- | :--- | :--- |
| **Project Framing** | **What was the problem being solved?** | The core problem was to move beyond simplistic **point estimates** of risk and return in investment analysis. Specifically, the project solved the need to quantify the **uncertainty** surrounding an asset's **systemic risk ($\beta$)** and its **risk-adjusted excess return ($\alpha$)** to make data-driven, risk-aware portfolio allocation decisions. |
| | **Why was this problem important to solve?** | In finance, risk management is paramount. A standard model (like OLS) gives a single $\beta$, but this hides volatility. The **Bayesian approach** provides a **full probability distribution for $\beta$**. This is critical because it allows a portfolio manager to calculate the exact probability of $\beta$ exceeding a threshold, enabling superior downside protection and more realistic capital allocation under uncertainty. |
| | **How was the data acquired?** | The data—daily historical stock prices for the target asset (e.g., AAPL), the market index (e.g., SPY), and the risk-free rate (e.g., 10-Year Treasury Yield, ^TNX)—was acquired using a financial data API, such as `yfinance`. |
| **Methods & Results** | **What steps were taken to prepare the data?** | The steps were: 1. Calculating **daily percentage returns** for the stock and market. 2. Aligning the annual risk-free rate to a daily rate using **forward-filling ($\text{ffill}$)** to manage non-trading days. 3. Calculating the key target and feature variables: the **daily excess returns** ($R_{\text{asset}}^{\text{excess}}$ and $R_{\text{market}}^{\text{excess}}$). |
| | **How was this problem solved?** | The problem was solved by fitting a **Bayesian Linear Regression** model, which is the probabilistic extension of the **Capital Asset Pricing Model (CAPM)**. This model maps the market's excess return to the asset's excess return. |
| | **What modeling techniques were used?** | The primary technique was **Bayesian Inference** using **Markov Chain Monte Carlo (MCMC)** sampling, specifically the **No-U-Turn Sampler (NUTS)** algorithm, implemented via the **PyMC** library. |
| | **Why did the team choose the methods/models they did?** | The Bayesian framework was chosen because the output is a **full posterior probability distribution** for the model parameters ($\alpha, \beta, \sigma$), rather than a single point estimate. This explicitly models **epistemic uncertainty** (uncertainty about the model parameters), which is a crucial advantage for risk-based decision-making. |
| | **What metrics were used to evaluate the results? Why was this metric chosen?** | The primary evaluation metrics were: 1. **$\text{R-hat}$ Statistic:** Used to ensure the MCMC chains converged correctly; an $\text{R-hat}$ close to 1.0 confirms the model is stable. 2. **Trace Plots:** Used for visual inspection of chain mixing and convergence. 3. **Posterior Predictive Checks (PPCs):** Used to assess how well the sampled predictions match the observed historical data. |
| **Conclusion** | **How were the results or model implemented?** | The results were implemented as **actionable investment signals**. Instead of a model outputting a single prediction, it outputs two key percentile ranges: the **$95\%$ Credible Interval** for $\beta$ (risk range) and the **P($\alpha > 0$)** (probability of outperformance). |
| | **What were the actionable consequences of the case study?** | The model's output directly led to **Overweight/Underweight** portfolio recommendations. For example, a high probability of positive $\alpha$ meant an "Overweight" rating, indicating the asset is a strong candidate for **alpha generation**. The $\beta$ interval determined if the asset was suitable for aggressive (high $\beta$) or defensive (low $\beta$) portfolios. |
| | **What did the team learn from the case study?** | The team learned the practical challenge and immense value of integrating **probabilistic programming** into production finance workflows, specifically how to translate complex posterior distributions into simple, digestible, and risk-aware business metrics. |
| | **How should or would the team approach the problem differently in the future?** | The future approach would be to expand the model to a **Multi-Factor Bayesian Model** (e.g., Fama-French 3- or 5-Factor). This would decompose the excess returns further, capturing non-market factors like "value" and "size" to provide a more nuanced understanding of the asset's true drivers of risk and return. |

***

## Part 2: Machine Learning Fundamentals and MLOps

### 1. How do you model? How do you deploy and operationalize a model?

* **Modeling Process:** Define the business problem and target metric, acquire and prepare data (feature engineering), select/train/tune models, and rigorously validate performance on unseen data.
* **Deployment:** The act of packaging the trained model (and its dependencies) and making it available for inference, often as a REST API microservice (e.g., using Flask/FastAPI and Docker).
* **Operationalization (MLOps):** The continuous process that includes deployment, automated **monitoring** (for performance and data/concept drift), **version control** (for models, code, and data), and **automated retraining** via CI/CD/CT pipelines to ensure the model remains valuable in production.

### 2. What is uplift modeling?

* **Uplift Modeling** is a causal inference technique that predicts the **incremental impact** of an intervention (a "treatment") on an individual's behavior.
* **Goal:** To identify the "Persuadables"—the individuals who will only take the desired action **if** they receive the treatment.
* **Formula:** It directly models the difference in probabilities: $\text{Uplift} = P(\text{Response} \mid \text{Treated}) - P(\text{Response} \mid \text{Control})$.
* **Use Case:** Optimizing marketing spend by ensuring budget is not wasted on "Sure Things" (who would buy anyway) or "Lost Causes" (who will never buy).

### 3. How do you deploy a model? Why is it hard? What do you need to consider?

* **Deployment Steps:** Serialize the trained model, wrap it in a prediction service (API), containerize the service (Docker), and deploy the container to a scalable host (e.g., Kubernetes, Cloud ML service).
* **Why it's Hard:** Challenges include managing **environment mismatch** (train-serve skew), ensuring **low latency and high scalability** for real-time traffic, and coordinating the integration of ML artifacts into existing software systems (MLOps team coordination).
* **Key Considerations:** **Real-time vs. Batch** inference needs, **A/B Testing** or **Canary Deployments** for safe rollouts, and robust automated **monitoring and rollback** procedures.

### 4. How does cost play a role in deploying/operationalizing a model?

Cost influences every decision:
* **Infrastructure:** Complex models (like deep learning) requiring **GPUs** for low-latency inference dramatically increase cloud computing costs. Simpler models running on scheduled **batch** jobs are cheaper.
* **Latency vs. Cost:** Trading off the performance requirement (milliseconds of latency) against the expense of high-throughput hardware.
* **Retraining:** The frequency and complexity of the model rebuild process dictate the recurring cost of data pipeline and training resources.
* **Personnel:** Investing in automation (MLOps) reduces the long-term cost of manual maintenance and troubleshooting.

### 5. Why should models be rebuilt?

Models must be rebuilt to counter performance degradation caused by real-world data changes, primarily due to:
* **Data Drift:** The statistical properties of the **input features** change (e.g., average income of users increases), making the model's learned patterns less relevant.
* **Concept Drift:** The fundamental **relationship** between the input features and the target variable changes (e.g., a competitor enters the market, changing customer buying behavior). The model's core assumptions are invalidated.
* **Performance Drift:** The overall model accuracy or business metric falls below a predetermined acceptable threshold, signaling that one of the underlying drifts requires a full retraining and redeployment of the model on fresh, relevant data.