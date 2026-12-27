"""
Generates a 120-course synthetic Computer Science dataset across 12 specializations
and 15 benchmark queries with expert relevance judgments for IR evaluation.
Run once or via DatasetManager to populate data/courses.json, data/courses.csv,
and data/relevance_judgments.json.
"""

import csv
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# 12 specializations, 10 carefully authored courses per specialization = 120 courses
COURSE_SPECS = [
    # 1. Artificial Intelligence (10)
    (
        "CS-AI-101", "Foundations of Artificial Intelligence and Search",
        "Explore intelligent agents, uninformed and heuristic search algorithms, A-star pathfinding, constraint satisfaction problems, and adversarial game-playing using minimax and alpha-beta pruning.",
        "Artificial Intelligence", "Heuristic Search & Planning",
        ["Intelligent Agents", "A* Search", "Constraint Satisfaction", "Minimax", "Alpha-Beta Pruning"],
        ["Python", "Search Algorithms", "Game Trees", "Heuristics", "Problem Formulation"],
        "Beginner", "OpenCS Institute", "6 weeks", 6, "Free", 0, "2026-09-10", True, 4.8, 18420
    ),
    (
        "CS-AI-102", "Knowledge Representation, Logic, and Automated Reasoning",
        "Study propositional and first-order predicate logic, resolution theorem proving, semantic networks, ontologies, and probabilistic reasoning with Bayesian networks.",
        "Artificial Intelligence", "Symbolic AI & Logic",
        ["First-Order Logic", "SAT Solvers", "Bayesian Networks", "Ontologies", "Automated Reasoning"],
        ["Prolog", "Logic Programming", "Inference Engines", "Knowledge Graphs", "Bayes Theorem"],
        "Intermediate", "Nordic Tech University", "8 weeks", 8, "Free", 0, "2026-09-18", False, 4.6, 9320
    ),
    (
        "CS-AI-103", "Natural Language Processing and Transformer Architectures",
        "Understand computational linguistics from n-gram language models and word embeddings to attention mechanisms, BERT, GPT, and sequence-to-sequence translation.",
        "Artificial Intelligence", "Natural Language Processing",
        ["Tokenization", "Word Embeddings", "Self-Attention", "Transformers", "Text Classification"],
        ["Python", "PyTorch", "Hugging Face", "NLP Pipelines", "Sequence Modeling"],
        "Intermediate", "Pacific Computing Lab", "10 weeks", 10, "Paid", 79, "2026-10-25", True, 4.9, 24100
    ),
    (
        "CS-AI-104", "Computer Vision and Visual Recognition Systems",
        "Build image analysis systems covering convolutional neural networks, object detection with YOLO, semantic segmentation, optical flow, and 3D scene reconstruction.",
        "Artificial Intelligence", "Computer Vision",
        ["Image Filtering", "Convolutional Networks", "Object Detection", "Image Segmentation", "Feature Extraction"],
        ["OpenCV", "PyTorch", "CNN Architectures", "Python", "Linear Algebra"],
        "Intermediate", "OpenCS Institute", "8 weeks", 8, "Paid", 59, "2026-08-14", False, 4.7, 15200
    ),
    (
        "CS-AI-105", "Reinforcement Learning and Markov Decision Processes",
        "Master sequential decision making under uncertainty using dynamic programming, Monte Carlo estimation, Q-learning, SARSA, policy gradients, and deep actor-critic agents.",
        "Artificial Intelligence", "Reinforcement Learning",
        ["Markov Decision Processes", "Bellman Equations", "Q-Learning", "Policy Gradients", "Exploration Strategies"],
        ["Python", "Gymnasium", "Deep RL", "Stochastic Optimization", "PyTorch"],
        "Advanced", "Berkeley Synthetic OpenLab", "10 weeks", 10, "Free", 0, "2026-11-02", True, 4.9, 13750
    ),
    (
        "CS-AI-106", "Information Retrieval and Web Search Engines",
        "Design modern search engines from inverted index construction, stemming, and TF-IDF ranking to vector space cosine similarity, PageRank, and retrieval evaluation metrics.",
        "Artificial Intelligence", "Information Retrieval",
        ["Inverted Index", "TF-IDF", "Cosine Similarity", "Query Processing", "Mean Average Precision"],
        ["Python", "Text Mining", "Ranking Algorithms", "Search Architecture", "Evaluation Metrics"],
        "Intermediate", "MITx Synthetic Archive", "8 weeks", 8, "Free", 0, "2026-11-12", True, 4.9, 11890
    ),
    (
        "CS-AI-107", "Autonomous Robotics Planning and Localization",
        "Implement robot kinematics, Kalman filters, particle filters, SLAM simultaneous localization and mapping, and motion planning with RRTs.",
        "Artificial Intelligence", "Robotics & Autonomy",
        ["Kalman Filters", "SLAM", "Motion Planning", "Kinematics", "Sensor Fusion"],
        ["ROS2", "C++", "Python", "Probabilistic Robotics", "Control Theory"],
        "Advanced", "Nordic Tech University", "12 weeks", 12, "Paid", 99, "2026-07-22", False, 4.7, 6840
    ),
    (
        "CS-AI-108", "Multi-Agent Systems and Algorithmic Game Theory",
        "Analyze strategic interaction among autonomous software agents, Nash equilibria, auction design, coalition formation, and cooperative multi-agent reinforcement learning.",
        "Artificial Intelligence", "Multi-Agent Systems",
        ["Nash Equilibrium", "Mechanism Design", "Cooperative Agents", "Social Choice", "Auctions"],
        ["Python", "Game Theory", "Optimization", "Simulation", "Formal Modeling"],
        "Advanced", "European CS Consortium", "6 weeks", 6, "Free", 0, "2026-06-15", False, 4.5, 4210
    ),
    (
        "CS-AI-109", "Generative AI, Diffusion Models, and Prompt Engineering",
        "Examine variational autoencoders, generative adversarial networks, denoising diffusion probabilistic models, retrieval-augmented generation, and alignment techniques.",
        "Artificial Intelligence", "Generative Models",
        ["Diffusion Models", "Large Language Models", "RAG", "Autoencoders", "Model Alignment"],
        ["Python", "PyTorch", "Vector Databases", "Prompt Design", "Evaluation"],
        "Intermediate", "Pacific Computing Lab", "6 weeks", 6, "Paid", 49, "2026-11-18", False, 4.8, 29300
    ),
    (
        "CS-AI-110", "AI Ethics, Fairness, and Interpretable Systems",
        "Evaluate algorithmic bias, counterfactual fairness, SHAP and LIME explainability methods, privacy-preserving AI, and governance frameworks for high-stakes deployments.",
        "Artificial Intelligence", "Responsible AI",
        ["Algorithmic Fairness", "Explainable AI", "Differential Privacy", "Model Auditing", "AI Governance"],
        ["Python", "SHAP", "Bias Mitigation", "Technical Writing", "Policy Analysis"],
        "Beginner", "OpenCS Institute", "4 weeks", 4, "Free", 0, "2026-10-03", False, 4.6, 8750
    ),

    # 2. Data Science (10)
    (
        "CS-DS-201", "Introduction to Data Science with Python and Pandas",
        "Clean, wrangle, and analyze tabular datasets using NumPy, Pandas, exploratory data analysis, missing value imputation, and reproducible Jupyter workflows.",
        "Data Science", "Data Wrangling",
        ["DataFrames", "Data Cleaning", "Exploratory Analysis", "NumPy Arrays", "CSV Ingestion"],
        ["Python", "Pandas", "NumPy", "Jupyter", "Data Profiling"],
        "Beginner", "OpenCS Institute", "5 weeks", 5, "Free", 0, "2026-09-02", True, 4.8, 34200
    ),
    (
        "CS-DS-202", "Statistical Inference and Hypothesis Testing for Data Science",
        "Apply probability distributions, confidence intervals, t-tests, ANOVA, chi-square tests, and Bayesian A/B testing to draw rigorous conclusions from observational and experimental data.",
        "Data Science", "Applied Statistics",
        ["Hypothesis Testing", "Confidence Intervals", "A/B Testing", "P-Values", "Sampling Distributions"],
        ["R", "Python", "SciPy", "Statistical Modeling", "Experimental Design"],
        "Intermediate", "MITx Synthetic Archive", "8 weeks", 8, "Free", 0, "2026-08-21", False, 4.7, 16500
    ),
    (
        "CS-DS-203", "Data Visualization and Storytelling with Vega and D3",
        "Design perceptual-first charts, interactive dashboards, choropleth maps, and scrollytelling narratives using grammar of graphics principles and web visualization libraries.",
        "Data Science", "Visualization",
        ["Grammar of Graphics", "Color Perception", "Interactive Charts", "Geospatial Maps", "Dashboard Design"],
        ["D3.js", "Matplotlib", "Seaborn", "Plotly", "Visual Encoding"],
        "Beginner", "Pacific Computing Lab", "6 weeks", 6, "Paid", 49, "2026-10-12", False, 4.6, 11400
    ),
    (
        "CS-DS-204", "Big Data Analytics with Apache Spark and Distributed Pipelines",
        "Process terabyte-scale datasets across clusters using Spark RDDs, Spark SQL, Parquet columnar storage, partitioning strategies, and stream processing.",
        "Data Science", "Big Data Engineering",
        ["Apache Spark", "MapReduce", "Parquet", "Stream Processing", "Cluster Partitioning"],
        ["PySpark", "Scala", "SQL", "Distributed Systems", "ETL Pipelines"],
        "Advanced", "CloudNative Guild", "10 weeks", 10, "Paid", 89, "2026-10-28", True, 4.8, 12900
    ),
    (
        "CS-DS-205", "Time Series Forecasting and Econometric Modeling",
        "Model temporal dependencies with stationarity tests, ARIMA, SARIMA, exponential smoothing, Prophet, and temporal cross-validation for demand and telemetry forecasting.",
        "Data Science", "Time Series Analysis",
        ["ARIMA", "Seasonality Decomposition", "Autocorrelation", "Forecast Evaluation", "Lag Features"],
        ["Python", "Statsmodels", "Pandas", "Forecasting", "Signal Processing"],
        "Intermediate", "Nordic Tech University", "7 weeks", 7, "Free", 0, "2026-09-14", False, 4.7, 9120
    ),
    (
        "CS-DS-206", "Causal Inference and Quasi-Experimental Methods",
        "Move beyond correlation using directed acyclic graphs, propensity score matching, difference-in-differences, instrumental variables, and regression discontinuity.",
        "Data Science", "Causal Inference",
        ["Causal Graphs", "Propensity Scoring", "Difference-in-Differences", "Instrumental Variables", "Counterfactuals"],
        ["Python", "DoWhy", "Econometrics", "Experimentation", "Statistical Analysis"],
        "Advanced", "Berkeley Synthetic OpenLab", "8 weeks", 8, "Paid", 79, "2026-11-05", False, 4.9, 6420
    ),
    (
        "CS-DS-207", "SQL Analytics, Window Functions, and Data Warehousing",
        "Write analytical SQL queries featuring common table expressions, window aggregations, query execution plans, star schemas, and dimensional data modeling.",
        "Data Science", "Data Warehousing",
        ["Window Functions", "CTEs", "Star Schema", "Query Optimization", "OLAP"],
        ["PostgreSQL", "DuckDB", "SQL", "dbt", "Data Modeling"],
        "Beginner", "OpenCS Institute", "4 weeks", 4, "Free", 0, "2026-11-14", False, 4.8, 22800
    ),
    (
        "CS-DS-208", "Network Science and Graph Analytics",
        "Analyze social, citation, and biological networks through centrality metrics, community detection, PageRank, shortest-path distributions, and graph embeddings.",
        "Data Science", "Graph Analytics",
        ["Centrality Metrics", "Community Detection", "PageRank", "Power-Law Graphs", "Link Prediction"],
        ["NetworkX", "Python", "Graph Theory", "Neo4j", "Linear Algebra"],
        "Intermediate", "European CS Consortium", "6 weeks", 6, "Free", 0, "2026-07-08", False, 4.6, 5890
    ),
    (
        "CS-DS-209", "Text Mining and Unstructured Corpus Analytics",
        "Extract structured insight from large text corpora using regex extraction, topic modeling with LDA, sentiment scoring, document clustering, and cosine similarity search.",
        "Data Science", "Text Analytics",
        ["Topic Modeling", "TF-IDF", "Document Clustering", "Named Entity Recognition", "Corpus Linguistics"],
        ["Python", "Scikit-Learn", "spaCy", "Regex", "NLP"],
        "Intermediate", "Pacific Computing Lab", "6 weeks", 6, "Paid", 49, "2026-10-01", False, 4.7, 10200
    ),
    (
        "CS-DS-210", "Applied Data Engineering and Orchestration with Airflow",
        "Build fault-tolerant batch and streaming data pipelines with schema validation, idempotent DAG orchestration, data lineage tracking, and automated quality checks.",
        "Data Science", "Data Pipelines",
        ["DAG Orchestration", "Data Lineage", "Schema Validation", "Batch ETL", "Data Quality"],
        ["Apache Airflow", "Python", "Docker", "SQL", "Great Expectations"],
        "Intermediate", "CloudNative Guild", "8 weeks", 8, "Paid", 69, "2026-11-08", False, 4.7, 8950
    ),

    # 3. Machine Learning (10)
    (
        "CS-ML-301", "Supervised Learning: Regression, Trees, and Support Vector Machines",
        "Build predictive models from first principles covering linear and logistic regression, gradient descent, decision trees, random forests, gradient boosting, and kernel SVMs.",
        "Machine Learning", "Supervised Learning",
        ["Gradient Descent", "Decision Trees", "Random Forests", "Support Vector Machines", "Cross-Validation"],
        ["Python", "Scikit-Learn", "NumPy", "Model Evaluation", "Feature Engineering"],
        "Beginner", "OpenCS Institute", "8 weeks", 8, "Free", 0, "2026-09-20", True, 4.9, 41200
    ),
    (
        "CS-ML-302", "Deep Learning and Neural Network Architectures",
        "Implement backpropagation, batch normalization, residual networks, recurrent LSTMs, and modern optimizers in PyTorch while diagnosing vanishing gradients and overfitting.",
        "Machine Learning", "Deep Learning",
        ["Backpropagation", "Residual Networks", "Regularization", "Optimizers", "Batch Normalization"],
        ["PyTorch", "Python", "GPU Computing", "Deep Neural Networks", "Calculus"],
        "Intermediate", "Berkeley Synthetic OpenLab", "10 weeks", 10, "Paid", 79, "2026-10-19", True, 4.9, 31500
    ),
    (
        "CS-ML-303", "Unsupervised Learning, Clustering, and Dimensionality Reduction",
        "Discover latent structure in unlabeled data with k-means, DBSCAN, hierarchical clustering, Gaussian mixture models, PCA, t-SNE, and UMAP.",
        "Machine Learning", "Unsupervised Learning",
        ["K-Means Clustering", "PCA", "Gaussian Mixtures", "DBSCAN", "Anomaly Detection"],
        ["Python", "Scikit-Learn", "Linear Algebra", "Clustering", "Manifold Learning"],
        "Intermediate", "MITx Synthetic Archive", "6 weeks", 6, "Free", 0, "2026-08-30", False, 4.7, 13100
    ),
    (
        "CS-ML-304", "Probabilistic Machine Learning and Bayesian Inference",
        "Study conjugate priors, expectation maximization, variational inference, Markov chain Monte Carlo sampling, and Gaussian processes for uncertainty-aware predictions.",
        "Machine Learning", "Probabilistic Models",
        ["Bayesian Inference", "MCMC Sampling", "Variational Inference", "Gaussian Processes", "EM Algorithm"],
        ["PyMC", "JAX", "Probability Theory", "Python", "Statistical Modeling"],
        "Advanced", "Nordic Tech University", "10 weeks", 10, "Free", 0, "2026-09-27", False, 4.8, 7200
    ),
    (
        "CS-ML-305", "MLOps: Deploying, Monitoring, and Scaling ML Systems",
        "Productionize machine learning models with experiment tracking, feature stores, ONNX model serving, drift detection, canary rollouts, and CI/CD for ML.",
        "Machine Learning", "MLOps & Production",
        ["Model Serving", "Feature Stores", "Data Drift", "Experiment Tracking", "Containerization"],
        ["MLflow", "Docker", "Kubernetes", "FastAPI", "CI/CD"],
        "Intermediate", "CloudNative Guild", "8 weeks", 8, "Paid", 79, "2026-11-11", True, 4.8, 14600
    ),
    (
        "CS-ML-306", "Mathematical Foundations of Machine Learning",
        "Master eigenvalues, singular value decomposition, multivariate calculus, convex optimization, Lagrange multipliers, and information theory behind modern ML algorithms.",
        "Machine Learning", "ML Mathematics",
        ["SVD", "Convex Optimization", "Jacobians", "KL Divergence", "Vector Spaces"],
        ["Linear Algebra", "Multivariate Calculus", "Optimization", "Python", "NumPy"],
        "Beginner", "MITx Synthetic Archive", "7 weeks", 7, "Free", 0, "2026-07-19", False, 4.8, 19800
    ),
    (
        "CS-ML-307", "Graph Neural Networks and Geometric Deep Learning",
        "Learn message passing neural networks, graph convolutional networks, graph attention layers, and equivariant architectures for molecular and social graph tasks.",
        "Machine Learning", "Graph Learning",
        ["Message Passing", "Graph Convolutions", "Node Classification", "Link Prediction", "Equivariance"],
        ["PyTorch Geometric", "Python", "Deep Learning", "Graph Algorithms", "PyTorch"],
        "Advanced", "Pacific Computing Lab", "8 weeks", 8, "Paid", 89, "2026-10-08", False, 4.7, 5400
    ),
    (
        "CS-ML-308", "Recommender Systems and Ranking Algorithms",
        "Implement collaborative filtering, matrix factorization, two-tower neural retrieval, learning-to-rank objectives, and cold-start personalization strategies.",
        "Machine Learning", "Recommender Systems",
        ["Collaborative Filtering", "Matrix Factorization", "Learning to Rank", "Two-Tower Models", "NDCG"],
        ["Python", "PyTorch", "Information Retrieval", "Implicit Feedback", "SQL"],
        "Intermediate", "OpenCS Institute", "6 weeks", 6, "Free", 0, "2026-11-15", False, 4.7, 10800
    ),
    (
        "CS-ML-309", "Federated Learning and Privacy-Preserving ML",
        "Train decentralized models across edge devices without centralizing raw user data using FedAvg, secure aggregation, and differential privacy guarantees.",
        "Machine Learning", "Privacy & Edge ML",
        ["Federated Averaging", "Secure Aggregation", "Differential Privacy", "Model Compression", "Edge Inference"],
        ["PyTorch", "Flower", "Cryptography Basics", "Python", "Distributed ML"],
        "Advanced", "European CS Consortium", "6 weeks", 6, "Free", 0, "2026-08-05", False, 4.6, 3980
    ),
    (
        "CS-ML-310", "Feature Engineering and Tabular Boosting Competitions",
        "Maximize tabular model performance using target encoding, interaction features, LightGBM, XGBoost, CatBoost, ensembling, and leakage-free validation splits.",
        "Machine Learning", "Applied Tabular ML",
        ["XGBoost", "LightGBM", "Target Encoding", "Ensembling", "Validation Leakage"],
        ["Python", "XGBoost", "Scikit-Learn", "Pandas", "Hyperparameter Tuning"],
        "Beginner", "Pacific Computing Lab", "5 weeks", 5, "Paid", 39, "2026-10-22", False, 4.7, 16900
    ),

    # 4. Cybersecurity (10)
    (
        "CS-SEC-401", "Introduction to Cybersecurity and Threat Modeling",
        "Explore the CIA triad, threat modeling with STRIDE, attack surfaces, authentication protocols, malware taxonomy, and defensive security architectures.",
        "Cybersecurity", "Security Foundations",
        ["CIA Triad", "Threat Modeling", "Authentication", "Risk Assessment", "Security Controls"],
        ["Security Auditing", "Linux", "Networking Basics", "Risk Analysis", "IAM"],
        "Beginner", "OpenCS Institute", "5 weeks", 5, "Free", 0, "2026-09-08", True, 4.8, 25100
    ),
    (
        "CS-SEC-402", "Applied Cryptography and Public Key Infrastructure",
        "Understand symmetric block ciphers like AES, cryptographic hash functions, RSA, elliptic curve cryptography, Diffie-Hellman key exchange, and TLS certificate chains.",
        "Cybersecurity", "Cryptography",
        ["AES", "RSA", "Elliptic Curves", "Digital Signatures", "TLS Handshake"],
        ["Python", "OpenSSL", "Number Theory", "PKI", "Cryptographic Protocols"],
        "Intermediate", "MITx Synthetic Archive", "8 weeks", 8, "Free", 0, "2026-09-25", True, 4.9, 14300
    ),
    (
        "CS-SEC-403", "Web Application Security and Ethical Hacking",
        "Identify and remediate OWASP Top 10 vulnerabilities including SQL injection, cross-site scripting, CSRF, SSRF, broken access control, and insecure deserialization.",
        "Cybersecurity", "Application Security",
        ["OWASP Top 10", "SQL Injection", "XSS", "CSRF", "Secure Coding"],
        ["Burp Suite", "HTTP", "Penetration Testing", "Python", "Web Security"],
        "Intermediate", "Pacific Computing Lab", "8 weeks", 8, "Paid", 69, "2026-10-30", False, 4.8, 18900
    ),
    (
        "CS-SEC-404", "Network Security, Firewalls, and Intrusion Detection",
        "Analyze packet captures, configure stateful firewalls, deploy Snort and Suricata IDS rules, secure VPN tunnels, and mitigate DDoS and ARP spoofing attacks.",
        "Cybersecurity", "Network Defense",
        ["Packet Analysis", "Intrusion Detection", "Firewalls", "VPNs", "Zero Trust"],
        ["Wireshark", "Suricata", "iptables", "TCP/IP", "Linux Networking"],
        "Intermediate", "Nordic Tech University", "7 weeks", 7, "Free", 0, "2026-08-18", False, 4.7, 11200
    ),
    (
        "CS-SEC-405", "Binary Exploitation and Reverse Engineering",
        "Disassemble compiled executables, analyze x86-64 assembly, exploit buffer overflows, format string bugs, return-oriented programming, and defeat ASLR and stack canaries.",
        "Cybersecurity", "Systems Security",
        ["Reverse Engineering", "Buffer Overflow", "ROP Chains", "x86-64 Assembly", "Memory Safety"],
        ["Ghidra", "GDB", "C", "Assembly", "Binary Analysis"],
        "Advanced", "Berkeley Synthetic OpenLab", "10 weeks", 10, "Free", 0, "2026-10-14", False, 4.9, 8600
    ),
    (
        "CS-SEC-406", "Cloud Security and Kubernetes Hardening",
        "Secure multi-tenant cloud environments with least-privilege IAM policies, VPC segmentation, container image scanning, pod security standards, and secrets management.",
        "Cybersecurity", "Cloud Security",
        ["IAM Policies", "Container Security", "Secrets Management", "VPC Segmentation", "Compliance"],
        ["Kubernetes", "AWS IAM", "Terraform", "Trivy", "Cloud Architecture"],
        "Intermediate", "CloudNative Guild", "6 weeks", 6, "Paid", 79, "2026-11-04", False, 4.7, 9400
    ),
    (
        "CS-SEC-407", "Digital Forensics and Incident Response",
        "Investigate security breaches through volatile memory forensics, disk timeline reconstruction, log correlation in SIEM platforms, and malware triage.",
        "Cybersecurity", "Incident Response",
        ["Memory Forensics", "SIEM Analysis", "Chain of Custody", "Malware Triage", "Log Correlation"],
        ["Volatility", "Autopsy", "Splunk", "Linux", "Threat Hunting"],
        "Intermediate", "European CS Consortium", "8 weeks", 8, "Paid", 59, "2026-09-12", False, 4.6, 7300
    ),
    (
        "CS-SEC-408", "Malware Analysis and Threat Intelligence",
        "Perform static and dynamic malware analysis in isolated sandboxes, unpack obfuscated payloads, write YARA detection rules, and map adversary TTPs to MITRE ATT&CK.",
        "Cybersecurity", "Malware Analysis",
        ["YARA Rules", "Dynamic Sandboxing", "MITRE ATT&CK", "Deobfuscation", "IOC Extraction"],
        ["Ghidra", "YARA", "Python", "Virtualization", "Windows Internals"],
        "Advanced", "Pacific Computing Lab", "8 weeks", 8, "Paid", 89, "2026-11-16", False, 4.8, 6150
    ),
    (
        "CS-SEC-409", "Privacy Engineering and Secure Multiparty Computation",
        "Design privacy-preserving software using zero-knowledge proofs, homomorphic encryption concepts, anonymous routing, and GDPR-aligned data minimization.",
        "Cybersecurity", "Privacy Engineering",
        ["Zero-Knowledge Proofs", "Homomorphic Encryption", "MPC", "Data Anonymization", "Privacy by Design"],
        ["Cryptography", "Rust", "Python", "Protocol Design", "Mathematics"],
        "Advanced", "MITx Synthetic Archive", "7 weeks", 7, "Free", 0, "2026-07-29", False, 4.7, 4500
    ),
    (
        "CS-SEC-410", "Linux Security Administration and Hardening",
        "Harden Linux servers using SELinux/AppArmor mandatory access control, SSH key policies, kernel sysctl tuning, auditd logging, and automated compliance scanning.",
        "Cybersecurity", "System Hardening",
        ["SELinux", "SSH Hardening", "Kernel Auditing", "Access Control", "Patch Management"],
        ["Linux", "Bash", "AppArmor", "Ansible", "System Administration"],
        "Beginner", "OpenCS Institute", "4 weeks", 4, "Free", 0, "2026-10-05", False, 4.6, 13400
    ),

    # 5. Software Engineering (10)
    (
        "CS-SE-501", "Object-Oriented Design Patterns and Clean Architecture",
        "Write maintainable software using SOLID principles, GoF design patterns, dependency injection, domain-driven design, and refactoring legacy codebases.",
        "Software Engineering", "Software Design",
        ["SOLID Principles", "Design Patterns", "Refactoring", "Domain-Driven Design", "Dependency Injection"],
        ["Java", "TypeScript", "UML", "Code Review", "Architecture"],
        "Intermediate", "OpenCS Institute", "6 weeks", 6, "Free", 0, "2026-09-15", True, 4.8, 21400
    ),
    (
        "CS-SE-502", "Automated Software Testing, TDD, and Quality Assurance",
        "Master unit testing, test-driven development, property-based testing, mocking strategies, integration testing, and end-to-end browser test suites.",
        "Software Engineering", "Testing & QA",
        ["Test-Driven Development", "Unit Testing", "Property-Based Testing", "Mocking", "Code Coverage"],
        ["Pytest", "Jest", "Playwright", "CI Pipelines", "Assertions"],
        "Beginner", "Pacific Computing Lab", "5 weeks", 5, "Free", 0, "2026-10-07", False, 4.7, 14800
    ),
    (
        "CS-SE-503", "System Design and Scalable Microservices Architecture",
        "Architect high-throughput distributed applications using load balancers, caching layers, message queues, circuit breakers, eventual consistency, and API gateways.",
        "Software Engineering", "System Architecture",
        ["Microservices", "Load Balancing", "Message Queues", "Caching", "Fault Tolerance"],
        ["Kafka", "Redis", "gRPC", "REST APIs", "Distributed Architecture"],
        "Advanced", "CloudNative Guild", "8 weeks", 8, "Paid", 79, "2026-11-10", True, 4.9, 27600
    ),
    (
        "CS-SE-504", "Git Workflows, CI/CD, and Modern DevOps Engineering",
        "Automate software delivery with Git branching strategies, GitHub Actions pipelines, semantic versioning, artifact registries, and blue-green deployments.",
        "Software Engineering", "DevOps & Delivery",
        ["Git Internals", "CI/CD Pipelines", "Automated Releases", "Blue-Green Deployment", "Static Analysis"],
        ["Git", "GitHub Actions", "Docker", "Bash", "YAML"],
        "Beginner", "OpenCS Institute", "4 weeks", 4, "Free", 0, "2026-08-24", False, 4.7, 23900
    ),
    (
        "CS-SE-505", "Compilers, Interpreters, and Programming Language Design",
        "Build a working compiler from lexical analysis and recursive-descent parsing to abstract syntax trees, type checking, intermediate representation, and code generation.",
        "Software Engineering", "Compilers & Languages",
        ["Lexical Analysis", "Parsing", "Abstract Syntax Trees", "Type Checking", "Code Generation"],
        ["Rust", "C++", "LLVM", "Formal Grammars", "Language Design"],
        "Advanced", "MITx Synthetic Archive", "12 weeks", 12, "Free", 0, "2026-09-29", False, 4.9, 10100
    ),
    (
        "CS-SE-506", "Agile Engineering, Requirements Analysis, and Technical Leadership",
        "Lead engineering teams through user story slicing, architectural decision records, estimation, incident postmortems, and effective technical specification writing.",
        "Software Engineering", "Engineering Management",
        ["Agile Delivery", "ADR Documentation", "Incident Postmortems", "Requirements Engineering", "Estimation"],
        ["Scrum", "Kanban", "Technical Specs", "Communication", "Project Planning"],
        "Beginner", "European CS Consortium", "4 weeks", 4, "Free", 0, "2026-07-11", False, 4.5, 9200
    ),
    (
        "CS-SE-507", "Functional Programming Principles with Scala and Haskell",
        "Eliminate mutable state bugs using pure functions, algebraic data types, pattern matching, higher-order combinators, functors, and monadic error handling.",
        "Software Engineering", "Functional Programming",
        ["Immutability", "Algebraic Data Types", "Higher-Order Functions", "Monads", "Type Systems"],
        ["Haskell", "Scala", "Type Theory", "Recursion", "Pure Functions"],
        "Intermediate", "Nordic Tech University", "8 weeks", 8, "Free", 0, "2026-08-12", False, 4.8, 8450
    ),
    (
        "CS-SE-508", "Rust Systems Programming and Memory Safety",
        "Write zero-cost concurrent systems software leveraging Rust's ownership model, borrowing lifetimes, traits, async runtimes, and fearless concurrency.",
        "Software Engineering", "Systems Programming",
        ["Ownership & Borrowing", "Lifetimes", "Traits", "Async Rust", "Memory Safety"],
        ["Rust", "Cargo", "Systems Design", "Concurrency", "CLI Tools"],
        "Intermediate", "Pacific Computing Lab", "8 weeks", 8, "Paid", 59, "2026-11-01", False, 4.9, 15700
    ),
    (
        "CS-SE-509", "Formal Verification and Program Correctness",
        "Prove software correctness mathematically using Hoare logic, loop invariants, SMT solvers like Z3, and model checking with TLA+ for distributed protocols.",
        "Software Engineering", "Formal Methods",
        ["Hoare Logic", "TLA+", "SMT Solvers", "Model Checking", "Invariants"],
        ["TLA+", "Z3", "Dafny", "Formal Logic", "Verification"],
        "Advanced", "Berkeley Synthetic OpenLab", "9 weeks", 9, "Free", 0, "2026-09-04", False, 4.7, 4120
    ),
    (
        "CS-SE-510", "Observability, Profiling, and Performance Engineering",
        "Diagnose latency bottlenecks and memory leaks using distributed tracing, OpenTelemetry metrics, flame graphs, CPU profiling, and structured logging.",
        "Software Engineering", "Performance & Reliability",
        ["OpenTelemetry", "Flame Graphs", "Distributed Tracing", "Memory Profiling", "SLOs"],
        ["Prometheus", "Grafana", "Linux perf", "Go", "Python"],
        "Intermediate", "CloudNative Guild", "6 weeks", 6, "Paid", 49, "2026-10-18", False, 4.7, 7800
    ),

    # 6. Web Development (10)
    (
        "CS-WEB-601", "Modern HTML5, CSS3, and Responsive Layout Systems",
        "Craft accessible, responsive web interfaces using semantic HTML landmarks, Flexbox, CSS Grid, fluid typography, custom properties, and WCAG accessibility audits.",
        "Web Development", "Frontend Foundations",
        ["Semantic HTML", "CSS Grid", "Flexbox", "Responsive Design", "Web Accessibility"],
        ["HTML5", "CSS3", "Tailwind CSS", "ARIA", "Browser DevTools"],
        "Beginner", "OpenCS Institute", "5 weeks", 5, "Free", 0, "2026-09-01", True, 4.8, 36400
    ),
    (
        "CS-WEB-602", "Modern JavaScript, TypeScript, and Asynchronous Web APIs",
        "Master ES2025 JavaScript, TypeScript static typing, closures, the event loop, Promises, async/await, Fetch API, and DOM state management.",
        "Web Development", "JavaScript & TypeScript",
        ["Event Loop", "TypeScript Generics", "Async/Await", "DOM Manipulation", "Web Storage"],
        ["JavaScript", "TypeScript", "ES6+", "REST Consumption", "Vite"],
        "Beginner", "Pacific Computing Lab", "6 weeks", 6, "Free", 0, "2026-10-02", False, 4.8, 28900
    ),
    (
        "CS-WEB-603", "React Architecture, Hooks, and State Management",
        "Build component-driven single-page applications in React using custom hooks, context, server-state caching, optimistic updates, and rendering performance optimization.",
        "Web Development", "Frontend Frameworks",
        ["React Hooks", "Component Composition", "State Management", "Memoization", "Client Routing"],
        ["React", "TypeScript", "TanStack Query", "React Router", "Testing Library"],
        "Intermediate", "OpenCS Institute", "8 weeks", 8, "Paid", 59, "2026-11-09", True, 4.9, 31200
    ),
    (
        "CS-WEB-604", "Full-Stack Web Engineering with Node.js, Express, and PostgreSQL",
        "Develop RESTful backend APIs, JWT and session authentication, database migrations, input validation, rate limiting, and full-stack deployment pipelines.",
        "Web Development", "Backend Web APIs",
        ["REST API Design", "Express Middleware", "Authentication", "Database Integration", "API Security"],
        ["Node.js", "Express", "TypeScript", "PostgreSQL", "Zod"],
        "Intermediate", "Pacific Computing Lab", "9 weeks", 9, "Paid", 69, "2026-10-24", False, 4.8, 22100
    ),
    (
        "CS-WEB-605", "Python Web Backends with FastAPI and Django",
        "Build high-performance asynchronous APIs with FastAPI and Pydantic alongside full-featured MVC web applications with Django ORM, admin, and migrations.",
        "Web Development", "Python Web Frameworks",
        ["FastAPI", "Django ORM", "Pydantic Validation", "Async IO", "OpenAPI Docs"],
        ["Python", "FastAPI", "Django", "SQLAlchemy", "PostgreSQL"],
        "Intermediate", "Nordic Tech University", "8 weeks", 8, "Free", 0, "2026-09-22", False, 4.7, 17300
    ),
    (
        "CS-WEB-606", "GraphQL APIs, Federation, and Real-Time WebSockets",
        "Design strongly-typed GraphQL schemas, solve N+1 query issues with DataLoader, and implement bidirectional real-time WebSocket and Server-Sent Event streams.",
        "Web Development", "API Protocols",
        ["GraphQL Schemas", "DataLoader", "WebSockets", "Server-Sent Events", "Subscriptions"],
        ["GraphQL", "Apollo", "WebSocket API", "Node.js", "TypeScript"],
        "Intermediate", "CloudNative Guild", "6 weeks", 6, "Paid", 49, "2026-08-27", False, 4.6, 8900
    ),
    (
        "CS-WEB-607", "Web Performance, Core Web Vitals, and Edge Rendering",
        "Optimize Largest Contentful Paint, Interaction to Next Paint, bundle splitting, HTTP/3 caching headers, server-side rendering, and Progressive Web App service workers.",
        "Web Development", "Web Performance",
        ["Core Web Vitals", "Code Splitting", "Service Workers", "SSR & Hydration", "HTTP Caching"],
        ["Lighthouse", "Next.js", "Vite", "HTTP/3", "Web Vitals"],
        "Advanced", "Berkeley Synthetic OpenLab", "6 weeks", 6, "Free", 0, "2026-11-03", False, 4.8, 7600
    ),
    (
        "CS-WEB-608", "WebAssembly and Browser Graphics with WebGL",
        "Compile Rust and C++ modules to WebAssembly for compute-intensive web apps and render interactive 3D scenes using shaders and Three.js.",
        "Web Development", "WebAssembly & Graphics",
        ["WebAssembly", "GLSL Shaders", "Three.js", "Canvas 2D", "Memory Buffers"],
        ["Rust", "WebGL", "Three.js", "TypeScript", "Wasm"],
        "Advanced", "European CS Consortium", "8 weeks", 8, "Free", 0, "2026-07-17", False, 4.7, 5100
    ),
    (
        "CS-WEB-609", "Authentication, OAuth 2.0, and OpenID Connect on the Web",
        "Implement secure browser authentication flows including Authorization Code with PKCE, OIDC identity tokens, passkeys/WebAuthn, and CORS hardening.",
        "Web Development", "Web Identity",
        ["OAuth 2.0", "PKCE", "OpenID Connect", "WebAuthn Passkeys", "CORS"],
        ["HTTP Security", "JWT", "TypeScript", "Session Management", "Cryptography"],
        "Intermediate", "OpenCS Institute", "4 weeks", 4, "Free", 0, "2026-10-15", False, 4.8, 11700
    ),
    (
        "CS-WEB-610", "Accessible Design Systems and Component Libraries",
        "Architect reusable UI component libraries with design tokens, keyboard navigation patterns, screen-reader announcements, and visual regression testing.",
        "Web Development", "UI Engineering",
        ["Design Tokens", "Keyboard Navigation", "Focus Management", "Storybook", "Visual Testing"],
        ["React", "TypeScript", "CSS", "ARIA", "Storybook"],
        "Intermediate", "Pacific Computing Lab", "5 weeks", 5, "Paid", 39, "2026-11-17", False, 4.7, 9600
    ),

    # 7. Mobile Development (10)
    (
        "CS-MOB-701", "Android App Development with Kotlin and Jetpack Compose",
        "Build modern declarative Android interfaces with Jetpack Compose, ViewModel state holders, Coroutines, Room local persistence, and Material 3 design.",
        "Mobile Development", "Android Engineering",
        ["Jetpack Compose", "Kotlin Coroutines", "Room Database", "Material 3", "Lifecycle"],
        ["Kotlin", "Android Studio", "Compose", "MVVM", "SQLite"],
        "Beginner", "OpenCS Institute", "8 weeks", 8, "Free", 0, "2026-09-11", True, 4.8, 19400
    ),
    (
        "CS-MOB-702", "iOS App Development with Swift and SwiftUI",
        "Create native iOS applications using Swift concurrency, SwiftUI declarative views, SwiftData persistence, Combine reactive streams, and Xcode profiling tools.",
        "Mobile Development", "iOS Engineering",
        ["SwiftUI", "Swift Concurrency", "SwiftData", "NavigationStack", "App Lifecycle"],
        ["Swift", "Xcode", "SwiftUI", "iOS SDK", "Combine"],
        "Beginner", "Pacific Computing Lab", "8 weeks", 8, "Paid", 69, "2026-10-09", False, 4.8, 16200
    ),
    (
        "CS-MOB-703", "Cross-Platform Mobile Engineering with React Native",
        "Ship iOS and Android apps from a shared TypeScript codebase using React Native, native bridge modules, Expo Router, animations, and offline synchronization.",
        "Mobile Development", "Cross-Platform Mobile",
        ["React Native", "Expo", "Native Modules", "Mobile Navigation", "Offline Sync"],
        ["TypeScript", "React Native", "Expo", "Redux", "Mobile UI"],
        "Intermediate", "OpenCS Institute", "7 weeks", 7, "Free", 0, "2026-10-29", True, 4.7, 17800
    ),
    (
        "CS-MOB-704", "Flutter Mobile Architecture and Dart Programming",
        "Develop 60fps cross-platform mobile applications with Dart null safety, Flutter widget trees, Riverpod state management, custom painters, and platform channels.",
        "Mobile Development", "Flutter & Dart",
        ["Widget Tree", "Dart Async", "Riverpod", "Platform Channels", "Custom Animations"],
        ["Dart", "Flutter", "Firebase", "REST APIs", "Mobile Testing"],
        "Beginner", "Nordic Tech University", "7 weeks", 7, "Free", 0, "2026-08-19", False, 4.7, 14900
    ),
    (
        "CS-MOB-705", "Offline-First Mobile Storage and Sync Engines",
        "Design resilient mobile data layers using SQLite, CRDT conflict resolution, background work managers, optimistic local mutations, and delta synchronization.",
        "Mobile Development", "Mobile Data & Sync",
        ["SQLite", "CRDTs", "Background Sync", "Conflict Resolution", "Local Caching"],
        ["SQLite", "Kotlin", "Swift", "Sync Protocols", "Architecture"],
        "Advanced", "Berkeley Synthetic OpenLab", "6 weeks", 6, "Free", 0, "2026-11-06", False, 4.8, 5300
    ),
    (
        "CS-MOB-706", "Mobile Security, Keychain Storage, and App Hardening",
        "Protect mobile apps against reverse engineering and API abuse using certificate pinning, Keystore/Keychain enclaves, biometric auth, and root/jailbreak detection.",
        "Mobile Development", "Mobile Security",
        ["Certificate Pinning", "Secure Enclave", "Biometric Auth", "Obfuscation", "OWASP MASVS"],
        ["Android Security", "iOS Security", "TLS", "Cryptography", "Penetration Testing"],
        "Advanced", "European CS Consortium", "5 weeks", 5, "Paid", 59, "2026-09-30", False, 4.7, 4800
    ),
    (
        "CS-MOB-707", "Mobile Performance Profiling, Battery, and Memory Optimization",
        "Eliminate UI frame drops, memory leaks, and excessive battery wake-locks using Android Profiler, Xcode Instruments, image caching, and lazy list virtualization.",
        "Mobile Development", "Mobile Performance",
        ["Frame Pacing", "Memory Leaks", "Battery Profiling", "Image Caching", "Startup Latency"],
        ["Xcode Instruments", "Android Profiler", "Kotlin", "Swift", "Performance"],
        "Intermediate", "Pacific Computing Lab", "5 weeks", 5, "Paid", 49, "2026-08-08", False, 4.6, 6100
    ),
    (
        "CS-MOB-708", "On-Device Machine Learning for Mobile with CoreML and LiteRT",
        "Deploy quantized computer vision and audio models directly on smartphones using CoreML, LiteRT (TensorFlow Lite), GPU delegates, and neural accelerators.",
        "Mobile Development", "Edge Mobile AI",
        ["Model Quantization", "CoreML", "LiteRT", "Camera Pipelines", "Hardware Delegates"],
        ["Swift", "Kotlin", "TensorFlow Lite", "On-Device ML", "Computer Vision"],
        "Intermediate", "CloudNative Guild", "6 weeks", 6, "Paid", 69, "2026-11-13", False, 4.8, 7400
    ),
    (
        "CS-MOB-709", "Mobile Testing, UI Automation, and Store Release Pipelines",
        "Automate mobile quality checks with Espresso, XCUITest, Maestro, Fastlane code signing, beta distribution, and crash telemetry monitoring.",
        "Mobile Development", "Mobile DevOps",
        ["UI Automation", "Fastlane", "Code Signing", "Crash Reporting", "App Store CI/CD"],
        ["Fastlane", "XCUITest", "Espresso", "GitHub Actions", "Sentry"],
        "Intermediate", "OpenCS Institute", "4 weeks", 4, "Free", 0, "2026-07-26", False, 4.5, 5900
    ),
    (
        "CS-MOB-710", "Location-Aware Mobile Apps, Maps, and Bluetooth Low Energy",
        "Integrate GPS geofencing, battery-efficient location updates, interactive map overlays, and Bluetooth Low Energy GATT peripheral communication.",
        "Mobile Development", "Sensors & Connectivity",
        ["Geofencing", "CoreLocation", "BLE GATT", "Map Overlays", "Background Services"],
        ["Kotlin", "Swift", "Bluetooth LE", "GPS APIs", "Mobile SDKs"],
        "Intermediate", "Nordic Tech University", "6 weeks", 6, "Free", 0, "2026-10-16", False, 4.6, 6700
    ),

    # 8. Database Systems (10)
    (
        "CS-DB-801", "Relational Database Theory, Normalization, and SQL",
        "Master entity-relationship modeling, relational algebra, functional dependencies, BCNF normalization, joins, subqueries, and ACID transactions.",
        "Database Systems", "Relational Databases",
        ["Relational Algebra", "Normalization", "SQL Joins", "ACID Transactions", "ER Modeling"],
        ["PostgreSQL", "SQL", "Schema Design", "Data Integrity", "Indexing"],
        "Beginner", "OpenCS Institute", "6 weeks", 6, "Free", 0, "2026-09-05", True, 4.9, 29400
    ),
    (
        "CS-DB-802", "Database Internals: B-Trees, Storage Engines, and Query Execution",
        "Look under the hood of relational databases: slotted pages, buffer pool managers, B+ trees, LSM-trees, volcano iterator query execution, and cost-based query optimization.",
        "Database Systems", "Database Internals",
        ["B+ Trees", "Buffer Pool", "LSM-Trees", "Query Optimizer", "Write-Ahead Logging"],
        ["C++", "Rust", "Storage Engines", "Algorithms", "Systems Programming"],
        "Advanced", "Berkeley Synthetic OpenLab", "10 weeks", 10, "Free", 0, "2026-10-20", True, 4.9, 13800
    ),
    (
        "CS-DB-803", "Transaction Processing, Concurrency Control, and Recovery",
        "Implement two-phase locking, optimistic concurrency control, multi-version concurrency control (MVCC), isolation anomalies, and ARIES crash recovery.",
        "Database Systems", "Concurrency & Recovery",
        ["MVCC", "Two-Phase Locking", "Isolation Levels", "ARIES Recovery", "Deadlock Detection"],
        ["C++", "PostgreSQL Internals", "Concurrency", "Transactions", "Algorithms"],
        "Advanced", "MITx Synthetic Archive", "8 weeks", 8, "Free", 0, "2026-09-17", False, 4.8, 8200
    ),
    (
        "CS-DB-804", "NoSQL Databases: Document, Key-Value, and Wide-Column Stores",
        "Evaluate non-relational data models with MongoDB document schemas, Redis in-memory structures, Cassandra wide-column partitioning, and CAP theorem trade-offs.",
        "Database Systems", "NoSQL Systems",
        ["Document Stores", "Consistent Hashing", "Wide-Column Storage", "CAP Theorem", "Eventual Consistency"],
        ["MongoDB", "Redis", "Apache Cassandra", "Data Modeling", "Distributed Systems"],
        "Intermediate", "Pacific Computing Lab", "6 weeks", 6, "Paid", 49, "2026-10-11", False, 4.7, 15100
    ),
    (
        "CS-DB-805", "Distributed Databases, Consensus, and Raft Replication",
        "Design geo-replicated SQL databases using Raft and Paxos consensus, distributed transactions with two-phase commit, TrueTime/HLC clocks, and range sharding.",
        "Database Systems", "Distributed Databases",
        ["Raft Consensus", "Sharding", "Two-Phase Commit", "Spanner Architecture", "Replication"],
        ["Go", "CockroachDB", "Distributed Systems", "Consensus", "SQL"],
        "Advanced", "CloudNative Guild", "9 weeks", 9, "Paid", 89, "2026-11-07", False, 4.9, 9700
    ),
    (
        "CS-DB-806", "PostgreSQL Performance Tuning and Indexing Strategies",
        "Diagnose slow queries with EXPLAIN ANALYZE, choose between B-tree, GIN, GiST, and BRIN indexes, tune autovacuum, and scale connection pooling.",
        "Database Systems", "Database Administration",
        ["EXPLAIN ANALYZE", "GIN & GiST Indexes", "Vacuuming", "Connection Pooling", "Partitioning"],
        ["PostgreSQL", "SQL Tuning", "PgBouncer", "Indexing", "Observability"],
        "Intermediate", "OpenCS Institute", "5 weeks", 5, "Free", 0, "2026-10-26", False, 4.8, 12600
    ),
    (
        "CS-DB-807", "Graph Databases and Cypher Query Modeling",
        "Model connected fraud, recommendation, and knowledge-graph domains using property graphs, Cypher traversals, index-free adjacency, and graph algorithms.",
        "Database Systems", "Graph Databases",
        ["Property Graphs", "Cypher", "Path Traversals", "Knowledge Graphs", "Graph Indexing"],
        ["Neo4j", "Cypher", "Graph Modeling", "Python", "SQL Comparison"],
        "Intermediate", "European CS Consortium", "5 weeks", 5, "Free", 0, "2026-08-03", False, 4.6, 6300
    ),
    (
        "CS-DB-808", "Vector Databases and High-Dimensional Similarity Search",
        "Index dense embeddings for semantic search using HNSW graphs, IVF-PQ quantization, cosine and dot-product distance metrics, and hybrid BM25 + vector retrieval.",
        "Database Systems", "Vector Search",
        ["HNSW Graphs", "Product Quantization", "Approximate Nearest Neighbors", "Cosine Distance", "Hybrid Search"],
        ["Qdrant", "pgvector", "Faiss", "Python", "Information Retrieval"],
        "Intermediate", "Pacific Computing Lab", "6 weeks", 6, "Paid", 59, "2026-11-19", False, 4.8, 11900
    ),
    (
        "CS-DB-809", "Columnar Analytics Databases and Embedded DuckDB",
        "Understand vectorized query execution, late materialization, dictionary and run-length compression, and high-speed analytical SQL with DuckDB and ClickHouse.",
        "Database Systems", "Analytical Engines",
        ["Columnar Storage", "Vectorized Execution", "Compression", "DuckDB", "ClickHouse"],
        ["DuckDB", "ClickHouse", "SQL", "Parquet", "OLAP"],
        "Intermediate", "Nordic Tech University", "5 weeks", 5, "Free", 0, "2026-09-28", False, 4.8, 7900
    ),
    (
        "CS-DB-810", "Time-Series and Spatial Databases with PostGIS and Timescale",
        "Store and query sensor telemetry and geospatial polygons using R-tree spatial indexes, hypertables, continuous aggregates, and retention policies.",
        "Database Systems", "Specialized Databases",
        ["PostGIS", "R-Tree Indexing", "Hypertables", "Geospatial Queries", "Time Buckets"],
        ["PostgreSQL", "PostGIS", "TimescaleDB", "SQL", "GIS"],
        "Beginner", "OpenCS Institute", "4 weeks", 4, "Free", 0, "2026-07-14", False, 4.6, 5400
    ),

    # 9. Computer Networks (10)
    (
        "CS-NET-901", "Computer Networking: Top-Down Protocols and Internet Architecture",
        "Trace packets across the five-layer Internet stack covering HTTP, DNS, TCP congestion control, UDP, IPv4/IPv6 routing, and Ethernet switching.",
        "Computer Networks", "Network Foundations",
        ["TCP/IP", "DNS", "HTTP", "Subnetting", "Congestion Control"],
        ["Wireshark", "Socket Programming", "IPv4/IPv6", "Routing", "Python"],
        "Beginner", "OpenCS Institute", "8 weeks", 8, "Free", 0, "2026-09-09", True, 4.9, 27800
    ),
    (
        "CS-NET-902", "Socket Programming and Networked Systems in C and Python",
        "Build concurrent TCP/UDP servers, non-blocking I/O event loops using epoll, custom binary framing protocols, and RPC frameworks from scratch.",
        "Computer Networks", "Network Programming",
        ["POSIX Sockets", "epoll Multiplexing", "TCP Framing", "UDP Reliability", "RPC"],
        ["C", "Python", "Linux Sockets", "Concurrency", "Network Protocols"],
        "Intermediate", "MITx Synthetic Archive", "7 weeks", 7, "Free", 0, "2026-08-22", False, 4.8, 10500
    ),
    (
        "CS-NET-903", "Internet Routing, BGP, and Software-Defined Networking",
        "Examine intra-domain OSPF, inter-domain BGP peering policies, autonomous systems, OpenFlow control planes, and programmable P4 data planes.",
        "Computer Networks", "Routing & SDN",
        ["BGP", "OSPF", "Software-Defined Networking", "OpenFlow", "Autonomous Systems"],
        ["Mininet", "P4", "Network Simulation", "Python", "Routing Tables"],
        "Advanced", "Berkeley Synthetic OpenLab", "8 weeks", 8, "Free", 0, "2026-10-04", False, 4.8, 6200
    ),
    (
        "CS-NET-904", "Wireless Networks, 5G Cellular, and IoT Protocols",
        "Study Wi-Fi 802.11 MAC protocols, CSMA/CA collision avoidance, cellular handoffs, LoRaWAN, MQTT, and CoAP for low-power Internet of Things networks.",
        "Computer Networks", "Wireless & IoT",
        ["802.11 Wi-Fi", "5G Architecture", "MQTT", "CSMA/CA", "Spectrum Sharing"],
        ["IoT Protocols", "RF Basics", "Wireshark", "Python", "Embedded Networking"],
        "Intermediate", "Nordic Tech University", "6 weeks", 6, "Free", 0, "2026-07-30", False, 4.6, 5800
    ),
    (
        "CS-NET-905", "Content Delivery Networks, QUIC, and Modern Web Transport",
        "Analyze Anycast routing, edge caching, HTTP/2 multiplexing, QUIC 0-RTT handshakes over UDP, and adaptive bitrate video streaming.",
        "Computer Networks", "Web Transport & CDNs",
        ["QUIC", "HTTP/3", "Anycast", "CDN Caching", "Congestion Control"],
        ["TLS 1.3", "Networking", "Curl", "Wireshark", "Edge Architecture"],
        "Intermediate", "CloudNative Guild", "5 weeks", 5, "Paid", 49, "2026-11-01", False, 4.7, 7100
    ),
    (
        "CS-NET-906", "Enterprise Network Administration, VLANs, and Switching",
        "Configure Layer 2 VLAN trunks, Spanning Tree Protocol, DHCP, NAT, inter-VLAN routing, and diagnostic troubleshooting across enterprise topologies.",
        "Computer Networks", "Network Operations",
        ["VLANs", "Spanning Tree", "NAT & PAT", "DHCP", "Layer 2 Switching"],
        ["Cisco CLI", "Packet Tracer", "Subnetting", "Troubleshooting", "Switching"],
        "Beginner", "Pacific Computing Lab", "6 weeks", 6, "Paid", 59, "2026-09-16", False, 4.6, 13200
    ),
    (
        "CS-NET-907", "Cloud Networking, Service Mesh, and Envoy Proxy",
        "Architect virtual private clouds, transit gateways, L4/L7 load balancers, Envoy sidecar proxies, mTLS service meshes, and eBPF packet filtering.",
        "Computer Networks", "Cloud & eBPF Networking",
        ["Envoy Proxy", "Service Mesh", "eBPF", "VPC Peering", "mTLS"],
        ["Kubernetes", "Istio", "Cilium", "Linux Networking", "YAML"],
        "Advanced", "CloudNative Guild", "7 weeks", 7, "Paid", 79, "2026-11-12", False, 4.8, 6900
    ),
    (
        "CS-NET-908", "Distributed Multimedia, WebRTC, and Peer-to-Peer Systems",
        "Implement low-latency peer-to-peer audio/video streams with WebRTC, ICE/STUN/TURN NAT traversal, jitter buffers, and BitTorrent DHT overlays.",
        "Computer Networks", "P2P & Real-Time Media",
        ["WebRTC", "STUN/TURN", "Distributed Hash Tables", "NAT Traversal", "RTP"],
        ["JavaScript", "WebRTC", "UDP", "Networking", "Signaling Servers"],
        "Intermediate", "European CS Consortium", "6 weeks", 6, "Free", 0, "2026-08-29", False, 4.7, 5200
    ),
    (
        "CS-NET-909", "Network Simulation and Queueing Theory Performance Modeling",
        "Model packet loss, Little's Law, M/M/1 and M/G/1 queues, token bucket traffic shaping, and discrete-event network simulations in ns-3.",
        "Computer Networks", "Network Modeling",
        ["Queueing Theory", "Littles Law", "Traffic Shaping", "ns-3 Simulation", "Throughput Analysis"],
        ["ns-3", "C++", "Probability", "Python", "Performance Analysis"],
        "Advanced", "MITx Synthetic Archive", "6 weeks", 6, "Free", 0, "2026-06-28", False, 4.5, 3400
    ),
    (
        "CS-NET-910", "DNS Architecture, Anycast Resolution, and Internet Measurement",
        "Explore recursive and authoritative DNS resolution, DNSSEC validation, traceroute topology mapping, and active internet latency measurement platforms.",
        "Computer Networks", "Internet Infrastructure",
        ["DNSSEC", "Recursive Resolution", "BGP Looking Glass", "Traceroute", "Anycast"],
        ["BIND", "dig", "Linux", "Python", "Internet Measurement"],
        "Beginner", "OpenCS Institute", "4 weeks", 4, "Free", 0, "2026-10-21", False, 4.6, 4950
    ),

    # 10. Cloud Computing (10)
    (
        "CS-CLD-1001", "Cloud Computing Fundamentals: Compute, Storage, and Networking",
        "Understand virtualization, hypervisors, object storage, elastic compute, auto-scaling groups, multi-region availability zones, and cloud cost economics.",
        "Cloud Computing", "Cloud Foundations",
        ["Virtualization", "Object Storage", "Auto Scaling", "Availability Zones", "Cloud Economics"],
        ["AWS Basics", "Cloud Architecture", "Linux", "IAM", "Networking"],
        "Beginner", "OpenCS Institute", "5 weeks", 5, "Free", 0, "2026-09-07", True, 4.8, 28700
    ),
    (
        "CS-CLD-1002", "Containers, Docker Internals, and OCI Image Engineering",
        "Master Linux namespaces, cgroups, union filesystems, multi-stage Dockerfiles, container networking, and rootless container security best practices.",
        "Cloud Computing", "Containerization",
        ["Namespaces & Cgroups", "Multi-Stage Builds", "Container Networking", "Volumes", "OCI Images"],
        ["Docker", "Linux", "Shell Scripting", "Container Registry", "Compose"],
        "Beginner", "CloudNative Guild", "4 weeks", 4, "Free", 0, "2026-10-14", False, 4.8, 26400
    ),
    (
        "CS-CLD-1003", "Kubernetes Orchestration and Cloud-Native Operators",
        "Deploy and operate resilient workloads on Kubernetes covering Pods, Deployments, Services, Ingress, Helm charts, Horizontal Pod Autoscaling, and custom CRDs.",
        "Cloud Computing", "Container Orchestration",
        ["Kubernetes Architecture", "Helm Charts", "Ingress Controllers", "Autoscaling", "Custom Operators"],
        ["Kubernetes", "Helm", "YAML", "kubectl", "Go"],
        "Intermediate", "CloudNative Guild", "8 weeks", 8, "Paid", 79, "2026-11-08", True, 4.9, 21900
    ),
    (
        "CS-CLD-1004", "Infrastructure as Code with Terraform and Pulumi",
        "Provision reproducible multi-cloud infrastructure using declarative Terraform modules, remote state locking, drift detection, and policy-as-code checks.",
        "Cloud Computing", "Infrastructure as Code",
        ["Terraform State", "Reusable Modules", "Drift Detection", "Policy as Code", "GitOps"],
        ["Terraform", "Pulumi", "HCL", "CI/CD", "Cloud Provisioning"],
        "Intermediate", "Pacific Computing Lab", "6 weeks", 6, "Paid", 59, "2026-10-23", False, 4.8, 14200
    ),
    (
        "CS-CLD-1005", "Serverless Architectures, Event-Driven Functions, and FaaS",
        "Build scalable event-driven backends with serverless functions, cold-start mitigation, event buses, step-function workflows, and edge workers.",
        "Cloud Computing", "Serverless Systems",
        ["FaaS", "Cold Starts", "Event Buses", "Workflow Orchestration", "Edge Compute"],
        ["AWS Lambda", "TypeScript", "Python", "EventBridge", "Serverless"],
        "Intermediate", "OpenCS Institute", "5 weeks", 5, "Free", 0, "2026-09-24", False, 4.7, 11800
    ),
    (
        "CS-CLD-1006", "Distributed Cloud Systems: MapReduce, GFS, and Consistency",
        "Study seminal cloud systems papers including Google File System, MapReduce, Bigtable, Dynamo consistent hashing, and Chubby lock services.",
        "Cloud Computing", "Distributed Cloud Theory",
        ["Consistent Hashing", "Distributed Storage", "Fault Recovery", "Leader Election", "Quorum Reads"],
        ["Go", "Distributed Systems", "RPC", "System Design", "Algorithms"],
        "Advanced", "MITx Synthetic Archive", "10 weeks", 10, "Free", 0, "2026-10-06", True, 4.9, 13400
    ),
    (
        "CS-CLD-1007", "Site Reliability Engineering (SRE) and Chaos Engineering",
        "Practice error budgets, SLO/SLI design, incident command, automated runbooks, and controlled fault injection with Chaos Mesh to harden production clouds.",
        "Cloud Computing", "Reliability Engineering",
        ["Error Budgets", "SLI & SLO", "Chaos Engineering", "Incident Command", "Capacity Planning"],
        ["Prometheus", "Kubernetes", "Chaos Mesh", "Linux", "Python"],
        "Advanced", "CloudNative Guild", "6 weeks", 6, "Paid", 69, "2026-11-14", False, 4.8, 8100
    ),
    (
        "CS-CLD-1008", "Multi-Cloud Networking, Load Balancing, and Global Failover",
        "Design active-active multi-region architectures using global DNS traffic steering, anycast load balancers, cross-region replication, and disaster recovery drills.",
        "Cloud Computing", "Global Cloud Architecture",
        ["Active-Active Failover", "Global Load Balancing", "Disaster Recovery", "RTO & RPO", "Cross-Region Sync"],
        ["Terraform", "Cloud Networking", "DNS", "Architecture", "Resilience"],
        "Advanced", "Nordic Tech University", "6 weeks", 6, "Free", 0, "2026-08-11", False, 4.7, 5700
    ),
    (
        "CS-CLD-1009", "Cloud FinOps, Resource Optimization, and Green Computing",
        "Analyze cloud billing telemetry, right-size compute instances, utilize spot and preemptible fleets, and measure carbon-aware workload scheduling.",
        "Cloud Computing", "Cloud FinOps",
        ["Spot Instances", "Cost Allocation", "Autoscaling Efficiency", "Carbon-Aware Compute", "Tagging"],
        ["FinOps", "Cloud Billing", "Kubernetes", "Python", "Data Analysis"],
        "Beginner", "European CS Consortium", "4 weeks", 4, "Free", 0, "2026-07-20", False, 4.5, 4900
    ),
    (
        "CS-CLD-1010", "GitOps Deployment Pipelines with ArgoCD and Flux",
        "Implement pull-based continuous delivery in Kubernetes clusters using Git repositories as the single source of truth, progressive canary rollouts, and automated rollbacks.",
        "Cloud Computing", "GitOps",
        ["ArgoCD", "Progressive Delivery", "Canary Rollouts", "Reconciliation Loops", "Secret Sealing"],
        ["ArgoCD", "Kubernetes", "Git", "Kustomize", "Helm"],
        "Intermediate", "CloudNative Guild", "5 weeks", 5, "Paid", 49, "2026-11-20", False, 4.8, 7650
    ),

    # 11. Data Structures and Algorithms (10)
    (
        "CS-DSA-1101", "Data Structures Fundamentals: Arrays, Linked Lists, Stacks, and Queues",
        "Master foundational linear data structures, memory layout trade-offs, dynamic array amortized analysis, linked list manipulation, and deque applications.",
        "Data Structures and Algorithms", "Linear Data Structures",
        ["Dynamic Arrays", "Linked Lists", "Stacks & Queues", "Amortized Analysis", "Big-O Notation"],
        ["Python", "C++", "Java", "Complexity Analysis", "Problem Solving"],
        "Beginner", "OpenCS Institute", "6 weeks", 6, "Free", 0, "2026-09-03", True, 4.9, 45600
    ),
    (
        "CS-DSA-1102", "Trees, Heaps, Hash Tables, and Balanced Search Structures",
        "Implement binary search trees, AVL and Red-Black self-balancing trees, priority queues, binary heaps, tries, and collision-resistant hash tables.",
        "Data Structures and Algorithms", "Non-Linear Structures",
        ["Binary Search Trees", "AVL Trees", "Hash Tables", "Priority Queues", "Tries"],
        ["C++", "Python", "Recursion", "Pointer Manipulation", "Algorithms"],
        "Intermediate", "MITx Synthetic Archive", "8 weeks", 8, "Free", 0, "2026-09-19", True, 4.9, 32400
    ),
    (
        "CS-DSA-1103", "Graph Algorithms: Shortest Paths, Flows, and Spanning Trees",
        "Solve complex connectivity problems with BFS, DFS, Dijkstra, Bellman-Ford, Floyd-Warshall, Kruskal and Prim minimum spanning trees, and Ford-Fulkerson max flow.",
        "Data Structures and Algorithms", "Graph Algorithms",
        ["BFS & DFS", "Dijkstra Shortest Path", "Minimum Spanning Tree", "Network Flow", "Topological Sort"],
        ["Python", "C++", "Graph Theory", "Disjoint Set Union", "Algorithm Design"],
        "Intermediate", "Berkeley Synthetic OpenLab", "8 weeks", 8, "Free", 0, "2026-10-13", False, 4.9, 24100
    ),
    (
        "CS-DSA-1104", "Dynamic Programming, Greedy Choice, and Divide-and-Conquer",
        "Develop rigorous algorithmic intuition for overlapping subproblems, memoization, bottom-up tabulation, knapsack variants, edit distance, and greedy exchange proofs.",
        "Data Structures and Algorithms", "Algorithm Design Paradigms",
        ["Dynamic Programming", "Memoization", "Edit Distance", "Greedy Algorithms", "Divide and Conquer"],
        ["Python", "C++", "Recurrence Relations", "Optimization", "Coding Interviews"],
        "Intermediate", "Pacific Computing Lab", "8 weeks", 8, "Paid", 59, "2026-10-31", True, 4.8, 29700
    ),
    (
        "CS-DSA-1105", "Computational Complexity, NP-Completeness, and Approximation",
        "Explore Turing reducibility, P vs NP, Cook-Levin theorem, classic NP-complete reductions, and approximation algorithms for hard combinatorial problems.",
        "Data Structures and Algorithms", "Complexity Theory",
        ["P vs NP", "Polynomial Reductions", "SAT", "Approximation Ratios", "Intractability"],
        ["Discrete Math", "Formal Proofs", "Algorithm Analysis", "Python", "Theory"],
        "Advanced", "MITx Synthetic Archive", "8 weeks", 8, "Free", 0, "2026-08-16", False, 4.8, 9100
    ),
    (
        "CS-DSA-1106", "String Algorithms, Suffix Arrays, and Pattern Matching",
        "Implement Knuth-Morris-Pratt, Rabin-Karp rolling hashes, Aho-Corasick multi-pattern matching, suffix trees, Burrows-Wheeler transform, and fuzzy Levenshtein search.",
        "Data Structures and Algorithms", "String Processing",
        ["KMP Matching", "Suffix Arrays", "Rabin-Karp", "Levenshtein Distance", "Tries"],
        ["C++", "Python", "Bioinformatics Strings", "Text Indexing", "Algorithms"],
        "Advanced", "Nordic Tech University", "6 weeks", 6, "Free", 0, "2026-09-21", False, 4.7, 6400
    ),
    (
        "CS-DSA-1107", "Randomized Algorithms and Probabilistic Data Structures",
        "Design Bloom filters, HyperLogLog cardinality estimators, Count-Min sketches, skip lists, randomized quicksort, and Monte Carlo primality tests.",
        "Data Structures and Algorithms", "Randomized Algorithms",
        ["Bloom Filters", "HyperLogLog", "Skip Lists", "Count-Min Sketch", "Streaming Sketches"],
        ["Python", "Go", "Probability", "Hashing", "Systems Algorithms"],
        "Advanced", "Berkeley Synthetic OpenLab", "6 weeks", 6, "Free", 0, "2026-11-04", False, 4.8, 7300
    ),
    (
        "CS-DSA-1108", "Competitive Programming and Algorithmic Problem Solving",
        "Practice segment trees, Fenwick binary indexed trees, heavy-light decomposition, bitmask DP, and fast I/O under timed contest constraints.",
        "Data Structures and Algorithms", "Competitive Algorithms",
        ["Segment Trees", "Fenwick Trees", "Bitmask DP", "Binary Lifting", "Range Queries"],
        ["C++", "Algorithms", "Debugging", "Discrete Math", "Optimization"],
        "Advanced", "Pacific Computing Lab", "10 weeks", 10, "Paid", 49, "2026-08-02", False, 4.7, 11500
    ),
    (
        "CS-DSA-1109", "Computational Geometry and Spatial Indexing Structures",
        "Implement convex hulls, sweep-line segment intersection, Voronoi diagrams, Delaunay triangulation, quadtrees, and k-d trees for spatial queries.",
        "Data Structures and Algorithms", "Computational Geometry",
        ["Convex Hull", "k-d Trees", "Quadtrees", "Voronoi Diagrams", "Sweep Line"],
        ["C++", "Python", "Geometry", "Spatial Search", "Linear Algebra"],
        "Intermediate", "European CS Consortium", "6 weeks", 6, "Free", 0, "2026-07-09", False, 4.6, 4800
    ),
    (
        "CS-DSA-1110", "Sorting, Searching, and External Memory Algorithms",
        "Compare mergesort, quicksort, heapsort, radix sort, binary search variants, and cache-oblivious external merge sort for datasets exceeding RAM.",
        "Data Structures and Algorithms", "Sorting & Searching",
        ["Quicksort", "Mergesort", "Radix Sort", "Binary Search", "External Sorting"],
        ["Python", "C", "Cache Locality", "Asymptotic Analysis", "Benchmarking"],
        "Beginner", "OpenCS Institute", "4 weeks", 4, "Free", 0, "2026-10-17", False, 4.7, 18900
    ),

    # 12. Operating Systems (10)
    (
        "CS-OS-1201", "Operating Systems Principles: Processes, Threads, and Scheduling",
        "Understand OS kernel architecture, system calls, process control blocks, context switching, preemptive CPU scheduling algorithms, and POSIX multithreading.",
        "Operating Systems", "OS Foundations",
        ["Processes & Threads", "CPU Scheduling", "System Calls", "Context Switching", "Kernel Mode"],
        ["C", "Linux", "POSIX Threads", "Assembly Basics", "Systems Programming"],
        "Intermediate", "OpenCS Institute", "8 weeks", 8, "Free", 0, "2026-09-13", True, 4.9, 24300
    ),
    (
        "CS-OS-1202", "Memory Management, Virtual Memory, and Paging Systems",
        "Explore address translation, multi-level page tables, TLB caching, demand paging, page replacement policies, copy-on-write, and slab kernel allocators.",
        "Operating Systems", "Virtual Memory",
        ["Page Tables", "TLB", "Page Replacement", "Memory Allocators", "Virtual Addressing"],
        ["C", "OS Internals", "Memory Profiling", "Linux", "Hardware Architecture"],
        "Intermediate", "MITx Synthetic Archive", "7 weeks", 7, "Free", 0, "2026-08-25", False, 4.8, 13600
    ),
    (
        "CS-OS-1203", "Concurrency, Synchronization, Locks, and Lock-Free Programming",
        "Solve race conditions and deadlocks using mutexes, semaphores, condition variables, read-write locks, memory barriers, and atomic compare-and-swap algorithms.",
        "Operating Systems", "Concurrency Control",
        ["Mutexes & Semaphores", "Deadlock Avoidance", "Memory Barriers", "Lock-Free Queues", "Atomics"],
        ["C++", "Rust", "Pthreads", "Concurrency", "Formal Reasoning"],
        "Advanced", "Berkeley Synthetic OpenLab", "8 weeks", 8, "Free", 0, "2026-10-27", True, 4.9, 14900
    ),
    (
        "CS-OS-1204", "File Systems, Storage Drivers, and I/O Subsystems",
        "Design persistent file systems featuring inodes, directory indexing, journaling crash consistency, RAID striping, NVMe queues, and FUSE user-space file systems.",
        "Operating Systems", "Storage & File Systems",
        ["Inodes", "Journaling", "FUSE", "NVMe I/O", "Disk Scheduling"],
        ["C", "Linux Kernel", "FUSE", "Storage Systems", "Debugging"],
        "Advanced", "Nordic Tech University", "8 weeks", 8, "Free", 0, "2026-09-06", False, 4.7, 7100
    ),
    (
        "CS-OS-1205", "Linux Kernel Development and Device Drivers",
        "Write and load Linux kernel modules, handle hardware interrupts, work with char/block device interfaces, and trace kernel execution with ftrace and eBPF.",
        "Operating Systems", "Kernel Engineering",
        ["Kernel Modules", "Interrupt Handling", "Device Drivers", "eBPF", "procfs & sysfs"],
        ["C", "Linux Kernel", "QEMU", "GDB", "Makefiles"],
        "Advanced", "Pacific Computing Lab", "10 weeks", 10, "Paid", 89, "2026-11-15", False, 4.8, 8400
    ),
    (
        "CS-OS-1206", "Linux Shell, Process Automation, and Systems Administration",
        "Gain fluency in Bash scripting, pipes, regex text streams, systemd services, process signals, cron scheduling, and Linux permissions.",
        "Operating Systems", "Unix & Shell Tools",
        ["Bash Scripting", "Pipelines", "systemd", "File Permissions", "Process Signals"],
        ["Bash", "Linux", "sed & awk", "systemd", "CLI Productivity"],
        "Beginner", "OpenCS Institute", "4 weeks", 4, "Free", 0, "2026-10-01", False, 4.8, 31200
    ),
    (
        "CS-OS-1207", "Virtualization, Hypervisors, and MicroVMs",
        "Examine hardware-assisted virtualization with Intel VT-x/AMD-V, QEMU/KVM hypervisors, virtio paravirtualized drivers, and lightweight Firecracker microVMs.",
        "Operating Systems", "Virtualization",
        ["KVM Hypervisor", "VT-x", "Virtio", "MicroVMs", "Live Migration"],
        ["C", "Rust", "QEMU", "KVM", "Linux"],
        "Advanced", "CloudNative Guild", "7 weeks", 7, "Paid", 69, "2026-10-19", False, 4.7, 5600
    ),
    (
        "CS-OS-1208", "Real-Time Operating Systems and Embedded Firmware",
        "Build deterministic embedded software using FreeRTOS, priority inheritance, rate-monotonic scheduling, DMA transfers, and hardware timer interrupts.",
        "Operating Systems", "Real-Time & Embedded OS",
        ["FreeRTOS", "Priority Inheritance", "Real-Time Scheduling", "Interrupt Latency", "DMA"],
        ["C", "FreeRTOS", "ARM Cortex", "Embedded Systems", "Oscilloscope Debugging"],
        "Intermediate", "European CS Consortium", "7 weeks", 7, "Paid", 59, "2026-08-14", False, 4.7, 6800
    ),
    (
        "CS-OS-1209", "Distributed Operating Systems and Microkernel Architecture",
        "Compare monolithic kernels and seL4-style microkernels, capability-based security, fast IPC message passing, and distributed shared memory abstractions.",
        "Operating Systems", "OS Architecture",
        ["Microkernels", "Capability Security", "IPC", "seL4", "Distributed OS"],
        ["C", "Rust", "Systems Architecture", "IPC", "Verification"],
        "Advanced", "MITx Synthetic Archive", "8 weeks", 8, "Free", 0, "2026-07-23", False, 4.6, 4300
    ),
    (
        "CS-OS-1210", "Computer Architecture Interface: ISA, Pipelining, and Caches",
        "Bridge hardware and operating systems through RISC-V instruction sets, CPU pipelining hazards, branch prediction, cache coherency, and virtual memory traps.",
        "Operating Systems", "Hardware-OS Interface",
        ["RISC-V ISA", "CPU Pipelining", "Cache Coherency", "Branch Prediction", "Trap Handling"],
        ["RISC-V", "C", "Computer Architecture", "Assembly", "Simulation"],
        "Beginner", "OpenCS Institute", "6 weeks", 6, "Free", 0, "2026-11-10", False, 4.8, 15900
    ),
]

RELEVANCE_JUDGMENTS = [
    {
        "query_id": "Q01",
        "query": "machine learning neural networks",
        "description": "Core machine learning and deep neural network architectures",
        "relevant_ids": ["CS-ML-302", "CS-ML-301", "CS-ML-307", "CS-ML-306", "CS-ML-305", "CS-AI-104", "CS-AI-103", "CS-ML-309"]
    },
    {
        "query_id": "Q02",
        "query": "inverted index tfidf cosine similarity",
        "description": "Information retrieval ranking models and text indexing",
        "relevant_ids": ["CS-AI-106", "CS-DS-209", "CS-DB-808", "CS-ML-308"]
    },
    {
        "query_id": "Q03",
        "query": "kubernetes docker containers cloud",
        "description": "Container orchestration and cloud-native infrastructure",
        "relevant_ids": ["CS-CLD-1003", "CS-CLD-1002", "CS-CLD-1010", "CS-SEC-406", "CS-CLD-1007", "CS-NET-907", "CS-ML-305"]
    },
    {
        "query_id": "Q04",
        "query": "cryptography public key security",
        "description": "Applied cryptography, PKI, and privacy-preserving protocols",
        "relevant_ids": ["CS-SEC-402", "CS-SEC-409", "CS-SEC-401", "CS-WEB-609", "CS-MOB-706"]
    },
    {
        "query_id": "Q05",
        "query": "sql postgresql database indexing",
        "description": "Relational database engines, indexing, and analytical SQL",
        "relevant_ids": ["CS-DB-806", "CS-DB-801", "CS-DB-802", "CS-DS-207", "CS-DB-810", "CS-DB-809"]
    },
    {
        "query_id": "Q06",
        "query": "react typescript frontend web",
        "description": "Modern TypeScript and React frontend engineering",
        "relevant_ids": ["CS-WEB-603", "CS-WEB-602", "CS-WEB-610", "CS-WEB-601", "CS-MOB-703"]
    },
    {
        "query_id": "Q07",
        "query": "graph algorithms shortest path dijkstra",
        "description": "Graph traversal, shortest paths, and network analysis",
        "relevant_ids": ["CS-DSA-1103", "CS-DSA-1102", "CS-DS-208", "CS-DSA-1108"]
    },
    {
        "query_id": "Q08",
        "query": "linux kernel virtual memory concurrency",
        "description": "Operating systems internals, memory paging, and synchronization",
        "relevant_ids": ["CS-OS-1201", "CS-OS-1202", "CS-OS-1203", "CS-OS-1205", "CS-OS-1204", "CS-OS-1209"]
    },
    {
        "query_id": "Q09",
        "query": "android kotlin ios swift mobile",
        "description": "Native mobile application development on Android and iOS",
        "relevant_ids": ["CS-MOB-701", "CS-MOB-702", "CS-MOB-703", "CS-MOB-704", "CS-MOB-707"]
    },
    {
        "query_id": "Q10",
        "query": "tcp ip networking wireshark routing",
        "description": "Internet protocols, packet capture analysis, and routing",
        "relevant_ids": ["CS-NET-901", "CS-NET-902", "CS-NET-903", "CS-SEC-404", "CS-NET-906"]
    },
    {
        "query_id": "Q11",
        "query": "microservices distributed systems architecture",
        "description": "Scalable distributed systems, consensus, and microservices",
        "relevant_ids": ["CS-SE-503", "CS-CLD-1006", "CS-DB-805", "CS-SE-509", "CS-CLD-1008"]
    },
    {
        "query_id": "Q12",
        "query": "pandas python data science statistics",
        "description": "Data wrangling, exploratory analysis, and statistical inference",
        "relevant_ids": ["CS-DS-201", "CS-DS-202", "CS-DS-205", "CS-DS-206", "CS-DS-209"]
    },
    {
        "query_id": "Q13",
        "query": "dynamic programming trees recursion",
        "description": "Algorithm design paradigms and tree data structures",
        "relevant_ids": ["CS-DSA-1104", "CS-DSA-1102", "CS-DSA-1108", "CS-DSA-1101"]
    },
    {
        "query_id": "Q14",
        "query": "natural language processing transformers llm",
        "description": "NLP, attention transformers, and generative language models",
        "relevant_ids": ["CS-AI-103", "CS-AI-109", "CS-DS-209", "CS-AI-106"]
    },
    {
        "query_id": "Q15",
        "query": "owasp web security penetration testing",
        "description": "Application security, SQL injection, XSS, and ethical hacking",
        "relevant_ids": ["CS-SEC-403", "CS-WEB-609", "CS-SEC-401", "CS-SEC-405", "CS-MOB-706"]
    },
]


def build_dataset():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    courses = []
    for spec in COURSE_SPECS:
        (
            cid, title, desc, cat, subcat, topics, skills,
            diff, provider, dur, dur_weeks, price, price_amt,
            added_at, rec, rating, enrolled
        ) = spec
        courses.append({
            "course_id": cid,
            "title": title,
            "description": desc,
            "category": cat,
            "subcategory": subcat,
            "topics": topics,
            "skills": skills,
            "difficulty": diff,
            "provider": provider,
            "duration": dur,
            "duration_weeks": dur_weeks,
            "price": price,
            "price_amount": price_amt,
            "course_url": f"https://example.edu/synthetic-catalog/{cid.lower()}",
            "is_synthetic": True,
            "added_at": added_at,
            "recommended": rec,
            "rating": rating,
            "enrolled_students": enrolled,
        })

    # Write JSON
    json_path = DATA_DIR / "courses.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "dataset_name": "Course Finder Synthetic Computer Science Catalog",
                "is_synthetic": True,
                "notice": "Synthetic academic course dataset constructed for Information Retrieval demonstration. External URLs use reserved example.edu identifiers.",
                "total_courses": len(courses),
                "courses": courses,
            },
            f,
            indent=2,
        )

    # Write CSV
    csv_path = DATA_DIR / "courses.csv"
    fieldnames = [
        "course_id", "title", "description", "category", "subcategory",
        "topics", "skills", "difficulty", "provider", "duration",
        "duration_weeks", "price", "price_amount", "course_url",
        "is_synthetic", "added_at", "recommended", "rating", "enrolled_students"
    ]
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for c in courses:
            row = dict(c)
            row["topics"] = "; ".join(c["topics"])
            row["skills"] = "; ".join(c["skills"])
            writer.writerow(row)

    # Write Relevance Judgments
    rel_path = DATA_DIR / "relevance_judgments.json"
    with open(rel_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "description": "Expert relevance judgments across 15 benchmark Computer Science search queries",
                "queries": RELEVANCE_JUDGMENTS,
            },
            f,
            indent=2,
        )

    print(f"Generated {len(courses)} courses in {json_path} & {csv_path}, and {len(RELEVANCE_JUDGMENTS)} benchmark queries in {rel_path}.")


if __name__ == "__main__":
    build_dataset()
