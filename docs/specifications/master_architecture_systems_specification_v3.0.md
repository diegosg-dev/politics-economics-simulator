# Master Architecture & Systems Specification: The Constrained Executive (v3.0 Production)

## 1. Vision & Core Philosophy: Rejecting the "Tycoon God"

### 1.1 The Problem with Existing Statecraft Games
Current political and economic simulation games ultimately function as shallow tycoon experiences rather than authentic simulations of statecraft. In titles like *Cities: Skylines*, economic policy is reduced to a mechanical waiting game where sliding a tax bar up causes agents to adjust automatically while the player waits for the treasury to fill. In *Tropico 6*, despite historical eras and social factions, the economy operates like a satirical planned sandbox. In both cases, the player acts as an unseen, omnipotent god whose clicks immediately become reality, failing to capture institutional friction, market expectations, regulatory evasion, and closed-loop macroeconomic consequences.

### 1.2 The Shift to "Tragic Realism"
This project rejects utopian determinism and cartoon satire in favor of **Tragic Realism**. The player does not directly control the economy; instead, the player controls levers of persuasion, regulation, institutional appointments, and fiscal allocation in an attempt to steer an autonomous, often rebellious macroeconomic beast.

- **The Constrained Executive:** Immersion comes from experiencing the gap between signing a bill in the cabinet room and watching the real world resist, adapt, or overreact to it. Good intentions can trigger economic ruin, while cynical backroom compromises with party whips, regional barons, or corporate oligarchs are sometimes the only way to pass vital welfare reforms.
- **The Clash of Time Horizons:** The central dramatic tension is that the economic cycle and the electoral cycle do not align. Structural reforms—such as pension overhauls, education investments, or supply-side labor deregulation—inflict immediate political pain in Months 1–6 for economic gains years away, whereas elections happen every four years (48 monthly ticks). The player must constantly weigh long-term structural health against short-term political survival.
- **Political Capital as a Depleting Resource:** Even with a parliamentary majority, a leader cannot pass ten radical reforms in ten months without consequences. Every controversial bill burns goodwill, exhausts party discipline, and unites the opposition, forcing the player to carefully sequence their defining battles across the term.
- **Victory as Historical Legacy:** There is no "high score" or infinite city growth. Every presidency eventually ends—through term limits, electoral defeat, snap elections, or constitutional/sovereign crisis. The objective is **Historical Legacy**: how history judges your era and the structural paradigm you leave behind (e.g., crushing stagflation at the cost of generational inequality, or building a welfare state that triggered a sovereign debt spiral).

---

## 2. The Tri-Layer Hybrid Engine Architecture

Inspired by Stanford’s *Smallville* generative agent architecture, the simulation divides responsibility across three distinct layers, anchoring natural-language human politics in a rigorous, deterministic mathematical economy through a strictly clamped translation bridge:

| Layer | Core Role | Underlying Mechanism |
| :--- | :--- | :--- |
| **1. The Hard Layer** | Deterministic & Stochastic Macroeconomic Engine | Coded mathematical equations (Endogenous Growth, Leontief Input-Output Demand, Disaggregated Phillips Curves, Demographic Cohorts, Sovereign Debt Dynamics) operating on a **Monthly Tick** with stochastic processes for global/local shocks. |
| **2. The Soft Layer** | Stakeholder, Institutional & Media Simulation | Dormant/On-Demand generative agents with persistent memory ledgers representing cabinet ministers, union bosses, CEOs, party whips, regional barons, and journalists; simulates correspondence, negotiations, news feeds, and debates. |
| **3. The "DMaster" Layer** | Extrinsic MoE Orchestrator & Clamped Bridge | A single-backbone, prefix-cached system of specialized micro-agent schemas that translates natural-language legislation and rhetoric into **clamped discrete parameter schedules** in the Hard Layer, models regulatory arbitrage, and orchestrates Soft Layer state. |

---

## 3. The Hard Layer: Macroeconomic & Demographic Specification

The Hard Layer operates on a **Monthly Resolution** (`True State` tracking) modeled after a **Eurozone Member State (Spain Archetype)**. Because the player is part of a currency union, monetary policy and exchange rates are controlled by an exogenous Supranational Central Bank. Fiscal recklessness cannot be inflated or devalued away; it manifests directly in sovereign bond spreads and domestic internal devaluation.

### 3.1 Exogenous World & Stochastic Shock Generator (Deterministic Math)
Rather than relying on scripted narrative events, global and local shocks are generated mathematically inside the Hard Layer:

- **Global Commodity & Energy Index ($P_t^{oil}$):** Follows a mean-reverting Ornstein-Uhlenbeck process with Poisson jump shocks, creating organic global energy crises:
  $$dP_t^{oil} = \vartheta (\bar{P}^{oil} - P_t^{oil})dt + \sigma_{oil} dW_t + J_t dN_t(\lambda_{jump})$$
- **Eurozone Business Cycle ($Y_t^{EZ}, \pi_t^{EZ}$):** Follows a bivariate autoregressive $AR(2)$ cycle, driving external demand for domestic industrial exports and tourism.
- **Local Climate & Drought Index ($\Omega_t^{clim}$):** Seasonal stochastic Markov process that periodically triggers multi-month droughts, penalizing agricultural output and domestic hydro-energy generation.
- **The Supranational Central Bank (Exogenous Institutional Rival):** Sets the base policy interest rate ($i_t^{ECB}$) via an inertial Taylor Rule anchored to Eurozone inflation ($\pi_t^{EZ}$) and output gap, plus a minor weight ($\omega_{dom} \approx 0.10$) on domestic conditions:
  $$i_t^{ECB} = \max\left(0, \; \rho_{ecb} i_{t-1}^{ECB} + (1 - \rho_{ecb})\left[r^* + \pi_t^{EZ} + \phi_\pi(\pi_t^{EZ} - \bar{\pi}) + \phi_y(Y_t^{EZ} - \bar{Y}^{EZ})\right]\right)$$
  If the player passes an aggressive populist spending bill before an election that stokes inflation, the Central Bank will hike rates or hold them high, neutralizing fiscal stimulus and inflicting immediate variable-rate mortgage pain (Euribor) on domestic voters.

### 3.2 Demographic, Generational & Migration Sub-Engine
A $3\%$ aggregate GDP growth rate is politically meaningless if the bottom $60\%$ of households suffer a real wage drop. To capture distributional and generational conflict, the population is tracked across **6 Socio-Generational Cohorts** ($c \in \{1 \dots 6\}$):

| Cohort | Economic Role & Income Source | Tax & Macro Sensitivity | Behavioral & Demographic Dynamics |
| :--- | :--- | :--- | :--- |
| **1. Children (0–17)** | Dependents (No market income) | Dependent on household transfers and public services | Accumulate future Human Capital ($H_{t+k}$) via **Basic Education** spending. |
| **2. Youth / Precariat (18–34)** | Entry wages, temporary gigs, shadow work, hiring subsidies | Crushed by high Labor Tax Wedges ($\tau_L$), high rents, and low labor demand | Very High Marginal Propensity to Consume ($MPC \approx 0.92$); drives **Fertility Rate** and **Brain Drain**. |
| **3. Prime Working Class (35–64)** | Formal unionized wages, permanent contracts | Sensitive to income tax (*IRPF*), VAT, energy prices, and mortgage rates (Euribor) | Moderate-High MPC ($0.75$); heavily indebted via variable/mixed mortgages; core union strike base. |
| **4. High-Skill / Managers (30–64)** | High salaries, corporate bonuses, equity | Sensitive to top marginal *IRPF* brackets and R&D/tech sector health | Moderate MPC ($0.50$); builds private savings; emigrates if domestic net wages lag the Eurozone. |
| **5. Capitalists / Rentiers (Adult)** | Corporate profits, dividends, real estate rents | Sensitive to corporate tax ($\tau_K$), wealth taxes, property laws, and bond spreads | Low MPC ($0.20$); controls domestic private capital formation ($K_t$) and capital flight. |
| **6. Retirees / Pensioners (65+)** | State pensions (indexed to CPI), private savings, rental income | Immune to labor shocks; fierce defenders of CPI pension indexation | High MPC ($0.85$); highest electoral turnout; heavy consumers of healthcare and domestic services. |

**Closed-Loop Household Disposable Income & Consumption:**
Each cohort $c$ receives net monthly disposable income $YD_{c,t}$ and allocates it between consumption $C_{c,t}$ and private savings $S_{c,t}$:
$$YD_{c,t} = \text{WageIncome}_{c,t}(1 - \tau_{IRPF,c} - \tau_{SS,w}) + \text{CapitalRentIncome}_{c,t}(1 - \tau_K - \tau_{wealth}) + \text{Transfers}_{c,t} - \text{DebtService}_{c,t}(i_t^{ECB})$$
$$C_{c,t} = MPC_c \cdot YD_{c,t}, \quad S_{c,t} = (1 - MPC_c) \cdot YD_{c,t}$$
Notice $\text{DebtService}_{c,t}(i_t^{ECB})$: when the ECB hikes rates or domestic bond spreads pass through into banking rates, Cohort 3 (Prime Working Class) suffers an immediate contraction in disposable income, crushing domestic retail demand within 2–3 ticks.

**Endogenous Demographic Flows:**
- **Education Pipeline:** Split into **Basic Education (0–17)** (long-term legacy impact and child welfare) and **Higher Education & Vocational Training (*FP*)**, which upgrades the active Human Capital stock ($H_t$) of entering youth over a 24–36 month distributed lag.
- **Endogenous Fertility ($f_t$):** Birth rates fall dynamically when the Youth Housing Cost-to-Income ratio ($R_t^{rent} / YD_{2,t}$) and Youth Temporary Contract rates rise, worsening the long-run pension dependency ratio.
- **Brain Drain ($M_t^{out}$):** Triggered when high-skill domestic net wages $W_{H,t}(1 - \tau_{L,high})$ fall below the Eurozone benchmark or when youth unemployment spikes, actively draining the nation's Human Capital ($H_t$).
- **Labor Immigration ($M_t^{in}$):** Driven by labor shortages in Agriculture, Construction, and Hospitality; eases wage pressure and boosts Social Security contributors, while increasing short-term demand on housing stock and public services.

### 3.3 The 7 Production Sectors & Closed Input-Output Structure
GDP is disaggregated into **7 Interdependent Sectors** ($j \in \{1 \dots 7\}$). Supply capacity is governed by an Endogenous Growth Production Function with Distortionary Tax Wedges, while actual monthly output adjusts to aggregate sectoral demand (domestic consumption $\sum_c \omega_{c,j} C_{c,t}$, intermediate input demand via a Leontief Input-Output matrix $\mathbf{A}_{IO}$, investment $I_{j,t}$, government purchases $G_{j,t}$, and Net Exports $NX_{j,t}$):

$$Y_{j,t}^{pot} = A_{j,t} \cdot K_{j,t}^{\alpha_j} \cdot (H_{j,t} L_{j,t})^{\beta_j} \cdot E_{j,t}^{1 - \alpha_j - \beta_j}$$

1. **Energy & Utilities ($j=1$):** Sets the baseline electricity/fuel input cost ($E_{j,t}$) for all other sectors. Subsidizing energy masks inflation short-term but builds a massive fiscal cliff. Renewable public/private capex gradually lowers sensitivity to exogenous $P_t^{oil}$ shocks over 24–36 ticks.
2. **Agriculture & Food ($j=2$):** Relies on energy, climate ($\Omega_t^{clim}$), and temporary/immigrant labor. Directly drives **Food CPI**.
3. **Heavy Industry & Auto – Tradables ($j=3$):** Export powerhouse employing unionized permanent workers. Because currency devaluation is impossible inside the Eurozone, global competitiveness ($NX_{3,t}$) depends strictly on **Real Effective Unit Labor Costs** ($W_{3,t}/A_{3,t}$ relative to $\pi_t^{EZ}$) and industrial energy prices.
4. **Tech, Pharma & High-Value Services ($j=4$):** Driven by Total Factor Productivity ($A_{4,t}$) and High-Skill Labor ($H_{4,t}$). Highly sensitive to R&D incentives and Brain Drain.
5. **Real Estate & Construction ($j=5$):** Driven by interest rates ($i_t^{ECB} + \text{Spread}_t$), demographic inflows, tourist rental diversion, and municipal/regional land-use laws. Tracks an explicit **Available Housing Stock ($HS_t$)** and **Market Rent Index ($R_t^{rent}$)**. Artificially low rates or reckless buyer subsidies breed endogenous housing bubbles; poorly designed rent caps freeze supply and divert units into Sector 6 tourist lets.
6. **Tourism, Hospitality & Retail ($j=6$):** Labor-intensive buffer that absorbs youth, temporary, and shadow labor; driven by domestic disposable income ($\sum_c C_{c,t}$) and Eurozone tourist demand ($Y_t^{EZ}$). Competes directly with Cohort 2 (Youth) for urban housing stock via short-term tourist rentals.
7. **Public Sector – Health, Basic Ed, Higher Ed/FP, Admin ($j=7$):** Funded by the state budget; sets social stability, long-term human capital growth ($H_t$), and **Administrative State Capacity ($\Xi_t$)**—which governs tax audit efficiency and regulatory enforcement across the entire economy.

**Uncoupled Innovation ($A_t$) & Capital Accumulation ($K_t$):**
- **Total Factor Productivity ($A_{j,t}$):** Evolves via R&D subsidies, corporate tax credits, and public infrastructure over multi-year distributed lags. It is **not** hard-gated by domestic education ($H_t$), allowing firms to import automation or foreign tech even if domestic schooling lags—though doing so widens wage inequality between Cohort 4 (High-Skill) and Cohorts 2/3.
- **Capital Formation ($K_{j,t}$):** Evolves via $K_{j,t} = (1 - \delta_j)K_{j,t-1} + I_{j,t}$. Private investment $I_{j,t}$ slows when corporate taxes ($\tau_K$) or regulatory uncertainty rise, or when sovereign bond spreads spike and crowd out private borrowing:
  $$r_t^{corp} = i_t^{ECB} + \chi \cdot \text{Spread}_t + \text{premium}_j$$

### 3.4 Three-Tier Labor Market & The Shadow Economy
Labor ($L_{j,t}$) in each private sector is split across three tiers, capturing the structural dualism of Southern European labor markets:

- **Permanent Contracts (*Indefinidos*):** Protected by statutory severance/firing costs ($\Phi_{fire}$); unionized wages are sticky downward and indexed partially to expected inflation.
- **Temporary Contracts (*Temporales*):** Low firing costs; absorbs immediate recessionary layoffs and seasonal swings. If firing costs on *Indefinidos* are raised without rigorous labor inspection ($\Xi_t$), firms substitute *Temporales* via contract rotation.
- **Shadow / Informal Economy (*Economía Sumergida*):** Produces survival cash for Cohorts 2 and 3, keeping street consumption afloat during downturns, but pays **$0\%$ income/payroll tax** and erodes VAT collection. Its share ($\theta_{shadow,t}$) expands endogenously whenever the **Labor Tax Wedge** ($\tau_{IRPF} + \tau_{SS}$) or statutory Minimum Wage (*SMI*) exceeds marginal productivity in low-margin sectors (Sectors 2, 5, 6), modulated inversely by State Inspection Capacity ($\Xi_t$).

### 3.5 Disaggregated Inflation & The Lucas Critique (Expectations Engine)
Economic agents do not react mechanically to today's numbers—they react to what they anticipate the government will do next.

- **Forward-Looking Expectations ($\mathbb{E}_t$):** Every month, the engine updates Expected Inflation ($\mathbb{E}_t[\pi_{t+12}]$) and Expected Structural Deficit ($\mathbb{E}_t[\text{Deficit}_{t+12}/Y_t]$) as a weighted combination of adaptive historical trends and forward-looking policy announcements evaluated by the DMaster, anchored by **Institutional Credibility ($\text{Credibility}_t \in [0, 1]$)**. Announcing an unfunded tax cut or spending spree causes bond markets and firms to price in future inflation or debt distress immediately.
- **Sectoral Phillips Curves:** Each sector $j$ forms prices based on forward expectations, unit labor costs, energy input costs, sectoral VAT changes, and its capacity output gap:
  $$\pi_{j,t} = \lambda_j \mathbb{E}_t[\pi_{t+12}] + \gamma_j \left(\Delta \ln W_{j,t} - \Delta \ln A_{j,t}\right) + \psi_j \Delta \ln P_t^{energy} + \Delta \tau_{VAT,j} + \kappa_j \left(\frac{Y_{j,t} - Y_{j,t}^{pot}}{Y_{j,t}^{pot}}\right)$$
- **Cohort-Specific CPI ($\pi_{c,t}$):** Each household cohort experiences a distinct inflation rate weighted by its specific consumption basket ($\omega_{c,j}$):
  $$\pi_{c,t} = \sum_{j=1}^6 \omega_{c,j} \pi_{j,t} + \omega_{c,rent} \Delta \ln R_t^{rent}$$
  Spikes in Food ($j=2$), Energy ($j=1$), and Rent ($R_t^{rent}$) inflict severe real-wage drops on the Youth (Cohort 2) and Retirees (Cohort 6) even when headline macroeconomic CPI appears moderate.

### 3.6 Non-Zero-Sum Fiscal Accounting, Regional Transfers & The Sovereign Debt Spiral
The budget is not constrained by an artificial zero-sum cap; the player can increase spending across multiple programs simultaneously by issuing sovereign debt. The constraint is enforced organically by the bond market and constitutional budget law.

- **Bucket 1: Social Security & *La Hucha de las Pensiones* (Reserve Fund)**
  $$\text{SS Balance}_t = \text{Payroll Taxes}(\tau_{SS} \cdot W_t L_t^{formal}) - \text{Pensions}_t(\text{CPI Indexation, Retirement Age, Retiree Pop}) - \text{Unemployment Benefits}_t$$
  Deficits drain the Reserve Fund (*Hucha*). Once depleted, Social Security deficits must be covered via explicit transfers from the General State Budget, immediately worsening the primary fiscal deficit.
- **Bucket 2: General State Budget (*Presupuestos Generales del Estado*) & Regional Execution**
  - **Tax Levers:** Progressive Income Tax (*IRPF* across brackets), Corporate Tax ($\tau_K$), Disaggregated VAT (General $21\%$, Reduced $10\%$, Super-Reduced $4\%$), Payroll Taxes ($\tau_{SS}$), and Wealth/Windfall Taxes.
  - **Spending Levers:** Healthcare, Basic Education, Higher Ed/FP, R&D Subsidies, Public Infrastructure, Energy Subsidies, Youth Hiring Subsidies, Public Administration ($\Xi_t$), Regional Transfers (*Financiación Autonómica*), and Mandatory Debt Servicing ($r_t^{gov} B_{t-1}$).
  - **Territorial Execution Friction (*Estado de las Autonomías*):** Because Healthcare, Education, and Housing are administered at the regional level, central budget allocations pass through a **Regional Execution Multiplier ($\eta_{reg,t} \in [0.65, 1.15]$)**. If the player starves regional transfers or alienates Regional Barons, regional governments slow-walk implementation or divert funds, blunting the impact of central spending.
- **Sovereign Bond Spreads (*Prima de Riesgo*) – Clamped Exponential Specification:**
  $$B_t = B_{t-1} + \text{Primary Deficit}_t + \frac{r_t^{gov}}{12} B_{t-1}$$
  $$r_t^{gov} = i_t^{ECB} + \text{Spread}_t$$
  To prevent numerical explosion while preserving terrifying non-linear debt spirals, the sovereign spread follows a bounded logistic-exponential curve calibrated in basis points (up to a crisis ceiling of $850\text{ bps}$):
  $$\text{Spread}_t = \text{Spread}_{max} \cdot \left(1 - \exp\left(-\max\left(0, \; \theta_1 \left(\frac{B_t}{Y_t} - \bar{b}\right) + \theta_2 \frac{\mathbb{E}_t[\text{Deficit}_{t+12}]}{Y_t} - \theta_3 \text{Credibility}_t\right)\right)\right)$$
  **The Bailout Threshold:** If $\text{Spread}_t$ exceeds **$550\text{ bps}$** for 3 consecutive months, domestic banks freeze credit ($K_{j,t}$ collapses) and the European Commission / ECB triggers an ultimatum: accept a **Sovereign Bailout Memorandum (Troika Intervention)**—which strips the player of fiscal autonomy and forces automatic austerity cuts—or face a disorderly sovereign default and immediate government collapse.

## 3.7 Stock-Flow Consistent (SFC) Short- & Long-Run Mathematical Specification (v2.2)

To guarantee strict **Stock-Flow Consistency (SFC)**, **Closed Demographic/Wealth/Labor Accounting**, realistic **High-Frequency Liquidity & Supply-Chain Frictions ($t = 1 \dots 12$)**, and a **Stable Balanced Growth Path (BGP) with Endogenous Structural Transformation ($t = 0 \to 240+$ months)**, the Hard Layer enforces the following mathematical identities and laws of motion at every monthly tick $t$:

### 3.7.1 Unit-of-Account Discipline, Inventory Buffers & National Income Identities

The engine enforces a strict **Two-Layer Accounting Standard** at every monthly tick $t$:

- **Real Layer (Base-Year $t=0$ Constant Euros, $P_{j,0} = 1.0$):** Physical gross output $X_{j,t}^{real}$, real sales $X_{j,t}^{sales}$, physical inventory stocks $INV_{j,t}$, unfilled order backlogs $BKL_{j,t}$, Time-Varying Leontief clearing $\mathbf{A}_{IO,t}$, real consumption $C_{c,t}^{real}$, real government purchases $G_{j,t}^{real}$, real investment $I_{j,t}^{real}$, and real net exports $NX_{j,t}^{real}$.
    
- **Nominal Layer (Current Euros at Tick $t$):** All factor incomes, working capital credit lines, taxes, transfers, sovereign/corporate/household debt stocks, bank balance sheets, and fiscal cash accounts.
    

#### A. Sectoral Price Levels, Inventory Scarcity & GDP Deflator

Each sector $j \in \{1 \dots 7\}$ tracks a cumulative Sectoral Price Index $P_{j,t}$ (initialized at $P_{j,0} = 1.000$):

$$P_{j,t} = P_{j,t-1} \cdot \left(1 + \frac{\pi_{j,t}}{12}\right)$$

where $\pi_{j,t}$ is the annualized sectoral inflation rate from the augmented Sectoral Phillips Curve (incorporating the **Inventory Scarcity Premium** for goods-producing sectors $j \in \{1, 2, 3, 5\}$):

$$\text{ScarcityPremium}_{j,t} = \psi_{inv,j} \cdot \max\left(0, \; \ln\left(\frac{INV_{j,t}^*}{\max(0.10 \cdot INV_{j,t}^*, \; INV_{j,t-1})}\right)\right)^2$$

$$\pi_{j,t} = \lambda_j \mathbb{E}_t[\pi_{t+12}] + \gamma_j \left(\Delta \ln W_{j,t} - \Delta \ln A_{j,t}^{eff}\right) + \psi_j \Delta \ln P_t^{energy} + \Delta \tau_{VAT,j} + \kappa_j \left(\frac{Y_{j,t}^{real} - Y_{j,t}^{pot}}{Y_{j,t}^{pot}}\right) + \text{ScarcityPremium}_{j,t}$$

#### B. Physical Inventories ($INV_{j,t}$), Order Backlogs ($BKL_{j,t}$) & Production vs. Sales

For goods-producing sectors $j \in \{1, 2, 3, 5\}$, target inventory is $INV_{j,t}^* = \nu_{inv,j} \cdot \mathbb{E}_t[X_{j,t+1}^{demand}]$ (with $\nu_{inv} = [0.5, 0.8, 1.2, 1.5]$ months):

- **Real Gross Output Including Strike Disruptions ($d_{strike,j,t} \in [0, 0.35]$):**
    
    $$X_{j,t}^{pot\_eff} = (1 - d_{strike,j,t}) \cdot X_{j,t}^{pot}$$
    
    $$X_{j,t}^{planned} = \mathbb{E}_{t-1}[X_{j,t}^{demand}] + \frac{1}{3}\left(INV_{j,t-1}^* - INV_{j,t-1}\right) + \frac{1}{2} BKL_{j,t-1}$$
    
    $$X_{j,t}^{real} = X_{j,t}^{pot\_eff} \cdot \left(1 + 0.15 \cdot \tanh\left(\frac{X_{j,t}^{planned} - X_{j,t}^{pot\_eff}}{0.15 \cdot X_{j,t}^{pot\_eff}}\right)\right)$$
    
- **Sales Realization, Inventory Law of Motion & Backlog Accumulation:**
    
    $$X_{j,t}^{sales} = \min\left(X_{j,t}^{demand} + BKL_{j,t-1}, \; X_{j,t}^{real} + INV_{j,t-1}\right)$$
    
    $$INV_{j,t} = INV_{j,t-1} + X_{j,t}^{real} - X_{j,t}^{sales}, \qquad BKL_{j,t} = \max\left(0, \; X_{j,t}^{demand} + BKL_{j,t-1} - X_{j,t}^{sales}\right)$$
    
    _(In strict NIA accounting, unsold inventory accumulation $\Delta INV_{j,t} = INV_{j,t} - INV_{j,t-1}$ is recorded as Corporate Inventory Investment, ensuring total real value added $Y_{j,t}^{real} = v_{j,t} X_{j,t}^{real}$ equals total expenditure)._
    

#### C. Real & Nominal Monthly Value Added

With time-varying Leontief value-added share $v_{j,t} = 1 - \sum_{i=1}^7 a_{i,j,t}$:

$$Y_{j,t}^{real} = v_{j,t} X_{j,t}^{real}, \qquad Y_t^{real} = \sum_{j=1}^7 Y_{j,t}^{real}$$

$$Y_{j,t}^{nom} = P_{j,t} Y_{j,t}^{real}, \qquad Y_t^{nom} = \sum_{j=1}^7 Y_{j,t}^{nom}, \qquad P_t^{GDP} = \frac{Y_t^{nom}}{Y_t^{real}}$$

#### D. Exact Decomposition of Nominal Value Added (Strict Partition of Unity)

100% of Nominal Value Added in Private Sectors ($j \in \{1 \dots 6\}$) is exhausted by Formal Active Labor Compensation, Co-Paid _ERTE_ Furlough Top-Ups, Shadow Labor Income, and Gross Operating Surplus ($\Pi_{j,t}^{nom}$):

- **Formal Wage Bill & Employer Payroll Tax ($W_{j,t}^{formal}$):**
    
    $$\text{LaborCost}_{j,t}^{formal} = \left(W_{j,t}^{indef} (1 - d_{strike,j,t}) L_{j,t}^{indef} + W_{j,t}^{temp} (1 - d_{strike,j,t}) L_{j,t}^{temp}\right)(1 + \tau_{SS,e}) + 0.15 \cdot W_{j,t}^{indef} L_{j,t}^{ERTE}$$
    
    _(Workers on _ERTE_ receive 70% of baseline wage paid from the Social Security Bucket and a 15% retention top-up from the employer; strikers lose wage pay for strike days $d_{strike,j,t}$)._
    
- **Shadow Sector Income ($Y_{j,t}^{shadow}$):**
    
    $$Y_{j,t}^{shadow} = W_{j,t}^{shad} L_{j,t}^{shad}$$
    
- Corporate Gross Operating Surplus ($\Pi_{j,t}^{corp}$ for $j \in \{1, 2, 3, 4, 6\}$) & Sector 5 Rental Split:
    
    $$\Pi_{j,t}^{corp} = \max\left(0, \; Y_{j,t}^{nom} - \text{LaborCost}_{j,t}^{formal} - Y_{j,t}^{shadow}\right)$$
    
    $$\Pi_{5,t}^{total} = \max\left(0, \; Y_{5,t}^{nom} - \text{LaborCost}_{5,t}^{formal} - Y_{5,t}^{shadow}\right)$$
    
    $$R_{housing,t}^{pool} = \Pi_{5,t}^{total} \cdot \text{clip}\left(\theta_{rent,5} \frac{R_t^{rent}}{P_{5,t}}, \; 0.30, \; 0.80\right), \qquad \Pi_{5,t}^{corp} = \Pi_{5,t}^{total} - R_{housing,t}^{pool}$$
    

### 3.7.2 Closed Demographic, Two-Stage Human Capital & Intergenerational Bequest Matrix

#### A. Two-Stage Human Capital Pipeline ($H_{basic,t} \to H_t$)

- **Stage 1 — Foundational Childhood Cognitive Stock ($H_{basic,t}$, Cohort 1, 8-Year EMA $\lambda_{basic} = \frac{1}{96}\text{/m}$):**
    
    $$H_{basic,t} = (1 - \lambda_{basic}) H_{basic,t-1} + \lambda_{basic} \left(\frac{\eta_{reg,t} G_{basic\_ed,t}^{real} / N_{1,t}}{G_{basic\_ed,0}^{real} / N_{1,0}}\right)^{0.40}$$
    
- **Stage 2 — Active Workforce Human Capital ($H_t$) & Vocational/Tertiary Multiplier ($\lambda_{fp} = \frac{1}{30}\text{/m}$):** The trainability of youth entering Higher Ed & _Formación Profesional_ (_FP_) is multiplicatively anchored by the foundational cognitive stock they accumulated as children ($H_{basic,t-1}$):
    
    $$H_t^{target} = H_{basic,t-1}^{0.55} \cdot \left(\frac{\eta_{reg,t} G_{fp\_uni,t}^{real} / N_{2,t}}{G_{fp\_uni,0}^{real} / N_{2,0}}\right)^{0.45}$$
    
    $$H_t = (1 - \lambda_{fp}) H_{t-1} + \lambda_{fp} H_t^{target} - \xi_{drain} \frac{M_t^{out}}{N_{2,t} + N_{4,t}}$$
    
- Endogenous Education Upskilling Split ($\psi_{high,t}$):
    
    $$\psi_{high,t} = \text{clip}\left(0.24 \cdot H_t^{1.2}, \; 0.15, \; 0.48\right), \qquad \psi_{prime,t} = 1.0 - \psi_{high,t} - \psi_{cap} \quad (\psi_{cap} = 0.04)$$
    

#### B. Closed Demographic Flows & Mortality ($N_{1,t} \dots N_{6,t}$)

With statutory retirement age $\text{RetAge}_t \in [62.0, 68.0]$ (baseline $65.0$) and working duration $D_{work,t} = 12 \cdot (\text{RetAge}_t - 35)$:

- Births, Aging & Retiree Mortality:
    
    $$B_{births,t} = \frac{f_t}{34 \times 12} \cdot \left(0.50 \cdot N_{2,t-1} + 0.22 \cdot (N_{3,t-1} + N_{4,t-1})\right)$$
    
    $$\text{Flow}_{1 \to 2, t} = \frac{1}{216} N_{1,t-1}, \qquad \text{Flow}_{2 \to 345, t} = \frac{1}{204} N_{2,t-1}$$
    
    $$\text{Flow}_{3 \to 6, t} = \frac{1}{D_{work,t}} N_{3,t-1}, \quad \text{Flow}_{4 \to 6, t} = \frac{1}{D_{work,t}} N_{4,t-1}, \quad \text{Flow}_{5 \to 6, t} = \frac{0.5}{D_{work,t}} N_{5,t-1}$$
    
    $$m_{6,t} = \frac{1}{258} \cdot \left(1 - 0.08 \ln\left(\frac{\eta_{reg,t} G_{health,t}^{real}}{G_{health,0}^{real}}\right)\right), \qquad \text{Deaths}_{6,t} = m_{6,t} N_{6,t-1}$$
    
- Cohort Population Laws of Motion:
    
    - $N_{1,t} = N_{1,t-1} + B_{births,t} - \text{Flow}_{1 \to 2, t}$
        
    - $N_{2,t} = N_{2,t-1} + \text{Flow}_{1 \to 2, t} - \text{Flow}_{2 \to 345, t} + 0.55 M_t^{in} - 0.60 M_t^{out}$
        
    - $N_{3,t} = N_{3,t-1} + \psi_{prime,t} \text{Flow}_{2 \to 345, t} - \text{Flow}_{3 \to 6, t} + 0.45 M_t^{in}$
        
    - $N_{4,t} = N_{4,t-1} + \psi_{high,t} \text{Flow}_{2 \to 345, t} - \text{Flow}_{4 \to 6, t} - 0.40 M_t^{out}$
        
    - $N_{5,t} = N_{5,t-1} + \psi_{cap} \text{Flow}_{2 \to 345, t} - \text{Flow}_{5 \to 6, t}$
        
    - $N_{6,t} = N_{6,t-1} + \text{Flow}_{3 \to 6, t} + \text{Flow}_{4 \to 6, t} + \text{Flow}_{5 \to 6, t} - \text{Deaths}_{6,t}$
        

### 3.7.3 Two-Pool Unemployment Hysteresis, _ERTE_ Stabilizers & Skill-Biased Labor Clearing

#### A. Endogenous Skill-Biased Labor Shares ($\beta_{j,t}^{high}$ vs. $\beta_{j,t}^{low}$)

As sectoral automation/TFP ($A_{j,t}$) rises, production shifts away from low/mid-skill labor toward high-skill labor:

$$\beta_{j,t}^{high} = \text{clip}\left(\beta_{j,0}^{high} + \xi_{tech,j} \ln\left(\frac{A_{j,t}}{A_{j,0}}\right), \; 0.05, \; \beta_j - 0.05\right), \qquad \beta_{j,t}^{low\_mid} = \beta_j - \beta_{j,t}^{high}$$

#### B. _ERTE_ Furlough Buffer & Cost-Minimizing Target Labor Demand ($L_{j,t}^{target}$)

When $L_{j,t}^{target} < L_{j,t-1}$:

- If the player has activated an **Emergency _ERTE_ Decree** ($\mathbb{I}_{ERTE,t} = 1$), $65\%$ of excess permanent workers who would otherwise be laid off are transferred into the furlough pool $L_{j,t}^{ERTE}$ (preserving their job match for automatic recall when $L_{j,t}^{target}$ recovers), while normal layoffs proceed on the remainder.
    
- Layoffs occur first in _Temporales_ ($\eta_{fire}^{temp} = 0.22/\text{m}$) and slower in _Indefinidos_ ($\eta_{fire}^{indef} = \frac{0.035}{1 + \Phi_{fire}}/\text{m}$).
    

#### C. Short-Term vs. Long-Term Unemployment Hysteresis ($U_t^{ST}, U_t^{LT}$) & NAIRU Drift ($u_t^*$)

Total unemployed workers $U_t = LF_t^{total} - L_t^{total\_employed}$ are partitioned into **Short-Term Unemployed ($U_t^{ST}$, $<12\text{m}$)** and **Long-Term Unemployed ($U_t^{LT}$, $\ge 12\text{m}$)**:

- **Effective Search Pool ($U_t^{eff}$):** Long-term unemployed workers suffer skill scarring, reducing their matching efficiency to $35\%$, plus a boost from active _FP_ retraining spending:
    
    $$\zeta_{retrain,t} = \text{clip}\left(0.35 + 0.20 \ln\left(\frac{G_{fp\_uni,t}^{real}}{G_{fp\_uni,0}^{real}}\right), \; 0.20, \; 0.70\right), \qquad U_{t-1}^{eff} = U_{t-1}^{ST} + \zeta_{retrain,t} U_{t-1}^{LT}$$
    
- Beveridge Matching Function:
    
    $$M_{match,t} = \min\left(0.65 \cdot U_{t-1}, \; \mu_{match} \left(U_{t-1}^{eff}\right)^{0.5} V_t^{0.5}\right)$$
    
    Matches draw from $U_{t-1}^{ST}$ and $U_{t-1}^{LT}$ in proportion to their shares in $U_{t-1}^{eff}$:
    
    $$H_t^{hires,ST} = M_{match,t} \frac{U_{t-1}^{ST}}{U_{t-1}^{eff}}, \qquad H_t^{hires,LT} = M_{match,t} \frac{\zeta_{retrain,t} U_{t-1}^{LT}}{U_{t-1}^{eff}}$$
    
- **Laws of Motion for $U_t^{ST}$ and $U_t^{LT}$ & Endogenous NAIRU ($u_t^*$):**
    
    $$U_t^{ST} = U_{t-1}^{ST} + \text{Layoffs}_t - H_t^{hires,ST} - \frac{1}{12} \max\left(0, \; U_{t-1}^{ST} - H_t^{hires,ST}\right)$$
    
    $$U_t^{LT} = U_{t-1}^{LT} + \frac{1}{12} \max\left(0, \; U_{t-1}^{ST} - H_t^{hires,ST}\right) - H_t^{hires,LT}$$
    
    $$u_t^* = u_0^* + 0.45 \cdot \left(\frac{U_t^{LT}}{LF_t^{total}} - \frac{U_0^{LT}}{LF_0^{total}}\right)$$
    
    This time-varying $u_t^*$ feeds directly into the **Endogenous Wage Curve**:
    
    $$\Delta \ln W_{j,t} = \frac{1}{12} \left( \omega_E \mathbb{E}_t[\pi_{t+12}] + (1 - \omega_E)\pi_{t-1} + \Delta \ln A_{j,t}^{eff} - \phi_u (u_t - u_t^*) \right)$$
    

### 3.7.4 Tobin's-$q$, SME Liquidity Defaults, Public Infrastructure Stock & Housing Pipeline

#### A. Disaggregated Public Infrastructure Stock ($K_t^{grid\_rail}, K_t^{water}$) & Congestion

Public infrastructure spending $G_{infra,t}^{real}$ is split between **Logistics/Grid Capital ($K_t^{grid\_rail}$, share $1 - \theta_{water,t}$)** and **Hydrological/Desalination Capital ($K_t^{water}$, share $\theta_{water,t}$, baseline $0.20$)** with depreciation $\delta_{pub} = 0.0025/\text{m}$ ($3.0\%/\text{yr}$):

$$K_t^{grid\_rail} = (1 - \delta_{pub}) K_{t-1}^{grid\_rail} + (1 - \theta_{water,t}) \eta_{reg,t} G_{infra,t}^{real}$$

$$K_t^{water} = (1 - \delta_{pub}) K_{t-1}^{water} + \theta_{water,t} \eta_{reg,t} G_{infra,t}^{real}$$

- **Congestion-Adjusted Effective Sectoral TFP ($A_{j,t}^{eff}$):**
    
    $$A_{j,t}^{eff} = A_{j,t} \cdot \left(\frac{K_{t-1}^{grid\_rail} / K_0^{grid\_rail}}{Y_{t-1}^{real} / Y_0^{real}}\right)^{\gamma_{pub}} \quad (\gamma_{pub} = 0.12)$$
    
- **Drought Mitigation ($\Omega_t^{eff\_damage}$):**
    
    $$\Omega_t^{eff\_damage} = \Omega_t^{clim} \cdot \exp\left(-0.85 \cdot \frac{K_{t-1}^{water} - K_0^{water}}{K_0^{water}}\right)$$
    

#### B. Corporate Debt ($D_{j,t}^{corp}$), SME Working Capital Squeeze & Insolvency Destruction ($\delta_{bankrupt,j,t}$)

Each private sector $j \in \{1 \dots 6\}$ carries corporate debt $D_{j,t}^{corp}$ (used for working capital and externally financed capex) at corporate lending rate $r_{j,t}^{corp}$:

$$\text{CashFlowMargin}_{j,t} = \frac{\Pi_{j,t}^{corp} - \frac{r_{j,t}^{corp}}{12} D_{j,t-1}^{corp}}{Y_{j,t}^{nom}}$$

When $\text{CashFlowMargin}_{j,t}$ falls below the sectoral survival threshold $\underline{m}_j \approx 0.04$, SMEs default at monthly bankruptcy rate:

$$\delta_{bankrupt,j,t} = \text{clip}\left(0.08 \cdot \max\left(0, \; \underline{m}_j - \text{CashFlowMargin}_{j,t}\right), \; 0.0, \; 0.015\right)$$

- **Capital & Debt Laws of Motion with Insolvency Scarring:**
    
    $$K_{j,t} = \left(1 - \delta_j - \delta_{bankrupt,j,t}\right) K_{j,t-1} + I_{j,t}^{real}$$
    
    $$D_{j,t}^{corp} = \left(1 - \mu_{corp\_amort} - \delta_{bankrupt,j,t}\right) D_{j,t-1}^{corp} + \max\left(0, \; P_t^{cap} I_{j,t}^{real} - \phi_{retain} (1 - \tau_K)\Pi_{j,t}^{corp}\right)$$
    
    where $I_{j,t}^{real}$ follows the Tobin's $q$ schedule from Section 3.7.4.
    

### 3.7.5 SFC Household Balance Sheets, Euribor Reset Queue, Bequests & Bank NPL/CAR Nexus

#### A. Rolling 12-Month Euribor Mortgage Reset Queue ($\bar{r}_{c,t}^{mort}$)

With variable-rate mortgage share $\theta_{var} = 0.55$ (resetting at $\frac{1}{12}$ per month to spot mortgage rate $r_t^{mort}$) and fixed-rate share $1 - \theta_{var} = 0.45$:

$$\bar{r}_{c,t}^{mort} = \frac{(1 - \mu_{amort}) D_{c,t-1} \left[\left(1 - \frac{\theta_{var}}{12}\right)\bar{r}_{c,t-1}^{mort} + \frac{\theta_{var}}{12} r_t^{mort}\right] + \text{NewCredit}_{c,t} \cdot r_t^{mort}}{D_{c,t}}$$

Monthly household interest service in $YD_{c,t}$ is strictly $\text{DebtService}_{c,t} = \frac{\bar{r}_{c,t-1}^{mort}}{12} D_{c,t-1}$, while principal amortization $\mu_{amort} D_{c,t-1}$ is a financial balance-sheet transfer.

#### B. Closed Intergenerational Bequest Loop & Wealth Laws of Motion ($W_{c,t}^{fin}, W_{c,t}^{house}$)

When Retirees (Cohort 6) die at rate $m_{6,t}$, their net financial and housing estates are taxed at the regional-execution-adjusted **Inheritance Tax ($\tau_{inherit} \cdot \eta_{reg,t}$)** and distributed to younger cohorts $c \in \{2 \dots 5\}$ via fixed bequest shares $\beta_c^{beq} = [0.04, 0.24, 0.27, 0.45]$ ($\sum_{c=2}^5 \beta_c^{beq} = 1.00$):

$$\text{EstateFin}_t = m_{6,t} W_{6,t-1}^{fin}, \qquad \text{EstateHouse}_t = m_{6,t} W_{6,t-1}^{house}$$

$$\text{Tax}_{inherit,t} = \tau_{inherit,t} \cdot \eta_{reg,t} \cdot \left(\text{EstateFin}_t + \text{EstateHouse}_t\right)$$

- **For Cohorts $c \in \{2, 3, 4, 5\}$:**
    
    $$W_{c,t}^{fin} = W_{c,t-1}^{fin}\left(1 + \frac{r_t^{dep}}{12}\right) + S_{c,t} - \mu_{amort} D_{c,t-1} + \beta_c^{beq} (1 - \tau_{inherit,t}\eta_{reg,t}) \text{EstateFin}_t$$
    
    $$W_{c,t}^{house} = W_{c,t-1}^{house}\frac{P_t^{house}}{P_{t-1}^{house}} + \beta_c^{beq} (1 - \tau_{inherit,t}\eta_{reg,t}) \text{EstateHouse}_t$$
    
- **For Cohort 6 (Retirees):**
    
    $$W_{6,t}^{fin} = (1 - m_{6,t}) W_{6,t-1}^{fin}\left(1 + \frac{r_t^{dep}}{12}\right) + S_{6,t} - \mu_{amort} D_{6,t-1}$$
    
    $$W_{6,t}^{house} = (1 - m_{6,t}) W_{6,t-1}^{house}\frac{P_t^{house}}{P_{t-1}^{house}}$$
    
    _(Note: When liquidating $\tau_{inherit,t} \eta_{reg,t} \text{EstateHouse}_t$ to pay inheritance taxes, ownership share transfers into private buyers smoothly without destroying physical housing units $HS_t$, and $\text{Tax}_{inherit,t}$ flows directly into State/Regional Tax Revenue)._
    
- **Endogenous Net Wealth Gini ($Gini_t^{W}$):** Computed monthly across the 5 adult cohorts using population weights $N_{c,t}$ and net worth $NW_{c,t} = W_{c,t}^{fin} + W_{c,t}^{house} - D_{c,t}$.
    

#### C. Banking Sector Non-Performing Loans ($\text{NPL}_t$), Capital Adequacy ($CAR_t$) & Credit Crunch

Household mortgage default rate $\delta_{default,hh,t}$ rises when Cohort 2/3 debt-service-to-income exceeds $35\%$. Total bank Non-Performing Loans evolve via:

$$\text{NPL}_t = (1 - \rho_{writeoff})\text{NPL}_{t-1} + \sum_{j=1}^6 \delta_{bankrupt,j,t} D_{j,t-1}^{corp} + \sum_{c=2}^6 \delta_{default,c,t} D_{c,t-1}$$

$$\text{NPL\_Ratio}_t = \frac{\text{NPL}_t}{\sum_{j=1}^6 D_{j,t}^{corp} + \sum_{c=2}^6 D_{c,t}}$$

Bank Capital Adequacy ($CAR_t$, baseline $12.5\%$) is eroded by NPL write-offs, sovereign bond mark-to-market losses (the Sovereign-Bank Doom Loop), and any **Banking Windfall Tax ($\tau_{bank\_windfall,t}$)**, and replenished by net bank interest margins:

$$\Delta CAR_t = 0.0012 - 0.35 \left(\text{NPL\_Ratio}_t - \text{NPL\_Ratio}_0\right) - 0.15 \left(\frac{\text{Spread}_t - \text{Spread}_0}{\text{Spread}_{max}}\right) - \tau_{bank\_windfall,t}$$

- **Endogenous Corporate & Mortgage Credit Spreads:**
    
    $$\chi_t = 0.65 + 0.85 \left(\frac{\text{Spread}_t}{\text{Spread}_{max}}\right)^2 + 2.50 \cdot \max\left(0, \; 0.105 - CAR_t\right)$$
    
    $$r_{j,t}^{corp} = i_t^{ECB} + \chi_t \cdot \text{Spread}_t + \text{premium}_{j,0} + 1.80 \cdot \left(\text{NPL\_Ratio}_t - \text{NPL\_Ratio}_0\right)$$
    

### 3.7.6 Endogenous Time-Varying Leontief Matrix ($\mathbf{A}_{IO,t}$), REER & Multi-Sector Trade

#### A. Secular Evolution of the Leontief Technical Coefficients ($\mathbf{A}_{IO,t}$)

Over $48 \to 240$ months, the $7 \times 7$ technical matrix $\mathbf{A}_{IO,t}$ evolves endogenously along two structural axes:

1. **Green Electrification & Decarbonization ($\theta_{renew,t}$):** Cumulative renewable share $\theta_{renew,t} \in [0.42, 0.92]$ lowers the physical fossil/energy input requirement per unit of output across all sectors $j$:
    
    $$a_{1,j,t} = a_{1,j,0} \cdot \left(1 - 0.28 \cdot (\theta_{renew,t} - \theta_{renew,0})\right)$$
    
2. **Digitalization & Software Intensity:** As economy-wide TFP grows, sectors require higher intermediate inputs from Sector 4 (Tech & High-Value Services) while economizing on traditional material inputs:
    
    $$a_{4,j,t} = a_{4,j,0} \cdot \left(\frac{A_{j,t}}{A_{j,0}}\right)^{0.35}$$
    
    At each tick $t$, value-added shares update dynamically as $v_{j,t} = 1 - \sum_{i=1}^7 a_{i,j,t}$, preserving exact input-output consistency.
    

### 3.7.7 Intra-Year Treasury Cash Seasonality, Pension Vintage & Short-Term Debt Rollover

#### A. Pension Actuarial Vintage & Replacement Rate ($P_{avg,t}^{pension}$)

Average monthly pension per retiree ($P_{avg,t}^{pension}$) evolves dynamically as existing retirees receive statutory CPI indexation ($\pi_{t-1}^{CPI}$) and new retirees ($\text{Flow}_{345 \to 6,t}$) enter with replacement rate $\rho_{replace,t}$ (baseline $0.78$ of average formal wage $\bar{W}_t^{formal}$, penalized by historical shadow/unemployment scarring $\bar{\theta}_{scar,t}$ and modulated by any legislated **Sustainability Factor** $\Psi_{sustain,t}$):

$$P_{new,t}^{pension} = \max\left(P_{min,t}^{pension}, \; \rho_{replace,t} \cdot (1 - 0.35 \bar{\theta}_{scar,t}) \cdot \Psi_{sustain,t} \cdot \bar{W}_{t-1}^{formal}\right)$$

$$P_{avg,t}^{pension} = \frac{(N_{6,t-1} - \text{Deaths}_{6,t}) P_{avg,t-1}^{pension} \left(1 + \mathbb{I}_{Dec,t} \pi_{t-1}^{annual}\right) + \text{Flow}_{345 \to 6,t} P_{new,t}^{pension}}{N_{6,t}}$$

#### B. Intra-Year Tax Seasonality, 14-Paycheck _Pagas Extras_ & Treasury Cash Account ($TCA_t$)

Let $m = (t \bmod 12) \in \{1 \dots 12\}$ be the calendar month:

- **14-Paycheck Expenditure Multiplier ($\Omega_{paga,m}$):** In Spain, pensions and public-sector civil servant salaries are paid in 14 annual installments, with double disbursements in **June ($m=6$)** and **November ($m=11$)**:
    
    $$\Omega_{paga,m} = \begin{cases} \frac{12}{14} \approx 0.857 & \text{if } m \notin \{6, 11\} \\ \frac{24}{14} \approx 1.714 & \text{if } m \in \{6, 11\} \end{cases} \qquad \left(\frac{1}{12}\sum_{m=1}^{12} \Omega_{paga,m} = 1.000\right)$$
    
- **Quarterly VAT/Corporate & Annual _IRPF_ Collection Seasonality ($\Omega_{tax,m}$):** Quarterly VAT and fractional corporate tax settlements peak in **January ($m=1$), April ($m=4$), July ($m=7$), and October ($m=10$)**, while _IRPF_ campaign settlements peak in **June ($m=6$) and November ($m=11$)**, with $\frac{1}{12}\sum_{m=1}^{12} \Omega_{tax,m} = 1.000$.
    
- **Treasury Cash Account ($TCA_t$), Short-Term T-Bills (_Letras del Tesoro_, $B_t^{short}$) & Long-Term Bonds ($B_t^{long}$):** Total Sovereign Debt is split into **Short-Term _Letras_ ($B_t^{short}$, rolling over at $\phi_{short} = \frac{1}{9}\text{/m}$ at spot rate $r_t^{gov}$)** and **Long-Term _Bonos/Obligaciones_ ($B_t^{long}$, rolling over at $\phi_{long} = \frac{1}{96}\text{/m}$)**:
    
    $$TCA_t^{pre} = TCA_{t-1} - \text{PrimaryDeficit}_{t,seasonal}^{nom} - \text{InterestService}_t^{nom}$$
    
    Whenever $TCA_t^{pre}$ drops below the statutory Treasury Liquidity Buffer ($TCA_{min} = 25.0\text{ Bn €}$, especially acute during June/November _Pagas Extras_ or crisis deficits), the Treasury must immediately auction short-term _Letras_ ($\Delta B_t^{short}$) at spot yield $r_t^{gov}$, spiking short-term rollover vulnerability.
    

### 3.7.8 Master Tick-0 Steady-State Calibration Table (v2.2 Balanced Growth Path)

|**Parameter / State Variable**|**Symbol**|**Tick-0 Calibrated Value**|**Short- & Long-Run BGP Role (t=0→240t=0 \to 240t=0→240)**|
|---|---|---|---|
|**Initial Real & Nominal Annual GDP**|$Y_0$|$1,440.0\text{ Bn €}$ ($120.0\text{ Bn/m}$)|Grows steadily at $\sim 1.3\%\text{–}1.6\%/\text{yr}$ real|
|**Baseline Inflation Target (EZ & Dom)**|$\bar{\pi}, \pi_0$|$2.00\%/\text{yr}$|Deflator reaches $\sim 1.486\times$ at Year 20|
|**ECB Equilibrium Nominal Policy Rate**|$i_0^{ECB}$|$2.50\%/\text{yr}$ ($r^* = 0.50\%$)|Taylor rule neutral anchor|
|**Initial Sovereign Spread & Avg Coupon**|$\text{Spread}_0, \bar{r}_0^{debt}$|$65\text{ bps}$ ($0.65\%$), $\bar{r}_0^{debt} = 2.85\%$|Monthly interest service $= 3.61\text{ Bn €}$|
|**Total Sovereign Debt ($B_0^{long} + B_0^{short}$)**|$B_0$|$1,520.0\text{ Bn €}$ ($1,380\text{ Bn Long} + 140\text{ Bn Letras}$)|$105.6\%$ of GDP; $TCA_0 = 35.0\text{ Bn €}$|
|**Sectoral Inventory-to-Sales Targets**|$\nu_{inv,j}$|$[0.5, 0.8, 1.2, 0.0, 1.5, 0.3, 0.0]\text{ m}$|Buffers 1–2m shocks; triggers stockout spikes if $<25\%$|
|**Corporate Debt Stock & NPL Ratio**|$D_0^{corp}, \text{NPL\_Ratio}_0$|$890.0\text{ Bn €}$ ($61.8\%$ GDP), $3.40\%$|Baseline SME bankruptcy rate $\delta_{bankrupt,0} = 0.08\%/\text{m}$|
|**Bank Capital Adequacy Ratio**|$CAR_0$|$12.50\%$ (Regulatory floor $10.50\%$)|Triggers credit crunch if NPLs or Spreads erode $CAR_t$|
|**Household Mortgage Pool & Variable Share**|$D_0^{hh}, \theta_{var}$|$660.0\text{ Bn €}$, $\theta_{var} = 55.0\%$|$\frac{1}{12}$ of variable pool resets monthly to 12m Euribor|
|**Short- vs. Long-Term Unemployment**|$u_0, U_0^{LT}/U_0$|$u_0^* = 11.5\%$ ($38\%$ in $U_0^{LT} \ge 12\text{m}$)|$U_t^{LT}$ matching weight $\zeta_{retrain,0} = 0.35$|
|**Two-Stage Human Capital Stocks**|$H_{basic,0}, H_0$|$1.000, \; 1.000$|96m lag on Basic Ed ($H_{basic}$); 30m lag on _FP_/Uni ($H_t$)|
|**Public Infrastructure & Water Stocks**|$K_0^{grid\_rail}, K_0^{water}$|$780.0\text{ Bn €}, \; 140.0\text{ Bn €}$|$\delta_{pub} = 3.0\%/\text{yr}$; prevents congestion & drought damage|
|**Pension Reserve (_Hucha_) & Avg Pension**|$Hucha_0, P_{avg,0}^{pension}$|$22.0\text{ Bn €}, \; 1,450\text{ €/m}$ (14 pays)|Double disbursement ($\Omega_{paga} = 1.714\times$) in June & Nov|
|**Initial Net Household Wealth & Gini**|$NW_0, Gini_0^W$|$7,420.0\text{ Bn €}$, $Gini_0^W = 0.585$|Closed bequest loop at mortality $m_{6,t}$ taxed at $\tau_{inherit}$|


## 4. The Soft Layer: Stakeholders, Institutions, Constitutional Rhythm & Media

Built on top of the mathematical economy is a conversational, agent-driven political world. To keep the simulation fast, scalable, and inexpensive to run, the Soft Layer utilizes an **On-Demand / Dormant Agent Architecture** orchestrated by the DMaster. Agents do not run costly autonomous LLM loops on every monthly tick; instead, the DMaster updates their structured disposition and memory ledgers in batch, hydrating a stakeholder into a full conversational agent whenever the player schedules a meeting, responds to correspondence, or triggers a policy action affecting their domain.

### 4.1 The Institutional Stakeholder Directory (Structured State Schema)
Every stakeholder $s$ in the directory maintains a persistent, deterministic state vector alongside a semantic memory ledger of past promises, betrayals, and red lines:
- `trust_score` $\in [-100, +100]$ (personal reliability based on kept vs. broken promises)
- `ideological_satisfaction` $\in [-100, +100]$ (alignment with current policy trajectory)
- `leverage_weight` $\in [0.0, 1.0]$ (current institutional, financial, or street power)
- `leak_propensity` $\in [0.0, 1.0]$ (probability of leaking private negotiations to the press)

**The Roster:**
- **The Executive & Intra-Party Core:**
  - **Chief of Staff (*Jefe de Gabinete*):** The player's permanent executive interface sub-agent. Delivers the monthly briefing, filters correspondence, flags diegetic diagnostic clues, and proposes the monthly calendar.
  - **Cabinet Ministers (5 Portfolios):** Economy & Finance, Labor & Social Security, Industry & Energy, Welfare (Health & Education), and Interior/Public Administration. Each minister belongs to one of the party's internal factions. The player can execute a **Cabinet Reshuffle (*Crisis de Gobierno*)**—firing and replacing ministers mid-term to punish leakers, appease a rival party faction, or reset public narrative after a scandal.
  - **Intra-Party Faction Barons (3 Wings):**
    1. *Fiscal Technocrats* (aligned with Brussels, bond markets, and macroeconomic stability).
    2. *Old-Guard Labor / Social Democrats* (aligned with industrial unions, *indefinidos*, and pension indexation).
    3. *Regional & Populist Barons* (control key regional governments and demand territorial infrastructure/transfers and aggressive cost-of-living relief).
- **Domestic Economic & Sectoral Titans:**
  - **Labor Syndicates (2 Heads):** The Mainstream Industrial & Public Sector Union Boss (defends permanent *indefinido* workers, civil servants, and pension indexation) and the Precariat & Service Union Boss (represents youth, hospitality, temporary workers, and tenants).
  - **Corporate Flagships & Employers' Association:** The President of the Employers' Confederation (*CEOE*-style) alongside **4 Individual Flagship CEOs (*IBEX 35* Archetypes)**:
    1. **Global Infrastructure & Renewables CEO** (key ally for public works and green energy transition).
    2. **Multinational Retail & Logistics Magnate** (sensitive to consumer demand, minimum wage, and corporate taxes).
    3. **Major Domestic Bank Chairman** (sensitive to mortgage rules, banking windfall taxes, and sovereign bond spreads—holds massive sovereign debt on balance sheet).
    4. **Telecom & Tech Champion CEO** (strategic partner for R&D innovation $A_t$ and digital infrastructure).
- **International, Diplomatic & Institutional Actors:**
  - **European Commission Representative (Brussels):** Evaluates structural reforms, monitors Stability and Growth Pact (SGP) fiscal deficit rules, and unlocks NextGen-style EU structural funds.
  - **Supranational Central Banker (ECB):** Autonomous monetary rival focused on Eurozone price stability.
  - **4 Key Foreign Ambassadors:**
    1. **United States Ambassador** (focused on defense budgets, geopolitical alignment, and digital/tech taxation).
    2. **German / Franco-German Core Ambassador** (represents Eurozone creditor orthodoxy and industrial auto supply chains).
    3. **Chinese Ambassador** (focused on trade tariffs, port/infrastructure investment, and EV/battery factory subsidies).
    4. **Moroccan / North African & LatAm Diplomatic Envoy** (focused on gas pipelines, agricultural trade competition, and migration cooperation).
  - **Constitutional Court President & Civil Society Movements:** Judicial guardrails alongside leaders of the Retirees' Movement (*Marea Pensionista*) and Youth Housing Unions (*Sindicato de Inquilinos*).

### 4.2 Nuanced Stakeholder Outreach & Persistent Memory
Agents possess persistent memory and long-term accountability; if the player promises a minister or faction boss support during a year-one budget negotiation and betrays them two years later, the agent remembers and retaliates politically.

- **Spectrum of Correspondence (Beyond Ultimatums):** Dormant stakeholders do not communicate solely through crisis ultimatums. Each month, the DMaster generates organic outreach filtered by the Chief of Staff:
  - **Inquiries & Clarifications:** Ambassadors or CEOs asking how an upcoming bill will affect industrial energy tariffs or trade.
  - **Early Anxieties & Fears:** Unions or civil society groups expressing concern over rising Food/Rent CPI or youth unemployment trends.
  - **Strategic Partnership Pitches:** Flagship CEOs or the EU Commission offering co-investment or political backing in exchange for regulatory speed or tax deductions.
- **Player Response Options:** The player can send a quick delegated reply via the Chief of Staff, ignore the message (risking gradual erosion of trust), or schedule as many face-to-face meetings on the monthly calendar as they wish to negotiate directly.

### 4.3 The Annual Political & Constitutional Rhythm
Each year of the 48-month term follows Spain’s authentic constitutional and socioeconomic calendar:

1. **Q1 (Months 1–3, 13–15, etc.) – The Legislative Window:** Post-budget political breathing room; optimal window to introduce structural bills or negotiate tripartite pacts with unions and employers.
2. **Q2–Q3 (Months 5–8, etc.) – Summer Tourism, Drought & Labor Season:** Seasonal surge in Sector 6 (Tourism) and temporary hiring alongside peak drought risk ($\Omega_t^{clim}$) impacting food and hydro-energy prices.
3. **Q4 (Months 9–12, 21–24, etc.) – The *Presupuestos Generales del Estado* (PGE) Budget War:**
   - Every October–December, the government must draft and pass the **Annual State Budget (PGE)**.
   - **Constitutional Prorogation (*Prórroga Presupuestaria*):** If the player refuses to compromise with internal party barons or parliamentary allies and the budget fails (or is not submitted by December), the previous year's baseline spending and tax brackets **automatically roll over**. Under a rolled-over budget, the player cannot launch new public investment programs or alter baseline tax brackets without issuing emergency decrees.
4. **Ordinary Laws vs. *Real Decreto-Ley* (Emergency Decrees):**
   - **Ordinary Legislation (*Proyecto de Ley*):** Takes 3–4 months to pass through Congress, allowing faction amendments and stakeholder lobbying, but carries high institutional legitimacy and zero constitutional challenge risk.
   - **Emergency Decree (*Real Decreto-Ley*):** Takes effect **immediately (1 month)**, bypassing committee amendments. However, Spain’s Constitution restricts decrees to situations of *"extraordinary and urgent necessity."* Overusing decrees to bypass party barons or regulate structural rights triggers **Constitutional Court injunctions** 6–9 months later, retroactively annulling the law, shattering $\text{Credibility}_t$, and humiliating the government.

### 4.4 Parliamentary Sub-Agent & Spanish-Style Party Discipline
The player governs with a **Parliamentary Majority featuring intense intra-party and territorial competition**, managed by a dedicated **Parliamentary Sub-Agent**:

- **Strict Voting Discipline (*Disciplina de Voto*):** Modeled on Spain’s *Congreso de los Diputados*, open floor rebellions by individual MPs are rare during normal votes. Instead, intra-party competition manifests *before* and *after* the vote:
  - **Pre-Vote Extortion & Bureaucratic Friction:** Disgruntled party factions demand amendments during bill drafting or use their controlled ministries and regional governments to slow-walk implementation ($\eta_{reg,t}$ drops) and increase administrative leakage.
  - **Strategic Backroom Leaks:** If the player forces a rival party wing to vote *Yes* on a bill they despise, the faction complies on the floor of Congress—but leaks damaging cabinet transcripts to the press within 30 days to sabotage the player's public standing.
  - **The Constructive Vote of No Confidence (*Moción de Censura Constructiva*) & Snap Elections:** If all three party wings fall below critical satisfaction thresholds simultaneously during a major scandal or sovereign spread crisis, rival barons can collude with the opposition to table a *Moción de Censura Constructiva* (proposing a replacement Prime Minister). Conversely, the player holds the constitutional prerogative to dissolve Cortes and call a **Snap Election (*Adelanto Electoral*)** at any moment to capitalize on a temporary polling peak or break a parliamentary deadlock.
- **Autonomous Minor Bills (Background Governance):** To ensure the government feels alive without forcing micromanagement of minor decrees, the Parliamentary Sub-Agent automatically processes 1–2 minor ministerial regulations per month. The player can let them run on autopilot via the Chief of Staff or intervene at any time.
- **Automated *Sesión de Control* (With Optional Live Floor Debate):** Routine parliamentary question sessions run automatically with press highlights. Whenever desired, the player can **attend the *Sesión de Control* personally** to debate the Opposition Leader live on the floor of Congress, putting their rhetorical skill on the line to rally party morale and shift polling.
- **Vote Visualization:** Major legislative votes are presented to the player via a visual **Parliamentary Hemicycle Breakdown** (Ayes, Nays, Abstentions) alongside floor debate excerpts.

### 4.5 The Media Ecosystem, Public Rhetoric & The Leak Engine
Gameplay thrives on the tension between what the player says on television and what is negotiated behind closed doors.

- **4 Distinct Media Outlets:**
  1. **The Financial & Market Daily:** Focused on sovereign bond spreads (*Prima de Riesgo*), fiscal deficits, corporate taxes, and ECB credibility; directly influences Hard Layer market expectations ($\mathbb{E}_t$).
  2. **The Establishment Center-Left Daily:** Focused on public services, education/healthcare funding, labor rights, gender/generational equity, and institutional norms.
  3. **The Conservative / Business Daily:** Focused on tax burdens, property rights, territorial concessions, government leaks, and aggressive investigative reporting.
  4. **The Populist Broadcast & Social Feed:** Amplifies street-level anger over Food/Energy/Rent inflation ($\pi_{c,t}$), youth precarity, and pensioner protests.
- **Public Speaking & Media Appearances:**
  - **Interview Invitations:** Media outlets periodically invite the player for 1-on-1 interviews. Friendly outlets allow easy narrative framing; hostile outlets carry high risk of public stumbles but high reward for credibility.
  - **Official Executive Statements:** Unilateral press releases used to calm bond markets, signal policy intentions, or respond to crises.
- **The Leak Mechanic:** When the player makes cynical backroom compromises (e.g., promising voters to protect social spending while quietly assuring Brussels or bank chairmen of austerity), the DMaster calculates a monthly **Leak Risk** based on the `leak_propensity` and ideological alienation of every actor in the room. When leaks occur, investigative headlines drop, destroying stakeholder `trust_score` and triggering market and voter backlash.

### 4.6 Disaggregated Polling (*Barómetro CIS*) & The Monthly Executive Loop
- **Disaggregated Public Approval:** Alongside headline **General Election Voting Intention ($\%$ by Party)**, public approval is tracked individually across each of the **Hard Layer Demographic Cohorts** (Youth/Precariat, Prime Working Class, High-Skill/Managers, Capitalists/Rentiers, and Retirees) plus a **Business Confidence Index**, allowing the player to see exactly which social groups are fracturing from their electoral coalition.
- **The Chief of Staff Monthly Briefing Flow:** At the start of each monthly tick ($t$), the Chief of Staff sub-agent presents a unified executive dossier:
  1. **Macro & Micro Flash Report:** Key alerts, technical ministry memos, and anomalies from the Hard Layer dashboard (e.g., sectoral CPI spikes, *Hucha de las Pensiones* drawdown, Sovereign Spread movements).
  2. **Press & Parliamentary Digest:** Top headlines across the 4 media outlets, results of the *Sesión de Control*, and the status of background minor bills.
  3. **Stakeholder Correspondence Inbox:** Incoming questions, fears, partnership offers, and warnings from dormant domestic and international stakeholders.
  4. **Open-Ended Monthly Calendar:** A recommended schedule of stakeholder meetings, cabinet sessions, audits, and media/congressional appearances, which the player can freely expand, customize, or delegate before advancing the month.

---

## 5. The "DMaster" Layer: Unified Prefix-Cached MoE & Clamped Bridge

### 5.1 Architectural Philosophy: Single-Backbone Extrinsic MoE
Rather than loading 75 separate local LLM weights (which would cause severe VRAM swapping bottlenecks) or relying on a monolithic, unfocused prompt, the DMaster is architected as a **Single-Backbone Extrinsic Mixture-of-Experts (MoE)**. It runs on a **single fast, high-intelligence LLM backbone** utilizing **frozen System-Prefix Caching** and **75+ versioned, narrow-context Micro-Agent Prompts & Strict JSON Schemas**, governed by a lightweight deterministic/embedding **Semantic Gating Router**.

Every political, rhetorical, or legislative action is routed only to the top-$K$ micro-agent schemas whose domains are triggered.

### 5.2 Eliminating the "Tick Tax": The 3 Batch Proxy Engines
To keep monthly transitions fast and ultra-token-efficient, **95% of micro-agent schemas remain dormant during a standard monthly transition ($t \rightarrow t+1$)**. Routine progression is resolved by **Three Batch Proxy Calls**:

1. **`Proxy_World_Pulse` (The Dormant Stakeholder Ventriloquist):** Ingests the monthly Hard Layer mathematical deltas alongside the compact state table of all 25+ stakeholders. In a single structured JSON pass, it updates background `ideological_satisfaction` ledgers, selects the 3–5 most agitated or opportunistic actors, and drafts the **Stakeholder Correspondence Inbox** (inquiries, early anxieties, and strategic partnership pitches).
2. **`Proxy_Routine_Polity` (The Background State & Press Synthesizer):** In a single pass, generates 1–2 autonomous minor ministerial regulations, summarizes the routine *Sesión de Control*, drafts the baseline monthly headlines across the 4 ideological media outlets, and injects **Diegetic Diagnostic Clues** when active laws are experiencing friction.
3. **`Proxy_Collective_Psyche` (The Expectations & Polling Sweeper):** Evaluates the gap between headline macro indicators, **Cohort-Specific CPI ($\pi_{c,t}$)**, unemployment, and media framing to update the disaggregated *Barómetro CIS* polling and output clamped shifts in forward-looking expectations ($\mathbb{E}_t$).

### 5.3 The Sparse Gating Network & The 8 Specialized MoE Swarms
When the player takes an active executive action—drafting a natural-language bill, issuing a *Real Decreto-Ley*, negotiating behind closed doors, or giving a live interview—or when a macroeconomic indicator breaches a critical threshold, the **Master Gating Router** wakes up only **3 to 6 relevant micro-agent schemas**.

To prevent *Tragic Realism* from degenerating into "compulsory misery" where every reform automatically backfires, the MoE operates on **Symmetric Dialectical Activation**: friction, sabotage, and loopholes activate when the player rushes sloppy laws, starves public administration ($\Xi_t$), or alienates key actors; conversely, **Synergy and Competence Agents** activate when the player sequences reforms well, builds genuine coalitions, and funds state capacity.

| MoE Swarm Cluster | Core Orchestration Role | Representative Specialized Micro-Agents |
| :--- | :--- | :--- |
| **1. The "Cobra Effect" & Arbitrage Swarm** *(12 Sub-Agents)* | Models how self-interested actors obey the letter of a law while subverting its spirit via loopholes and evasion. | `Agent_Cobra_Subsidy_Capture` (diverts poorly audited grants into Cohort 5 dividends); `Agent_Cobra_Supply_Freeze` (shifts price-capped housing into Sector 6 tourist lets); `Agent_Shadow_Hustler` (expands *Economía Sumergida* when tax wedges $\tau_L$ exceed productivity); `Agent_Contract_Looper` (substitutes *Temporales* for *Indefinidos*). |
| **2. The Synergy, Pact & Competence Swarm** *(10 Sub-Agents)* | Rewards skilled statecraft, coherent drafting, institutional trust, and well-sequenced structural reforms. | `Agent_Tripartite_Pact` (unlocks wage-price moderation and suppresses strikes when Unions and CEOE co-sign reforms); `Agent_Trust_Dividend` (hardens $\text{Credibility}_t$ when private promises are kept over 12+ months, buffering bond spreads); `Agent_State_Capacity_Multiplier` (narrows implementation lags and boosts tax yield when Sector 7 $\Xi_t$ is well-funded). |
| **3. The Temporal Clash & "J-Curve" Swarm** *(8 Sub-Agents)* | Enforces the structural tension between the 48-month electoral cycle and multi-year economic lags. | `Agent_Pain_Frontloader` (triggers transitional disruption in months 1–6 before year-3 $A_{j,t}$ or $H_t$ gains arrive); `Agent_Sugar_High_Decay` (grants short-term approval for populist spending before stoking sectoral CPI); `Agent_Lag_Architect` (assigns standardized distributed lag profiles); `Agent_Fiscal_Cliff_Architect` (builds hidden cliffs under temporary energy/VAT subsidies). |
| **4. The Weberian Bureaucracy & Territorial Swarm** *(10 Sub-Agents)* | Models the state apparatus as an autonomous organism with bandwidth limits, inertia, and regional friction. | `Agent_Ministerial_SlowWalk` (simulates passive-aggressive delay and leakage when a hostile minister's faction oversees a bill); `Agent_Autonomous_Community_Friction` (modulates $\eta_{reg,t}$ when regional barons dilute or block central welfare/housing laws); `Agent_Inspection_Bottleneck` (evaluates regulatory enforcement against Sector 7 capacity $\Xi_t$). |
| **5. The Machiavelian Intra-Party & Congress Swarm** *(10 Sub-Agents)* | Governs Spanish-style *Disciplina de Voto*, pre-vote faction extortion, and internal party survival. | `Agent_Baron_Technocrat`, `Agent_Baron_OldGuard`, & `Agent_Baron_Regional` (demand pre-vote amendments when red lines are crossed); `Agent_Backstab_Leaker` (complies on the Congress floor, then leaks damaging cabinet transcripts); `Agent_Cabinet_Crisis` (manages fallout from a *Crisis de Gobierno* reshuffle). |
| **6. The Corporatist, Oligarch & Street Power Swarm** *(12 Sub-Agents)* | Orchestrates extra-parliamentary veto players across boardrooms, labor syndicates, and street movements. | `Agent_Oligarch_Retaliation` (simulates IBEX-35 banking/energy titans freezing capital formation $K_{j,t}$ or weaponizing media when taxed); `Agent_Union_Dualism` (pits Mainstream Indefinido unions against Precariat/Youth unions); `Agent_Street_Escalation` (triggers *Marea Pensionista* or Youth Housing strikes when $\pi_{c,t}$ spikes). |
| **7. The Eurozone, Vigilante & Geopolitical Swarm** *(10 Sub-Agents)* | Enforces the external constraints of currency-union membership, sovereign debt markets, and diplomacy. | `Agent_Bond_Vigilante` (punishes unfunded deficits by nudging `Spread_t` and $\mathbb{E}_t[\text{Deficit}_{t+12}]$); `Agent_ECB_Council` (sets $i_t^{ECB}$ strictly on Eurozone aggregates $\pi_t^{EZ}, Y_t^{EZ}$); `Agent_Brussels_Rulebook` (evaluates SGP deficit rules and unlocks EU funds); `Agent_Geopolitical_Squeeze` (manages US, German, Chinese, and North African envoy pressures). |
| **8. The Narrative Warfare, Constitutional & Pacing Swarm** *(10 Sub-Agents)* | Polices public vs. private hypocrisy, judicial boundaries, and narrative focus across the presidency. | `Agent_Hypocrisy_Inquisitor` (cross-checks TV interviews against private meeting logs to trigger investigative leaks); `Agent_Constitutional_Guardrail` (evaluates *Reales Decretos-Leyes* against statutory limits, queuing delayed Court injunctions); `Agent_Dramaturg` (groups systemic tensions into cohesive political episodes); `Agent_Legacy_Historian` (judges the final 48-month structural paradigm). |

### 5.4 The Clamped Deterministic Translation Bridge (Anti-Explosion Guardrail)
To guarantee that LLM hallucinations or stacked policies can never break the Hard Layer's differential equations, **micro-agents are strictly forbidden from outputting raw floating-point numbers or arbitrary multipliers**.

Instead, every micro-agent outputs a validated JSON payload containing **Discrete Enum Tiers** and **Standardized Lag Curve Archetypes**, which a deterministic Hard Layer C#/Python lookup table translates into mathematically safe, bounded deltas:

- **Target Variable (`target_variable`):** `SECTOR_5_RENT_INFLATION`, `SECTOR_5_TO_6_TOURIST_DIVERSION`, `REGIONAL_EXECUTION_MULTIPLIER`, etc.
- **Clamped Impact Tier (`impact_tier`):** `SEVERE_DECREASE`, `MODERATE_DECREASE`, `MINOR_DECREASE`, `NEUTRAL`, `MINOR_INCREASE`, `MODERATE_INCREASE`, `HIGH_INCREASE`.
- **Lag Curve Archetype (`lag_archetype`):** `IMMEDIATE_DECAY_12M`, `RAMP_UP_3_TO_9M`, `J_CURVE_24M`, `PERSISTENT`.
- **Diegetic Diagnostic Clue (`diegetic_diagnostic_clue`):** Structured string routed to `TECHNICAL_MINISTRY_MEMO`, `INVESTIGATIVE_PRESS`, or `MINISTERIAL_AUDIT` (e.g., *"Land Registry data shows a 14% drop in long-term lease renewals in Madrid and Barcelona, accompanied by a surge in seasonal tourist license applications"*).

### 5.5 The "Fog of Statecraft" & Diegetic Diagnostic Telegraphing
The player never sees an immersion-breaking "Law Efficiency: $42\%$" progress bar or a deterministic countdown timer. However, to prevent **"Black Box Frustration"** (where the player thinks the game is bugged when a policy backfires), every time a Friction, Cobra Effect, or Bureaucratic Slow-Walk agent activates, it is **mandated to emit a Diegetic Diagnostic Clue** across one of three in-world channels within 1–2 ticks:

1. **Technical Ministry Sub-Secretariat Memos:** Dry statistical anomalies flagged in the Chief of Staff's Macro Flash Report (e.g., *"Tax Agency (AEAT) warns VAT collection in Sector 6 is diverging from reported retail volume—indicating rising shadow cash transactions"*).
2. **Investigative Press Headlines:** Leaks or field reporting in the 4 newspapers exposing loopholes or regional boycotts.
3. **Stakeholder Interrogation & Ministerial Audits:** Union bosses, CEOs, or Ministers explicitly pointing out the bottleneck when interrogated face-to-face or when the player orders a deep-dive **Ministerial Audit**.

---

---

## 6. Executive Workflow & Implemented Production Architecture

### 6.1 The Four Integrated User Interfaces
The simulation runs completely offline, fast, and self-contained with no external cloud or CDN dependencies:

1. **Executive Decision Room & Legislative Desk (/):**
   - **Executive Briefing & Diegetic Alerts:** Displays prioritized alerts, macro flash summaries, stakeholder correspondence, and ministry warnings.
   - **Live 350-Seat Hemicycle:** Renders real-time party bloc vote projections (Ayes, Nays, Abstentions) for bills on the floor.
   - **Bill Cabinet & Decree Authority:** Enact ordinary 3-month legislative bills or emergency *Reales Decretos-Leyes* subject to Constitutional Court urgency reviews.
   - **Stakeholder Outreach & Meeting Room:** Schedule high-stakes face-to-face meetings with any of the 25 stakeholders, negotiate amendments, whip party discipline, make formal promises, and manage correspondence.
   - **Press & Narrative Feed:** Tracks real-time headlines across the 4 ideological outlets (Financial, Establishment Center-Left, Conservative/Business, Populist/Social).
   - **Election & Legacy Terminal:** Resolves Month-48 general elections endogenously and delivers multi-dimensional historical legacy ratings across fiscal solvency, social cohesion, and structural productivity.

2. **Annual PGE Budget & Indexation Desk (/ & /api/budget/*):**
   - Complete 9-programme expenditure allocations and 8-tier tax schedule levers.
   - Dynamic 3-year baseline multi-year projections under actual macro forecasts.
   - Constitutional prorogation fallback locking real spending in the event of parliamentary gridlock.
   - Automatic expenditure indexation formula editor linking programme pressure to population, cohorts, GDP, and cost premia.

3. **Macroeconomic & Demographic Laboratory (/):**
   - Disaggregated 7-sector input-output supply and capacity tracking.
   - 6-cohort disposable income, debt service, and cohort-specific CPI differentials.
   - Dynamic 3-tier labor market (Permanent, Temporary, Shadow) and NAIRU hysteresis.
   - Sovereign debt maturity profiles (*Letras* vs. *Bonos*), Treasury cash liquidity ($), and spread crisis mechanics.
   - Banking credit supply, NPL write-offs, and capital adequacy ratio ($).

4. **Audited Data Explorer & Charting Suite (/explorer & /api/data/*):**
   - Comprehensive **514-series audited registry** spanning Macro, Sectors, Households, Fiscal, Stakeholders, Banking, Distribution, Real Economy, Politics, and World.
   - Fast full-text search, domain filters, cohort/sector/bloc/stakeholder selectors, and quick-load presets.
   - Mathematical transformations: Raw Level, Monthly Delta, YoY Delta, YoY Percent Change, and Indexed Base-100 (=0$).
   - Synchronized SVG time-series charts, descriptive statistics (Mean, Min, Max, Volatility, Final Value), tabular view, and CSV export.
   - Fully local **MathJax 3.2** (/static/vendor/mathjax/tex-svg-full.js) for deterministic LaTeX mathematical equation rendering.

---

## 7. Implementation Status, Verification Audit & Phasing Roadmap

### 7.1 Verified Implementation Matrix

| Architecture Component | Target Specification | Current Implementation Status | Automated Verification Coverage |
| :--- | :--- | :--- | :--- |
| **Headless Macro Engine** | Section 3.1–3.7 (7 sectors, 6 cohorts, Leontief IO, SFC accounting) | **Complete & Invariant** (src/hard_layer/engine.py, state.py) | 	est_01 to 	est_08 in 	est_phase1_hard_layer.py (<500ms runtime for 48m, closed balance sheets). |
| **Clamped Bridge Guardrail** | Section 5.4 (Discrete enums, standard lag curves, anti-explosion) | **Complete & Invariant** (src/hard_layer/clamped_bridge.py) | Tests in Phase 1 and Phase 3; verifies bounds, revoking annulled decree schedules. |
| **Annual State Budget (PGE)** | Section 3.6, 4.3 (Prorogation, 9 programmes, 8 taxes, 3yr multi-year projection) | **Complete & Invariant** (src/hard_layer/budget.py) | 	est_phase2_accounting_and_budget.py (all tests pass). |
| **Automatic Indexation Rules** | Section 3.6 (PGE programme indexation by demographic/wage/inflation rules) | **Complete & Invariant** (src/hard_layer/budget.py) | 	est_phase4_data_and_fiscal_depth.py (indexation endpoints and calculations). |
| **Banking & Credit Crunch** | Section 3.7.5.C (NPLs, CAR, doom loop, corporate & mortgage credit spread) | **Complete & Invariant** (src/hard_layer/state.py, engine.py) | Covered in Phase 4 unit tests and Data Explorer catalog. |
| **Income & Wealth Inequality** | Section 3.2, 3.7.5.B (Disposable income Gini, Palma ratio, poverty, housing stress) | **Complete & Invariant** (src/hard_layer/state.py, engine.py) | Verified across Phase 4 distribution series. |
| **Stakeholder Directory** | Section 4.1 (25 stakeholders: Ministers, Barons, CEOs, Unions, Ambassadors) | **Complete & Invariant** (src/soft_layer/catalog.py, state.py) | 	est_initial_roster_and_parliament_are_complete in Phase 3. |
| **Parliament & Party Whips** | Section 4.4 (350 seats across 5 blocs, whip capital, floor voting) | **Complete & Invariant** (src/soft_layer/engine.py, catalog.py) | Bill voting and whip mechanics verified in Phase 3. |
| **Legislation & Decrees** | Section 4.3 (3-month ordinary bill path vs. 1-month decree with legal review) | **Complete & Invariant** (src/soft_layer/engine.py, catalog.py) | Ordinary passage and decree annulment verified in Phase 3. |
| **Media, Leaks & Polling** | Section 4.5, 4.6 (4 outlets, leak risks, CIS cohort voting intentions) | **Complete & Invariant** (src/soft_layer/engine.py) | Verified in Phase 3 and campaign execution. |
| **Campaign Orchestration** | Section 2, 4.3 (Monthly sequence: Institutions -> Economy -> Society -> Election) | **Complete & Invariant** (src/game/campaign.py) | 48-month end-to-end campaign tests in Phase 3. |
| **Data Explorer & MathJax** | Auditability & Transparency (514 series, transforms, CSV export, offline MathJax) | **Complete & Invariant** (src/web/data_catalog.py, explorer.html) | 	est_phase4_data_and_fiscal_depth.py (all 514 series resolve deterministically). |
| **Web API & Dashboard** | Section 6.1 (FastAPI backend + responsive vanilla HTML/JS/SVG frontend) | **Complete & Invariant** (src/web/app.py, index.html) | Full test suite: 49 unit tests pass in 4.6s. |

### 7.2 Phasing Evolution

- **Phase 1 (Complete):** Hard Layer SFC Macroeconomic Sandbox & Clamped Translation Bridge. High performance (<0.5s for 4-year cycle) with zero exploding equilibria.
- **Phase 2 (Complete):** Accounting Invariants Closure, PGE Budget Cycle, 3-Year Baseline Projections, and Constitutional Prorogation.
- **Phase 3 (Complete):** Deterministic Soft Layer Vertical Slice: 25 stakeholders, 350-seat parliament, 7 catalog bills, emergency decrees, Constitutional Court reviews, meetings, promises, press feeds, 48-month election, and legacy evaluation.
- **Phase 4 (Complete):** Data Explorer & Fiscal Depth: 514 audited time-series registry, offline MathJax 3.2 rendering, automatic budget indexation engine, credit/banking balance sheet dynamics, and distributional inequality measures (Gini, Palma, poverty gap).
- **Next Phase (Phase 5 Roadmap - Generative LLM Integration):**
  - Connect external high-intelligence LLM backbones via prefix-cached APIs to dynamically generate natural-language dialogue during stakeholder meetings.
  - LLM-assisted drafting of custom parliamentary bills and emergency decrees parsed into ClampedPolicyPayload instances.
  - Generative press columnist editorials reflecting dynamic party positioning and leak events.
