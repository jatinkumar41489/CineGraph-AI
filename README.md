# 🎬 CineGraph AI

**A GraphRAG movie chatbot built with Neo4j, Pinecone and Groq.**

Ask about movie stories, cast, directors and release years in English, Hindi or Hinglish. CineGraph AI combines a knowledge graph (for facts and relationships) with vector search (for plots), then answers from the retrieved data.

## 📑 Contents

[Problem](#-problem-it-solves) · [Features](#-features) · [RAG and GraphRAG](#-rag-and-graphrag-in-this-project) · [Architecture](#-architecture) · [Tech Stack](#️-tech-stack) · [Dataset](#-dataset) · [Setup](#️-setup) · [Usage](#-usage) · [Troubleshooting](#-troubleshooting)

## ❓ Problem It Solves

Finding movie information with keyword search or a plain chatbot has limits:

| Problem | How CineGraph AI handles it |
|---|---|
| A general LLM can make up cast, directors or plots | Movie answers are built from database results |
| Vector search alone is weak at counts, lists and relationships | Neo4j answers them with Cypher queries |
| A graph alone cannot search plots by meaning | Pinecone runs semantic search over plot text |
| Different movies can share a title | Each movie is identified by title and year |
| Users misspell titles or mix Hindi and English | Fuzzy title matching and Hinglish support |

## ✨ Features

### Search and retrieval
- **Three retrieval tools:** `movie_tool` (a named movie), `graph_tool` (counts, lists, relationships) and `vector_tool` (plot themes).
- **LLM query planner:** picks the tool or tools for each question.
- **Parallel execution:** runs multiple tool calls at the same time.
- **Fuzzy matching:** handles spelling mistakes and asks you to choose when unsure.
- **Full story mode:** returns the complete plot from the CSV when you ask for it.

### Conversation
- **Follow-ups:** remembers the active movie and up to 5 recent exchanges.
- **Multilingual:** English, Hindi (Devanagari) and Hinglish.
- **Translation:** say "in Hindi" to translate the previous answer.
- **General chat:** also answers simple non-movie questions.

### Reliability and safety
- **Read-only Cypher:** generated queries are validated before they run.
- **Query retry:** a failed Cypher query is corrected and retried once.
- **Fallbacks:** shows database results if the LLM summary fails.
- **Rate-limit handling:** short Groq limits are waited out where possible.
- **Caching:** 10-minute cache for responses, tool results and title lookups.

### Data management
- **Incremental ingestion:** uploads only the vectors and movies that are missing.
- **Pagination and export:** 50 records per page, with CSV export for larger results.
- **Relationship repair mode:** audits cast, director and genre links against the CSV (dry run by default).

## 🔗 RAG and GraphRAG in This Project

**RAG** (Retrieval-Augmented Generation) means: first fetch relevant data, then let the LLM answer using it.

### What is Neo4j and why use it?

Neo4j is a **graph database**. It stores things as nodes and their connections as relationships. Movie data is full of connections (who acted in what, who directed what), so it fits well.

### 🕸️ What is a Graph Database?

A graph database stores data as nodes (things) and relationships (the connections between them) instead of rows and tables. This makes connected questions, such as who worked with whom, easy to answer. This project uses Neo4j.

How it looks after it is built

Run this query in Neo4j to see the graph:

cypher
MATCH (n)
OPTIONAL MATCH (n)-[r]->(m)
RETURN n, r, m;

In these screenshots, 🟢 green nodes are movies, 🟤 olive nodes are people and 🔵 blue nodes are genres.

<img width="1178" height="594" alt="neo4j-graph-1" src="https://github.com/user-attachments/assets/4b5ac2d1-2054-4cd4-b386-2dbf5d023f52" />

<img width="1175" height="592" alt="neo4j-graph-2" src="https://github.com/user-attachments/assets/8a932316-c294-4ce6-ab68-687d8cb9fa3b" />
<img width="1178" height="591" alt="neo4j-graph-3" src="https://github.com/user-attachments/assets/2ec41314-a6c3-4b38-85c0-c20931f37582" />
<img width="1172" height="587" alt="neo4j-graph-4" src="https://github.com/user-attachments/assets/125001ee-7ad5-436f-b494-9e2990c68b95" />
<img width="1182" height="582" alt="Neo4j5" src="https://github.com/user-attachments/assets/b8239068-657e-42e1-9cda-008b763e2c1c" />

### Knowledge graph

A small sample of the graph, using real records from the dataset (not every cast member is shown):

<img width="2400" height="1680" alt="knowledge-graph" src="https://github.com/user-attachments/assets/7d0bb800-d6d2-4417-89d5-0cc48f00303a" />


```mermaid
%%{init: {'themeVariables': {'lineColor': '#8b5cf6', 'fontSize': '15px'}, 'flowchart': {'curve': 'basis'}}}%%
flowchart LR
    RS(("👤 Ramesh<br/>Sippy")) -- DIRECTED --> SH(("🎬 Sholay<br/>1975"))
    YC(("👤 Yash<br/>Chopra")) -- DIRECTED --> DE(("🎬 Deewaar<br/>1975"))
    CB(("👤 Chandra<br/>Barot")) -- DIRECTED --> DO(("🎬 Don<br/>1978"))
    RK(("👤 Raj<br/>Khosla")) -- DIRECTED --> DS(("🎬 Dostana<br/>1980"))

    AB(("⭐ Amitabh<br/>Bachchan")) -- ACTED_IN --> SH & DE & DO & DS
    DH(("👤 Dharmendra")) -- ACTED_IN --> SH
    SK(("👤 Shashi<br/>Kapoor")) -- ACTED_IN --> DE
    ZA(("👤 Zeenat<br/>Aman")) -- ACTED_IN --> DO & DS
    PR(("👤 Pran")) -- ACTED_IN --> DO & DS

    SH -- HAS_GENRE --> G1(("🎭 drama, action,<br/>romance"))
    DE -- HAS_GENRE --> G2(("🎭 drama"))
    DO -- HAS_GENRE --> G3(("🎭 action"))

    classDef movie fill:#f59e0b,stroke:#fff,stroke-width:3px,color:#111
    classDef person fill:#3b82f6,stroke:#fff,stroke-width:3px,color:#fff
    classDef star fill:#ec4899,stroke:#fff,stroke-width:4px,color:#fff
    classDef genre fill:#10b981,stroke:#fff,stroke-width:3px,color:#111
    class SH,DE,DO,DS movie
    class RS,YC,CB,RK,DH,SK,ZA,PR person
    class AB star
    class G1,G2,G3 genre
```

🟠 Movie  🔵 Person  🩷 Shared actor in this example  🟢 Genre

One actor connects many movies, so questions about relationships become simple graph queries:

```cypher
MATCH (a:Person {name: "Amitabh Bachchan"})-[:ACTED_IN]->(m:Movie)
RETURN m.title, m.releaseYear
ORDER BY m.releaseYear
```

### What is a Cypher query?

**Cypher** is the query language of Neo4j, much like SQL for table databases. It describes the pattern you are looking for: `( )` is a node and `-[ ]->` is a relationship.

Question: *"Which movies has Amitabh Bachchan acted in?"*

```cypher
MATCH (p:Person {name: "Amitabh Bachchan"})-[:ACTED_IN]->(m:Movie)
RETURN m.title, m.releaseYear
ORDER BY m.releaseYear
```

| Part | Meaning |
|---|---|
| `MATCH` | Find this pattern in the graph |
| `(p:Person {name: ...})` | A person node with this name |
| `-[:ACTED_IN]->` | Follow the "acted in" connection |
| `(m:Movie)` | The movie it points to |
| `RETURN` | What to show in the result |
| `ORDER BY` | How to sort it |

In this project the LLM writes Cypher for counts, lists and relationship questions. Only read queries are allowed to run.

## 📊 Data & Retrieval

The project uses the `wiki_movie_plots_deduped.csv` dataset as its movie information source.

The application combines:

- Structured movie relationships stored in Neo4j.
- Semantic vector representations stored in Pinecone.
- Contextual retrieval and response generation using Groq and LangChain.

### Where the retrieval happens

```mermaid
%%{init: {'themeVariables': {'lineColor': '#8b5cf6', 'fontSize': '15px'}, 'flowchart': {'curve': 'basis'}}}%%
flowchart TD
    Q(["Question"]) --> PL["LLM planner"]
    subgraph RAG["Normal RAG: search by meaning"]
        V["retrieve_plot()"] --> P[("Pinecone<br/>plot chunks")]
    end
    subgraph GRAPH["GraphRAG: search by connections"]
        C["graph_tool / resolve_movie()"] --> N[("Neo4j<br/>knowledge graph")]
    end
    PL -- vector_tool --> V
    PL -- graph_tool --> C
    PL -- movie_tool --> C
    C -- "movie_tool: verified title + year" --> V
    P --> E["Evidence"]
    N --> E
    E --> A(["Answer: LLM or direct formatting"])
    style RAG fill:#3b82f622,stroke:#3b82f6,stroke-width:2px
    style GRAPH fill:#10b98122,stroke:#10b981,stroke-width:2px
    classDef io fill:#f59e0b,stroke:#b45309,color:#111
    classDef ai fill:#8b5cf6,stroke:#5b21b6,color:#fff
    classDef db fill:#3b82f6,stroke:#1e40af,color:#fff
    class Q,A io
    class PL ai
    class P,N db
```

| | Normal RAG | GraphRAG |
|---|---|---|
| Database | Pinecone | Neo4j |
| How it retrieves | Finds plot chunks with similar meaning | Runs a Cypher query on nodes and relationships |
| Good for | Stories, themes, scenes | Cast, director, counts, lists |
| Weak at | Counting and complete lists | Searching plot text by meaning |
| In the code | `retrieve_plot()` | `graph_tool`, `resolve_movie()` |

### How normal RAG works here

1. The question is turned into an embedding.
2. Pinecone returns the closest plot chunks (7 by default, up to 15).
3. For a named movie, the search is filtered by title and year.
4. The chunks are given to the LLM as evidence.

### How GraphRAG works here

1. For counts and lists, the LLM planner writes a Cypher query.
2. The query is checked to be read-only.
3. Neo4j returns the matching records.
4. The records become the evidence for the answer.

### Where both connect: `movie_tool`

Example: **"Story of Sholay, and its director and cast"**

1. Neo4j confirms the movie and year, and returns director, cast and genre.
2. That title and year are used to filter the plot search in Pinecone.
3. Both results are combined into one piece of evidence.
4. The answer is produced from it.

This is the **hybrid** part: the graph finds the right movie and its connections, and vector search brings its story.

## 🧠 Architecture

### Data ingestion

```mermaid
%%{init: {'themeVariables': {'lineColor': '#8b5cf6', 'fontSize': '15px'}, 'flowchart': {'curve': 'basis'}}}%%
flowchart LR
    CSV[("Movie CSV")] --> F["Filter: first 1000<br/>Bollywood movies"]
    F --> C["Split plots into chunks<br/>400 chars, 50 overlap"]
    C --> E["MiniLM embeddings"]
    E --> P[("Pinecone")]
    F --> G["Extract movie, cast,<br/>director, genre"]
    G --> N[("Neo4j")]
    classDef io fill:#f59e0b,stroke:#b45309,color:#111
    classDef ai fill:#8b5cf6,stroke:#5b21b6,color:#fff
    classDef db fill:#3b82f6,stroke:#1e40af,color:#fff
    class CSV io
    class E ai
    class P,N db
    classDef step fill:#14b8a6,stroke:#0f766e,color:#fff
    class F,C,G step
```

**What happens, step by step:**

1. **Load:** the CSV is read and the first 1000 Bollywood rows are selected.
2. **Chunk:** long plots are split into pieces of up to 400 characters. Neighbouring pieces can overlap by up to 50 characters, so context is not lost at the edges.
3. **Embed:** `all-MiniLM-L6-v2` turns each chunk into a list of 384 numbers that represents its meaning.
4. **Store vectors:** chunks go to Pinecone with their movie details. Each has a fixed ID, so existing chunks are not uploaded again.
5. **Build the graph:** movies, people and genres become Neo4j nodes, joined by relationships.
6. **Verify:** the app checks for missing data and saves the status in `.ingestion_state.json`.

### Question answering

```mermaid
%%{init: {'themeVariables': {'lineColor': '#8b5cf6', 'fontSize': '15px'}, 'flowchart': {'curve': 'basis'}}}%%
flowchart TD
    U(["User question"]) --> CA{"Cached?"}
    CA -- Yes --> A(["Answer"])
    CA -- No --> PL["Query planner<br/>(Groq LLM)"]
    PL -- "General / unclear" --> A
    PL -- "Movie question" --> R{"Choose tools"}
    R --> MT["movie_tool"]
    R --> GT["graph_tool"]
    R --> VT["vector_tool"]
    MT --> N[("Neo4j")]
    MT --> P[("Pinecone")]
    GT --> N
    VT --> P
    N --> EV["Retrieved evidence"]
    P --> EV
    EV --> S{"Summary needed?"}
    S -- Yes --> LLM["Grounded answer<br/>(Groq LLM)"]
    S -- No --> FM["Direct formatting"]
    LLM --> A
    FM --> A
    classDef io fill:#f59e0b,stroke:#b45309,color:#111
    classDef ai fill:#8b5cf6,stroke:#5b21b6,color:#fff
    classDef db fill:#3b82f6,stroke:#1e40af,color:#fff
    class U,A io
    class PL,LLM ai
    class N,P db
    classDef tool fill:#10b981,stroke:#047857,color:#fff
    classDef choice fill:#ec4899,stroke:#9d174d,color:#fff
    class MT,GT,VT tool
    class CA,R,S choice
```

**What happens, step by step:**

1. **Cache check:** a recently answered question with the same context is returned immediately.
2. **Planning:** the Groq LLM decides whether it is a general, unclear or movie question.
3. **Tool selection:** for movie questions, it picks one or more tools (up to 5 calls).
4. **Retrieval:** facts come from Neo4j and plot text from Pinecone.
5. **Answer:** the LLM writes a reply from that evidence. Simple results and lists can be formatted directly, without a second LLM call.
6. **Memory:** the question, answer and active movie are kept for follow-ups.

| Tool | Used for | Example question | Data source |
|---|---|---|---|
| `movie_tool` | One named movie: story, cast, director | "Story of Don" | Neo4j + Pinecone |
| `graph_tool` | Counts, lists, relationships | "Count of Amitabh Bachchan movies" | Neo4j |
| `vector_tool` | Themes and scenes across movies | "Movies about two friends" | Pinecone |

**Why two databases?** Neo4j is good at exact facts such as "who acted with whom". Pinecone is good at finding text with a similar meaning, even when the words differ.

**How to read the graph:** circles are *nodes* (things) and arrows are *relationships* (how they connect).

| Node | Properties | Example |
|---|---|---|
| `Movie` | `movieKey`, `title`, `releaseYear`, `origin`, `wikiPage` | `don::1978` |
| `Person` | `name` | Amitabh Bachchan |
| `Genre` | `name` | action |

| Relationship | Meaning |
|---|---|
| `(Person)-[:ACTED_IN]->(Movie)` | This person acted in the movie |
| `(Person)-[:DIRECTED]->(Movie)` | This person directed the movie |
| `(Movie)-[:HAS_GENRE]->(Genre)` | The movie belongs to this genre |

A `Person` node is shared, so one actor appears only once however many movies they are in. Genre text from the CSV is stored as written, so `drama, action, romance` is a single genre node.

## 🛠️ Tech Stack

| Technology | Purpose |
|---|---|
| Python 3.10+ | Core language |
| LangChain | LLM and retrieval orchestration |
| Groq (`openai/gpt-oss-20b`) | LLM |
| Neo4j Aura | Graph database |
| Pinecone | Vector database |
| `all-MiniLM-L6-v2` | Text embeddings |

## 📥 Dataset

This project uses **Wikipedia Movie Plots** from Kaggle.

**👉 [Download the dataset](https://www.kaggle.com/datasets/jrobischon/wikipedia-movie-plots)**

1. Sign in to Kaggle and download the dataset.
2. Extract the ZIP file.
3. Put `wiki_movie_plots_deduped.csv` in the project root, next to `main.py`.

> **Note:** The app currently loads only the first **1000 Bollywood movies** in the file, so answers and counts are limited to that subset.

## ⚙️ Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/cinegraph-ai.git
cd cinegraph-ai
```

### 2. Create a virtual environment

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux / macOS
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Add your credentials

Create a `.env` file in the project root:

```env
GROQ_API_KEY=your_groq_api_key

NEO4J_URI=your_neo4j_uri
NEO4J_USERNAME=your_neo4j_username
NEO4J_PASSWORD=your_neo4j_password
NEO4J_DATABASE=neo4j

PINECONE_API_KEY=your_pinecone_api_key
PINECONE_INDEX_NAME=movie-graphrag-local
```

Optionally, set `NEO4J_READ_USERNAME` and `NEO4J_READ_PASSWORD` to run chat queries with a read-only database user.

### 5. Create the Pinecone index (one time)

```bash
python create_index.py
```

### 6. Run the chatbot

```bash
python main.py
```

The first run takes longer because it loads the data into Pinecone and Neo4j.

## 💬 Usage

```text
Tell me about Don (1978)
Who directed Sholay?
Dostana ki kahani batao
Give me all movies released after 1947
```

| Command | Action |
|---|---|
| `/more` | Next page of results |
| `/page 2` | Jump to a page |
| `/standalone <question>` | Ask without previous context |
| `exit`, `quit`, `q` | Close the chatbot |

## 🩺 Troubleshooting

| Issue | What to check |
|---|---|
| Pinecone index not found | Run `create_index.py`, and keep `PINECONE_INDEX_NAME=movie-graphrag-local` |
| CSV not found warning | The CSV must be in the folder you run `main.py` from |
| Neo4j connection error | Check the URI, username and password, and that the Aura instance is running |
| Groq quota message | The token limit was reached; wait and try again |
| First start is slow | The embedding model is downloaded and data is uploaded |

## 📂 Project Structure

```text
cinegraph-ai/
│
├── ui/                              # Streamlit frontend / user interface
│   └── app_1.py                     # Main chatbot interface
│
├── scripts/                         # Manual execution scripts
│   └── run_ingestion.py             # Runs the data ingestion process
│
├── ingestion/                       # Handles movie dataset ingestion
│   ├── loader.py                    # Loads and coordinates ingestion
│   ├── vector_ingest.py             # Stores movie plot embeddings in Pinecone
│   └── graph_ingest.py              # Creates Movie, Person and Genre graph data in Neo4j
│
├── rag/                             # Retrieval Augmented Generation components
│   ├── vector_store.py              # Initializes embedding model and Pinecone connection
│   ├── retriever.py                 # Retrieves relevant movie plot chunks
│   └── vector_tool.py               # Provides semantic search functionality
│
├── graph_rag/                       # Knowledge graph operations
│   ├── connection.py                # Connects the application to Neo4j
│   ├── resolver.py                  # Resolves movie titles and release years
│   ├── cypher_guard.py              # Validates and controls Cypher queries
│   └── graph_tool.py                # Retrieves structured movie information from Neo4j
│
├── hybrid/                          # Combines graph and vector retrieval
│   └── movie_tool.py                # Retrieves movie details and plot information
│
├── llm/                             # LLM and query processing components
│   ├── model.py                     # Initializes the Groq LLM
│   ├── planner.py                   # Decides which tools should handle a query
│   ├── answer.py                    # Generates the final response using retrieved context
│   └── rewriter.py                  # Rewrites and improves user queries
│
├── chat/                            # Chatbot conversation management
│   ├── service.py                   # Main chatbot processing and orchestration
│   ├── memory.py                    # Maintains conversation history and context
│   └── language.py                  # Detects and handles response language
│
├── utils/                           # Reusable helper functions
│   ├── cache.py                     # Manages response caching
│   └── formatting.py                # Formats chatbot responses
│
├── data/                            # Project dataset
│   └── wiki_movie_plots_deduped.csv # Movie dataset used for ingestion
│
├── .env                             # Stores API keys and database credentials
├── .ingestion_state.json            # Tracks ingestion progress/state
├── requirements.txt                 # Lists required Python dependencies
├── create_index.py                  # Creates the Pinecone vector index
├── questions.txt                    # Contains sample questions for testing
├── check_csv.py                     # Checks and validates the CSV dataset
└── README.md                        # Project documentation and setup instructions
```

## 🔐 Security

Never commit your `.env` file. Add this to `.gitignore`:

```gitignore
.env
.venv/
wiki_movie_plots_deduped.csv
.ingestion_state.json
query_results/
neo4j_relationship_*
```

## 🔮 Future Enhancements

- Movie recommendation based on user preferences.
- Advanced graph-based movie discovery.
- More detailed movie relationship exploration.
- Expanded multilingual capabilities.
- Improved conversational memory.
- Deployment as a publicly accessible AI application.

## 👨‍💻 Author

**Jatin Gound**, AI & Machine Learning Enthusiast

---

⭐ If you find this project useful, consider starring the repository!
