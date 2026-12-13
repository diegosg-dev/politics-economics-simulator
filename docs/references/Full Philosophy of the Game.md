## Vision & Game Philosophy Document: _The Constrained Executive_

### 1. The Core Problem: The Illusion of the "Tycoon God"

I have always wanted to develop a truly immersive political and economic simulation game. While titles like _Cities: Skylines_ and _Tropico 6_ have compelling features, they ultimately feel like shallow tycoon games rather than genuine simulations of statecraft.

In _Cities: Skylines_, the simulation shines in traffic and urban layouts, but economic policy is reduced to a repetitive waiting game: you slide a tax bar up, agents mechanically adjust, and you wait for your treasury to fill so you can keep building. _Tropico 6_ introduces historical eras, social factions, and closer control over production, yet it operates like a satirical planned economy.

In both cases, the player acts as an unseen, omnipotent god whose clicks immediately become reality. They fail to capture the true nature of political economy because they lack **institutional friction, market expectations, and closed-loop macroeconomic consequences**.

### 2. The Philosophical Shift: Tragic Realism and Constrained Power

This project rejects the utopian determinism of city builders and the cartoon satire of dictator games in favor of **Tragic Realism**. The player does not directly control the economy; the player controls _levers of persuasion, regulation, and fiscal allocation_ in an attempt to steer an autonomous, often rebellious macroeconomic beast.

- **The Constrained Executive:** Immersion comes from feeling the gap between signing a bill in the cabinet room and watching the real world resist, adapt, or overreact to it. Good intentions can trigger economic ruin, while cynical backroom compromises with party whips or corporate oligarchs are sometimes the only way to pass a vital welfare reform.
    
- **The Clash of Time Horizons:** The central dramatic tension of the game is that **the economic cycle and the electoral cycle do not align**. Structural reforms (such as pension overhauls or supply-side labor deregulation) inflict immediate political pain for economic gains five years away, whereas elections happen every four years. The player is constantly forced to weigh good long-term economics against short-term political survival.
    
- **Political Capital as a Depleting Resource:** Even with a parliamentary majority, a leader cannot pass ten radical reforms in ten months. Every controversial bill burns goodwill, exhausts party discipline, and unites the opposition, forcing the player to choose one or two defining battles per term.
    
- **Victory as Historical Legacy:** There is no "high score" or infinite city growth. Every presidency eventually ends—through term limits, electoral defeat, or constitutional crisis. The objective is **Historical Legacy**: how history judges your era and the structural paradigm you leave behind (e.g., did you crush stagflation at the cost of generational inequality, or build a welfare state that triggered a sovereign debt spiral?).
    

### 3. The Hybrid Engine: Generative Agents Meet Hard Economics

Inspired by Stanford’s _Smallville_ generative agent paper—and the massive leaps in LLM intelligence and efficiency—this game simulates the human, institutional side of politics through natural conversation, while anchoring the world in a rigorous, deterministic mathematical economy.

#### A. The Economic Foundation: "No Free Lunches"

Before politics happens, the economic layer must operate as a closed, coherent system where every policy carries an opportunity cost and a general equilibrium reaction:

- **Closed-Loop Consequences:** Printing money taxes savers through inflation; taxing corporations slows capital formation; cutting spending depresses aggregate demand; borrowing crowds out private investment and raises sovereign bond spreads.
    
- **The Lucas Critique & Market Expectations:** Economic agents do not just react mechanically to today's numbers—they react to _what they anticipate you will do next_. Announcing an unfunded tax cut doesn't automatically boom the economy if bond markets and firms anticipate future inflation or debt default. Credibility is an invisible currency.
    
- **Distributional Conflict Over Aggregates:** A 3% GDP growth rate is politically meaningless if the bottom 60% of households suffer a real wage drop. Policies create distinct winners and losers across classes, generations, and sectors (e.g., export conglomerates welcoming wage restraint and a weak currency, while labor syndicates strike over purchasing power).
    
- **The Budget as a Moral & Political Document:** Balancing the budget is not an abstract math puzzle; it is a zero-sum war between social groups. Every euro allocated to pension indexation is a euro denied to youth hiring subsidies or infrastructure.
    

#### B. The Political & Institutional Layer: Friction, Rivals, and Duplicity

Built on top of the mathematical economy is a conversational, agent-driven political world populated by cabinet ministers, party leaders, senators, union bosses, CEOs, and central bankers.

- **Memory & Long-Term Accountability:** Agents possess an efficient, persistent memory system. If you promise a cabinet member support for their state gubernatorial run during a year-one budget negotiation, they will remember that debt two years later—and retaliate politically if you betray them.
    
- **The Central Bank as an Institutional Foil:** Rather than treating interest rates as a simple player slider, the Central Banker is an autonomous institutional rival. If the player passes an aggressive populist spending bill before an election, an independent Central Bank will hike interest rates to combat inflation, neutralizing the fiscal stimulus and creating mortgage pain for voters.
    
- **Public Rhetoric vs. Backroom Reality:** Gameplay thrives on the tension between what you say on television and what you negotiate behind closed doors. Promising voters you will protect social spending while quietly assuring creditors of fiscal austerity creates high-stakes political drama when leaks occur.
    
- **Bureaucratic Inertia & Principal-Agent Failure:** Signing a bill does not equal instant execution. Between the President's desk and the street lies a bureaucracy subject to implementation lags, administrative leakage, and ministerial spin. Even the data on your dashboard is subject to statistical lags, revisions, and ideological framing by the advisors presenting it.
    

### 4. The Law, The Constitution, and the "DMaster"

To ensure the game simulates a constitutional democracy rather than a totalitarian sandbox (unless the player actively tries—and pays the severe institutional price—to subvert it), **the law acts as institutional friction**.

- **Standardized Constitutional Guardrails:** For the Beta version, the legal framework is anchored in a real-world constitutional order (such as the US or Spanish constitution). Supported by web search and statutory reference, agents and courts evaluate whether executive decrees or bills violate constitutional boundaries, triggering judicial intervention or parliamentary checks when the player overreaches.
    
- **Unintended Consequences & Regulatory Arbitrage:** Because laws are drafted and debated in natural language, self-interested actors react to the _letter_ of your law while subverting its _spirit_. If a bill decrease taxes on labor hiring or caps executive pay with poorly written clauses, corporations and unions will exploit loopholes, shifting to temporary contracts or alternative compensation.
    
- **The LLM Orchestrator ("DMaster"):** Acting as an omniscient Game Master, the DMaster bridges the conversational politics and the deterministic equations. It translates agreed-upon legislation into mathematical parameter shifts in the economy, introduces controlled randomness, and—crucially—**makes crises endogenous**. Yesterday’s policy fixes become tomorrow’s crises: keeping interest rates artificially low breeds a housing bubble; subsidizing energy to mask inflation breeds a fiscal cliff.
    

### 5. Core Beta Functionalities & Scope

To keep the Beta version fast, inexpensive to run, and deeply playable, the experience centers on a streamlined executive workflow:

- **Comprehensive Data Dashboard:** Track evolving macroeconomic variables (GDP, unemployment, inflation, sovereign yields, budget balances, and approval ratings) alongside a live news feed that reflects public and market sentiment.
    
- **Calendar & Stakeholder Meetings:** Schedule and attend high-stakes meetings with union syndicates, CEOs, senators, coalition partners, and central bankers to negotiate red lines and build coalitions.
    
- **Policy & Legislative Drafting:** Adjust core fiscal levers (tax wedges, unemployment benefits, pensions, budget allocations) and draft legislation that the DMaster parses, checks against constitutional law, and feeds directly into the deterministic economic engine.