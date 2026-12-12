"""Writes data/questions_sample.csv (hand-written sample questions). Real banks come from CSV upload."""
import csv, os, sys
ML = ["ai-engineer", "data-scientist", "machine-learning-engineer"]
Q = [  # (roles, topic_id, question, correct, wrong1, wrong2, wrong3, explanation)
 (ML, "ml-python", "Which Python data type is immutable?", "tuple", "list", "dict", "set", "Tuples cannot be changed after creation."),
 (ML, "ml-python", "What does len([1, 2, 3]) return?", "3", "2", "4", "Error", "len counts the items."),
 (ML, "ml-numpy", "What is the main object in NumPy?", "ndarray", "DataFrame", "Series", "tensor", "NumPy arrays are called ndarray."),
 (ML, "ml-numpy", "Which function creates an array of zeros?", "np.zeros", "np.empty_list", "np.null", "np.blank", "np.zeros(shape) fills with 0."),
 (ML, "ml-pandas", "Which structure is a 2D labelled table in pandas?", "DataFrame", "Series", "ndarray", "Index", "A DataFrame has rows and columns."),
 (ML, "ml-pandas", "Which method shows the first rows of a DataFrame?", "head()", "top()", "first_rows()", "peek()", "head() defaults to 5 rows."),
 (ML, "ml-supervised", "Predicting house prices is which kind of task?", "Regression", "Classification", "Clustering", "Dimensionality reduction", "A continuous target means regression."),
 (ML, "ml-supervised", "Supervised learning needs what in the training data?", "Labels", "No data", "Only images", "Only text", "Labelled examples teach the model."),
 (["data-scientist"], "ds-statistics", "What is the median of 1, 3, 3, 6, 7, 8, 9?", "6", "3", "5.3", "7", "The middle value of the sorted list is 6."),
 (["data-scientist"], "ds-sql", "Which SQL clause groups rows for aggregates?", "GROUP BY", "ORDER BY", "WHERE", "LIMIT", "GROUP BY makes one row per group."),
 (["data-scientist"], "ds-ab-testing", "A small p-value usually means what?", "Result is unlikely under the null hypothesis", "The null hypothesis is surely true", "The sample is too big", "The effect is large", "It measures evidence against the null."),
 (["ai-engineer"], "ai-prompt-engineering", "What does few-shot prompting add to a prompt?", "A few worked examples", "More model weights", "A database", "A new GPU", "Examples show the model the format you want."),
 (["ai-engineer"], "ml-rag", "What does RAG stand for?", "Retrieval-Augmented Generation", "Random Answer Generator", "Recursive Agent Graph", "Ranked Attention Gate", "It adds retrieved documents to the prompt."),
 (["ai-engineer"], "ml-vectordb", "A vector database mainly stores and searches what?", "Embeddings", "Images only", "Passwords", "Log files", "Similarity search over embedding vectors."),
 (["frontend-developer"], "html-basics", "Which tag creates a hyperlink?", "<a>", "<link>", "<href>", "<url>", "The anchor tag <a> with href."),
 (["frontend-developer"], "html-semantic", "Which is a semantic HTML element?", "<article>", "<div>", "<span>", "<b>", "<article> describes its meaning."),
 (["frontend-developer"], "css-box-model", "In the CSS box model, what is outside the border?", "Margin", "Padding", "Content", "Outline text", "Order: content, padding, border, margin."),
 (["frontend-developer"], "js-basics", "Which keyword declares a block-scoped variable that can change?", "let", "var only", "const", "static", "let is block-scoped and reassignable."),
 (["frontend-developer"], "react-hooks", "Which hook adds state to a function component?", "useState", "useRoute", "useClass", "useData", "useState returns [value, setValue]."),
 (["backend-developer"], "rest-api-design", "Which HTTP method is normally used to create a resource?", "POST", "GET", "HEAD", "TRACE", "POST creates; GET reads."),
 (["backend-developer"], "sql-basics", "Which SQL statement reads rows?", "SELECT", "INSERT", "DROP", "ALTER", "SELECT queries data."),
 (["backend-developer"], "auth-basics", "How should passwords be stored?", "As salted hashes", "In plain text", "Base64 encoded", "In cookies", "Hashing with salt protects against leaks."),
 (["backend-developer"], "caching", "What is the main goal of caching?", "Faster repeated reads", "More disk use", "Stronger passwords", "Smaller code", "Cache stores results to avoid recomputing."),
 (["full-stack-developer"], "fs-git", "Which command saves staged changes to history?", "git commit", "git push", "git clone", "git stash drop", "Commit records a snapshot locally."),
 (["full-stack-developer"], "fs-rest", "What status code means 'Not Found'?", "404", "200", "500", "301", "404 means the resource is missing."),
 (["full-stack-developer"], "fs-js", "What does JSON stand for?", "JavaScript Object Notation", "Java Standard Object Name", "JavaScript Online Network", "Joint Script Object Node", "A text format for data."),
 (["app-developer"], "mob-dart", "Flutter apps are written in which language?", "Dart", "Swift", "Kotlin", "Ruby", "Dart is Flutter's language."),
 (["app-developer"], "mob-kotlin", "Kotlin is the preferred language for which platform?", "Android", "iOS", "Windows Phone", "watchOS only", "Google recommends Kotlin for Android."),
 (["app-developer"], "mob-swift", "Swift is mainly used to build apps for?", "Apple platforms", "Android", "Linux servers only", "Web browsers", "iOS, macOS and more."),
 (["game-developer"], "gd-unity", "Unity scripts are mostly written in?", "C#", "Python", "PHP", "Go", "Unity uses C#."),
 (["game-developer"], "gd-design", "A game loop repeatedly does what?", "Updates state and draws frames", "Only loads assets", "Only plays music", "Compiles code", "Input, update, render, repeat."),
 (["game-developer"], "gd-3d-math", "A vector in a game often represents?", "Position or direction", "A save file", "A texture format", "A sound clip", "Vectors describe positions and directions."),
 (["data-engineer"], "de-etl", "ETL stands for?", "Extract, Transform, Load", "Edit, Test, Launch", "Export, Track, Log", "Encode, Tune, Learn", "Move data into a target system."),
 (["data-engineer"], "de-warehouse", "A data warehouse is mainly designed for?", "Analytics queries", "Game rendering", "Image editing", "Email", "Warehouses store structured data for reporting."),
 (["data-engineer"], "de-kafka", "Apache Kafka is mainly used for?", "Streaming events", "Drawing charts", "Editing video", "Writing documents", "A distributed event log."),
 (["software-tester-qa"], "qa-testing-fundamentals", "What is the main goal of software testing?", "Find defects and reduce risk", "Prove there are zero bugs", "Write more code", "Replace developers", "Testing cannot prove absence of bugs."),
 (["software-tester-qa"], "qa-test-types", "Testing that checks small units of code is called?", "Unit testing", "Load testing", "Smoke testing", "Usability testing", "Unit tests cover single functions."),
 (["software-tester-qa"], "qa-bug-tracking", "A good bug report should include?", "Steps to reproduce", "Only the word 'broken'", "Blame", "Source code of the app", "Clear steps help developers fix it."),
 (["devops-engineer"], "dev-linux", "Which Linux command lists files?", "ls", "cd", "rm", "cat", "ls lists directory contents."),
 (["devops-engineer"], "dev-docker", "A Docker image is?", "A read-only template for containers", "A running VM", "A cloud region", "A Git branch", "Containers run from images."),
 (["devops-engineer"], "dev-terraform", "Terraform is used for?", "Infrastructure as code", "Image editing", "Unit testing", "Chat", "You describe infrastructure in files."),
 (["cloud-engineer"], "cloud-iaas-paas-saas", "Which model gives you virtual machines to manage?", "IaaS", "SaaS", "PaaS", "DaaS only", "IaaS = infrastructure as a service."),
 (["cloud-engineer"], "cloud-fundamentals", "A key benefit of cloud computing is?", "Pay for what you use", "No internet needed", "Fixed hardware only", "No security needed", "On-demand, pay-as-you-go."),
 (["cloud-engineer"], "cloud-storage", "Which AWS service is object storage?", "S3", "EC2", "Lambda", "VPC", "S3 stores objects in buckets."),
 (["cybersecurity-analyst"], "sec-owasp", "OWASP is best known for?", "Top 10 web security risks", "A programming language", "A cloud provider", "A VPN product", "The OWASP Top 10 list."),
 (["cybersecurity-analyst"], "sec-sqli", "What best prevents SQL injection?", "Parameterized queries", "Longer passwords", "Bigger servers", "Hiding the login page", "Never build SQL by joining user input."),
 (["cybersecurity-analyst"], "sec-networking", "Which port does HTTPS use by default?", "443", "80", "22", "25", "HTTPS uses 443."),
 (["python-developer"], "py-basics", "Which keyword defines a function in Python?", "def", "func", "function", "define", "Functions start with def."),
 (["python-developer"], "py-structures", "Which structure stores key-value pairs?", "dict", "list", "tuple", "set", "A dictionary maps keys to values."),
 (["python-developer"], "py-oop", "What does __init__ do in a class?", "Initializes a new object", "Deletes an object", "Imports a module", "Prints the object", "It runs when an object is created."),
 (["java-developer"], "jv-basics", "Which method is the entry point of a Java program?", "main", "start", "run", "init", "public static void main(String[] args)."),
 (["java-developer"], "jv-oop", "Which keyword is used for class inheritance?", "extends", "inherits", "super", "import", "class B extends A."),
 (["java-developer"], "jv-collections", "Which collection does not allow duplicates?", "HashSet", "ArrayList", "LinkedList", "Vector", "A Set holds unique elements."),
 (["data-analyst"], "da-sql", "Which SQL clause filters rows before grouping?", "WHERE", "HAVING", "ORDER BY", "LIMIT", "WHERE filters rows; HAVING filters groups."),
 (["data-analyst"], "da-excel", "Which Excel feature summarizes large data quickly?", "PivotTable", "Merge cells", "Freeze panes", "Spell check", "PivotTables group and total data."),
 (["data-analyst"], "da-stats", "Which measure is least affected by outliers?", "Median", "Mean", "Range", "Sum", "The median ignores extreme values."),
 (["database-administrator"], "dba-design", "What is the goal of normalization?", "Reduce data redundancy", "Increase redundancy", "Encrypt data", "Speed up the network", "Each fact is stored once."),
 (["database-administrator"], "dba-backup", "Why should you test restoring backups?", "To be sure the backup really works", "To delete old data", "To increase storage", "To change passwords", "An untested backup may not restore."),
 (["database-administrator"], "dba-indexing", "What is the main benefit of an index?", "Faster reads", "Automatic backup", "Less disk space", "Stronger passwords", "Indexes speed up lookups."),
 (["ui-ux-designer"], "ux-fundamentals", "What does UX stand for?", "User Experience", "User Extension", "Unified Exchange", "Universal Export", "How a person feels using a product."),
 (["ui-ux-designer"], "ux-wireframes", "A wireframe is what?", "A low-fidelity layout of a screen", "A final colored design", "Source code", "A marketing plan", "It shows structure, not style."),
 (["ui-ux-designer"], "ux-usability", "Usability testing mainly checks what?", "How easily real users complete tasks", "Server speed", "Code quality", "Search ranking", "Watch users try real tasks."),
 (["network-engineer"], "ne-osi", "How many layers does the OSI model have?", "7", "5", "4", "9", "Physical to Application, 7 layers."),
 (["network-engineer"], "ne-subnetting", "What is the subnet mask of 192.168.1.0/24?", "255.255.255.0", "255.255.0.0", "255.0.0.0", "255.255.255.252", "/24 means 24 network bits."),
 (["network-engineer"], "ne-dns", "What does DNS mainly do?", "Translates domain names to IP addresses", "Encrypts traffic", "Assigns MAC addresses", "Blocks viruses", "It is the internet's phone book."),
 (["technical-support-engineer"], "ts-troubleshooting", "What is the first step in troubleshooting?", "Identify and understand the problem", "Reinstall the OS", "Escalate immediately", "Replace hardware", "Know the problem before fixing it."),
 (["technical-support-engineer"], "ts-ticketing", "What is a ticket in a support system?", "A record of a user's issue", "A software license", "A hardware part", "A password", "Tickets track each request."),
 (["technical-support-engineer"], "ts-security", "What does MFA mean?", "Using more than one proof of identity", "Multiple file access", "Main firewall app", "Managed file archive", "Multi-factor authentication."),
]
rows = []
for roles, topic, q, ok, a, b, c, ex in Q:
    for role in roles:
        opts = [a, b, c]
        pos = len(rows) % 4
        opts.insert(pos, ok)
        rows.append([role, topic, q, *opts, "ABCD"[pos], ex])
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "questions_sample.csv")
with open(out, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["role", "topic_id", "question", "option_a", "option_b", "option_c", "option_d", "correct", "explanation"])
    w.writerows(rows)
print(len(rows), "questions written")
