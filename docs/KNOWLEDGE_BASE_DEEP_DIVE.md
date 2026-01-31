# Knowledge Base Service - Deep Dive Tecnico

Una guida tecnica completa che esplora in profondità ogni aspetto del Knowledge Base Service, dalla teoria matematica agli aspetti implementativi pratici.

**Implementazione**: Il servizio è costruito utilizzando **LangChain** per la gestione di embeddings, vector store, e document processing, garantendo un'architettura standardizzata e facilmente estendibile.

---

## Introduzione: Il Problema dell'Allucinazione

I modelli linguistici di grandi dimensioni sono straordinari nella loro capacità di generare testo coerente e apparentemente informato. Ma hanno un limite fondamentale: la loro conoscenza è congelata al momento dell'addestramento. Se il modello è stato addestrato su dati fino a settembre 2023, non sa nulla di ciò che è successo dopo. Non conosce i documenti interni della tua azienda. Non ha accesso alle tue basi dati proprietarie.

Peggio ancora, quando gli chiedi qualcosa che non sa, spesso non ammette semplicemente la sua ignoranza. Invece, "allucina" - inventa informazioni che sembrano plausibili ma sono completamente false. Questo comportamento rende i modelli linguistici inaffidabili per molte applicazioni pratiche dove l'accuratezza è critica.

Il Knowledge Base Service risolve questo problema implementando Retrieval Augmented Generation, una tecnica che combina la potenza generativa dei modelli linguistici con la precisione della ricerca in database documentali. Invece di chiedere al modello di rispondere basandosi solo sulla sua conoscenza interna, gli forniamo informazioni rilevanti recuperate da una base di documenti verificati. Il modello può quindi basare la sua risposta su questi fatti concreti invece di dover "indovinare".

---

## I Fondamenti Matematici: Vector Embeddings

### Cos'è un Embedding?

Per capire come funziona il Knowledge Base, dobbiamo prima capire il concetto di embedding. Un embedding è una rappresentazione numerica del significato di un testo. Immagina di poter convertire una frase come "Il gatto dorme sul divano" in un punto in uno spazio multidimensionale, dove frasi con significati simili sono vicine tra loro.

Matematicamente, un embedding è un vettore - una lista ordinata di numeri. Il nostro sistema utilizza il modello `sentence-transformers/all-MiniLM-L6-v2`, che genera embedding di 384 dimensioni. Questo significa che ogni pezzo di testo viene convertito in un punto in uno spazio a 384 dimensioni.

```python
testo = "Il prodotto X costa 99 euro"
embedding = [0.023, -0.145, 0.892, ..., 0.234]  # 384 numeri
```

Questi numeri non sono casuali. Sono il risultato di una rete neurale profonda che ha "imparato" a catturare il significato semantico del testo. La bellezza degli embedding è che preservano relazioni semantiche: parole o frasi simili per significato hanno embedding simili nello spazio vettoriale.

### La Geometria del Significato

Lo spazio degli embedding ha proprietà geometriche affascinanti. La distanza tra due vettori rappresenta quanto sono semanticamente distanti i testi corrispondenti. Ci sono diverse metriche di distanza che possiamo usare:

**Distanza Euclidea**: La classica distanza "in linea retta" tra due punti. Se abbiamo due vettori A e B, la distanza euclidea è:

```
d(A,B) = √(Σ(Ai - Bi)²)
```

**Similarità Coseno**: Questa è la metrica che utilizziamo nel nostro sistema. Invece di misurare la distanza assoluta, misura l'angolo tra i vettori. Due vettori che puntano nella stessa direzione hanno similarità coseno di 1, anche se hanno magnitudini diverse. Vettori ortogonali (perpendicolari) hanno similarità 0. La formula è:

```
cos(θ) = (A·B) / (||A|| ||B||)
```

Dove A·B è il prodotto scalare e ||A|| è la norma (lunghezza) del vettore.

La ragione per cui preferiamo la similarità coseno è che normalizza rispetto alla lunghezza del vettore. Per i testi, ci interessa il contenuto semantico (la "direzione" del vettore) più che la lunghezza assoluta del documento (la "magnitudine" del vettore).

### Il Modello di Embedding: HuggingFaceEmbeddings (LangChain)

**Il servizio utilizza HuggingFaceEmbeddings di LangChain**, che wrappa il modello sentence-transformers `all-MiniLM-L6-v2`. Questa astrazione di LangChain fornisce un'interfaccia unificata e coerente con gli altri componenti dell'ecosistema, permettendo di cambiare facilmente il modello di embedding senza modificare il codice del servizio.

Il modello `all-MiniLM-L6-v2` è basato su BERT ma ottimizzato specificamente per generare embedding a livello di frase. BERT standard è ottimo per comprendere il contesto, ma i suoi output non sono direttamente utilizzabili come embedding di similarità semantica.

Sentence-BERT risolve questo problema usando un'architettura siamese: due reti identiche processano due frasi diverse, e il modello viene addestrato a produrre embedding simili per frasi con significato simile e embedding distanti per frasi con significati diversi.

Il modello è stato addestrato su enormi dataset di coppie di frasi con annotazioni di similarità. Durante l'addestramento, la rete ha "imparato" a comprimere il significato di una frase in quei 384 numeri in modo che le proprietà semantiche siano preservate nello spazio vettoriale.

La scelta di `all-MiniLM-L6-v2` è un compromesso tra qualità e velocità. Esistono modelli più grandi che producono embedding di qualità superiore, ma richiedono più risorse computazionali. MiniLM è abbastanza piccolo da essere veloce anche su CPU, ma abbastanza potente da catturare bene il significato semantico per la maggior parte delle applicazioni.

**Vantaggi dell'uso di HuggingFaceEmbeddings**:
- Interfaccia standardizzata (`embed_documents()`, `embed_query()`)
- Gestione automatica del batching
- Normalizzazione embeddings integrata
- Facile swap con altri modelli di embedding supportati da LangChain

---

## Il Processo di Ingestione dei Documenti

### Step 1: Chunking Intelligente con RecursiveCharacterTextSplitter

Quando un documento viene caricato nel Knowledge Base, la prima sfida è come dividerlo in pezzi più piccoli. I modelli linguistici hanno limiti sulla lunghezza del contesto che possono processare. GPT-3.5 può gestire circa 4000 token, GPT-4 può arrivare a 32000, ma inserire un intero manuale di 100 pagine nel contesto è impossibile. Anche se fosse tecnicamente possibile, sarebbe incredibilmente costoso in termini di token processati.

La soluzione è dividere il documento in "chunk" - pezzi più piccoli e gestibili. Ma come facciamo questa divisione? Non possiamo semplicemente tagliare ogni 500 caratteri, perché rischieremmo di spezzare frasi o paragrafi a metà, perdendo contesto importante.

**Il servizio utilizza RecursiveCharacterTextSplitter di LangChain**, un splitter intelligente che implementa una strategia multi-livello gerarchica:

1. **Priorità ai confini naturali**: Prima tenta di dividere il testo a livello di paragrafi (doppi a capo `\n\n`). Se un paragrafo è troppo piccolo, viene combinato con il successivo. Se è troppo grande, viene ulteriormente suddiviso.

2. **Fallback a livello di frase**: Se non ci sono paragrafi chiari, divide a livello di frasi, cercando punti, esclamativi o interrogativi seguiti da spazi (`. `, `! `, `? `).

3. **Fallback a singolo newline**: Prova a dividere su singoli a capo (`\n`) se le frasi sono troppo lunghe.

4. **Fallback a spazi**: Divide su spazi semplici (` `) se necessario.

5. **Fallback a caratteri**: Solo come ultima risorsa, se una frase è enormemente lunga, divide rigidamente ogni 500 caratteri.

6. **Overlap tra chunk**: Questo è un dettaglio cruciale gestito automaticamente da RecursiveCharacterTextSplitter. Ogni chunk include non solo il suo contenuto principale, ma anche le ultime 50 parole del chunk precedente (`chunk_overlap=50`). Questo overlap assicura che non perdiamo contesto ai confini tra chunk. Se una frase importante comincia alla fine di un chunk e finisce all'inizio del successivo, grazie all'overlap questa frase completa apparirà in almeno uno dei due chunk.

```python
# Configurazione RecursiveCharacterTextSplitter (LangChain)
from langchain.text_splitter import RecursiveCharacterTextSplitter

splitter = RecursiveCharacterTextSplitter(
    chunk_size=512,           # Dimensione target del chunk
    chunk_overlap=50,         # Overlap tra chunk consecutivi
    separators=["\n\n", "\n", ". ", " ", ""],  # Gerarchia di separatori
    keep_separator=True       # Mantieni i separatori nel testo
)

chunks = splitter.split_text(document_text)

# Esempio output:
# chunk_1 = "...prima parte del documento... importante concetto qui"
# chunk_2 = "importante concetto qui ...seconda parte del documento..."
#                    ^-- overlap automatico --^
```

**Vantaggi di RecursiveCharacterTextSplitter**:
- Algoritmo gerarchico deterministico e ben testato
- Configurazione dichiarativa (chunk_size, overlap, separators)
- Supporto per metadata per ogni chunk
- Integrazione nativa con Document loaders di LangChain

### Step 2: Metadata Enrichment

Ogni chunk non è solo testo grezzo. È arricchito con metadata che forniscono contesto:

```json
{
  "text": "Il prodotto X include funzionalità di tracking...",
  "document_id": "doc_1250b1ba228a",
  "document_title": "Manuale Prodotto X",
  "document_type": "text",
  "chunk_index": 0,
  "chunk_id": "7b8e9f2a-3c4d-5e6f-7a8b-9c0d1e2f3a4b",
  "tags": ["prodotti", "manuali"],
  "created_at": "2026-01-22T18:59:12.713086"
}
```

Questi metadata sono fondamentali per diverse ragioni:

- **Tracciabilità**: Possiamo sempre risalire al documento originale
- **Filtering**: Possiamo limitare le ricerche solo a documenti di certi tipi o con certi tag
- **Context**: Il modello linguistico riceve non solo il chunk di testo, ma anche informazioni su cosa sia quel chunk
- **Auditing**: Sappiamo esattamente quando e da dove proviene ogni informazione

### Step 3: Generazione degli Embedding con HuggingFaceEmbeddings

Ogni chunk passa attraverso **HuggingFaceEmbeddings di LangChain** per ottenere il suo embedding. Questo è un processo computazionalmente intensivo:

```python
# LangChain implementation
from langchain_community.embeddings import HuggingFaceEmbeddings

# Inizializza embeddings (configurazione ottimizzata)
embeddings = HuggingFaceEmbeddings(
    model_name='sentence-transformers/all-MiniLM-L6-v2',
    model_kwargs={'device': 'cpu'},
    encode_kwargs={
        'normalize_embeddings': True,  # Normalizza per cosine similarity
        'batch_size': 32               # Batch processing automatico
    }
)

# Genera embeddings per i chunks (batching automatico)
texts = ["chunk1", "chunk2", ..., "chunkN"]
vectors = embeddings.embed_documents(texts)
# vectors[0] = [0.023, -0.145, ..., 0.234]  # 384 dimensioni, normalizzato
```

**HuggingFaceEmbeddings gestisce automaticamente il batch processing**. Invece di processare un chunk alla volta, ne processa 32 contemporaneamente. Questo sfrutta meglio il parallelismo delle GPU (se disponibili) o delle CPU moderne, ed è gestito internamente da LangChain senza dover scrivere codice di batching manuale.

Su CPU, generare l'embedding di un singolo chunk richiede circa 20-50ms. Con batch processing automatico di LangChain, possiamo generare 32 embedding in circa 100-150ms invece di 640-1600ms che richiederebbe processarli uno alla volta. Per un documento con 100 chunk, questo significa la differenza tra 2 secondi e 50 secondi.

Gli embedding generati sono normalizzati automaticamente (`normalize_embeddings=True`), il che significa che hanno tutti lunghezza 1. Questo è importante per la similarità coseno: con vettori normalizzati, il prodotto scalare (dot product) è equivalente alla similarità coseno, rendendo i calcoli più veloci.

**API Differenza tra Documents e Query**:
```python
# Per embeddare multipli documenti (batch)
doc_vectors = embeddings.embed_documents(["doc1", "doc2", "doc3"])

# Per embeddare una singola query (ottimizzato diversamente)
query_vector = embeddings.embed_query("user query text")
```

LangChain distingue tra embed_documents() ed embed_query() perché alcuni modelli hanno ottimizzazioni specifiche per query vs documenti.

### Step 4: Memorizzazione in Qdrant tramite QdrantVectorStore

Qui inizia la parte veramente interessante. Gli embedding, insieme ai loro metadata, vengono memorizzati in Qdrant attraverso **QdrantVectorStore di LangChain**, l'integrazione nativa che astrae la complessità delle API Qdrant fornendo un'interfaccia Python pulita e coerente.

```python
from langchain_community.vectorstores import Qdrant
from langchain.docstore.document import Document
from qdrant_client import QdrantClient

# Inizializza Qdrant client
client = QdrantClient(url="http://localhost:6333")

# Inizializza QdrantVectorStore (LangChain)
vectorstore = Qdrant(
    client=client,
    collection_name="chatbot_knowledge",
    embeddings=embeddings  # HuggingFaceEmbeddings instance
)

# Aggiungi documenti (automaticamente: embedding + storage + metadata mapping)
documents = [
    Document(page_content=chunk_text, metadata=chunk_metadata)
    for chunk_text, chunk_metadata in chunks_with_metadata
]
vectorstore.add_documents(documents)
```

**Vantaggi di QdrantVectorStore**:
- **Gestione automatica embeddings**: Chiama automaticamente `embeddings.embed_documents()`
- **Batching automatico**: Inserisce vettori in batch per efficienza
- **Retry logic integrata**: Gestisce errori temporanei di rete
- **Metadata mapping**: Converte automaticamente metadata Python in payload Qdrant
- **Interfaccia unificata**: Stesso codice funziona con altri vector stores (Pinecone, Weaviate, etc.)

Ma prima di entrare nei dettagli di Qdrant, è importante capire perché abbiamo bisogno di un database specializzato.

---

## Qdrant: Il Database Vettoriale

### Il Problema della Ricerca ad Alta Dimensionalità

Immagina di dover cercare il punto più vicino a un punto query in uno spazio bidimensionale. È facile: calcoli la distanza da tutti i punti e prendi il minimo. Con pochi punti, è velocissimo.

Ma cosa succede con 384 dimensioni e milioni di punti? Calcolare la distanza da ogni punto diventa proibitivo. Se abbiamo un milione di documenti, ognuno diviso in 10 chunk, abbiamo 10 milioni di vettori. Calcolare la distanza coseno da 10 milioni di vettori a 384 dimensioni per ogni query richiederebbe secondi, rendendo il sistema inutilizzabile.

Questo è il problema della "curse of dimensionality". In spazi ad alta dimensionalità, le tecniche tradizionali di indexing (come B-trees) non funzionano bene. Tutti i punti tendono a essere "equidistanti" dal punto query, rendendo difficile distinguere quali sono veramente vicini.

### HNSW: Hierarchical Navigable Small World

Qdrant utilizza un algoritmo chiamato HNSW per risolvere questo problema. HNSW costruisce un grafo multi-livello dove ogni nodo rappresenta un vettore, e gli archi connettono vettori vicini tra loro.

Pensa all'HNSW come a una rete autostradale gerarchica:

- **Livello 0**: Strade locali che connettono tutti i punti ai loro vicini immediati
- **Livello 1**: Strade provinciali che connettono punti più distanti, ma saltando alcuni punti intermedi
- **Livello 2**: Autostrade che connettono solo hub importanti, saltando la maggior parte dei punti
- **Livello 3+**: Superstrade che connettono solo i mega-hub più importanti

Quando cerchiamo il vettore più vicino a una query:

1. Iniziamo dal livello più alto (superstrade)
2. Ci muoviamo rapidamente verso la regione generale dello spazio dove si trovano i candidati migliori
3. Scendiamo di un livello (autostrade) e raffiniamo la ricerca
4. Continuiamo a scendere di livello, raffinando progressivamente
5. Al livello 0 (strade locali), eseguiamo una ricerca locale dettagliata

Questo approccio riduce la complessità da O(N) a O(log N), dove N è il numero di vettori. Invece di confrontare con 10 milioni di vettori, ne confrontiamo forse solo con qualche migliaio, ottenendo comunque risultati quasi ottimali.

La "navigabilità" dell'HNSW deriva dal fatto che il grafo ha proprietà di "small world": anche in grandi dataset, è possibile raggiungere qualsiasi nodo da qualsiasi altro nodo con un numero relativamente piccolo di salti. È lo stesso principio dei "sei gradi di separazione" nelle reti sociali.

### Parametri di Configurazione HNSW

Qdrant espone diversi parametri per tunare l'HNSW:

```json
{
  "hnsw_config": {
    "m": 16,                    // Numero di connessioni per nodo
    "ef_construct": 100,        // Parametro per la costruzione dell'indice
    "full_scan_threshold": 10000,
    "max_indexing_threads": 0,
    "on_disk": false
  }
}
```

**m (numero di connessioni)**: Ogni nodo nel grafo è connesso a `m` altri nodi. Un valore più alto significa più connessioni, che migliorano l'accuratezza della ricerca ma aumentano l'uso di memoria e il tempo di costruzione. `m=16` è un buon compromesso per la maggior parte delle applicazioni.

**ef_construct**: Controlla quanto accuratamente viene costruito il grafo. Durante la costruzione, per ogni nuovo nodo, l'algoritmo esplora `ef_construct` candidati per trovare i migliori vicini. Un valore più alto produce un indice di qualità superiore ma richiede più tempo. `ef_construct=100` è appropriato per dataset di medie dimensioni.

**full_scan_threshold**: Se il numero totale di vettori è inferiore a questa soglia, Qdrant non costruisce l'indice HNSW e usa invece una ricerca brute-force. Per dataset piccoli, la ricerca esatta è abbastanza veloce e non vale la pena costruire un indice complesso. `10000` è un buon valore: con meno di 10000 vettori, la ricerca esatta è ancora ragionevole.

**on_disk**: Se `true`, l'indice HNSW viene memorizzato su disco invece che in RAM. Questo permette di gestire dataset enormi che non entrerebbero in memoria, al costo di performance più basse. Per il nostro uso caso, manteniamo tutto in memoria per massime performance.

### L'Optimizer Configuration: Il Cuore del Problema

Quando abbiamo inizialmente configurato Qdrant, ci siamo scontrati con un comportamento inaspettato: i vettori venivano inseriti correttamente nel database, ma le ricerche non restituivano risultati. Guardando lo stato della collection tramite l'API:

```json
{
  "points_count": 1,
  "indexed_vectors_count": 0,
  "optimizer_status": "ok"
}
```

Un punto inserito, ma zero vettori indicizzati! Il problema stava nell'`optimizer_config`:

```json
{
  "optimizer_config": {
    "deleted_threshold": 0.2,
    "vacuum_min_vector_number": 1000,
    "indexing_threshold": 10000,    // ← Il colpevole!
    "max_segment_size": null,
    "memmap_threshold": null,
    "max_optimization_threads": null
  }
}
```

### Indexing Threshold: Perché Esistono i Vettori Non Indicizzati

Per capire il problema, dobbiamo capire come Qdrant gestisce internamente i dati. Qdrant divide i vettori in "segmenti". Quando inserisci nuovi vettori, inizialmente finiscono in segmenti non indicizzati, memorizzati in una struttura dati semplice e veloce da scrivere.

La costruzione dell'indice HNSW è costosa. Richiede calcolare distanze tra molti vettori, decidere le connessioni ottimali, e costruire la struttura del grafo multi-livello. Se costruissimo l'indice per ogni singolo vettore inserito, passeremmo più tempo a costruire indici che a fare ricerche utili.

La soluzione di Qdrant è l'indicizzazione lazy: i vettori vengono inizialmente inseriti velocemente in segmenti non indicizzati. Quando il numero di vettori non indicizzati raggiunge l'`indexing_threshold`, Qdrant triggera automaticamente il processo di indicizzazione, costruendo l'indice HNSW per quel segmento.

Con `indexing_threshold=10000`, significa che Qdrant non costruirà l'indice finché non ci sono almeno 10000 vettori non indicizzati. Questo è ottimizzato per grandi dataset in produzione dove inserisci milioni di documenti in bulk. Ma per sviluppo e testing, dove magari hai solo pochi documenti, è un problema: i tuoi vettori sono nel database ma non indicizzati, quindi le ricerche non li trovano!

### La Nostra Soluzione: Indexing Threshold Dinamico

Per risolvere questo problema, abbiamo configurato la collection con `indexing_threshold=1`:

```python
from qdrant_client.models import OptimizersConfigDiff

client.create_collection(
    collection_name="chatbot_knowledge",
    vectors_config=VectorParams(
        size=384,
        distance=Distance.COSINE,
    ),
    optimizers_config=OptimizersConfigDiff(
        indexing_threshold=1,  # Indicizza immediatamente
    ),
)
```

Con questa configurazione, non appena inseriamo anche un solo vettore, viene triggerato il processo di indicizzazione. Questo ha ovviamente un overhead: se inserisci 1000 documenti uno alla volta, costruirai 1000 indici separati invece di un singolo indice grande. Ma per il nostro caso d'uso, dove inseriamo documenti occasionalmente e vogliamo che siano immediatamente ricercabili, è il compromesso giusto.

In produzione, se prevediamo batch insert di molti documenti, potremmo aumentare temporaneamente la threshold:

```python
# Prima del batch insert
client.update_collection(
    collection_name="chatbot_knowledge",
    optimizers_config=OptimizersConfigDiff(indexing_threshold=1000)
)

# Inserisci 5000 documenti...

# Forza l'indicizzazione
client.update_collection(
    collection_name="chatbot_knowledge",
    optimizers_config=OptimizersConfigDiff(indexing_threshold=1)
)
```

### Altri Parametri dell'Optimizer

**deleted_threshold**: Quando eliminaamo vettori, Qdrant non li rimuove immediatamente dall'indice. Li marca semplicemente come deleted. Quando la percentuale di vettori deleted in un segmento supera `deleted_threshold` (default 0.2 = 20%), Qdrant riscrive il segmento escludendo i vettori deleted. Questo è più efficiente che aggiornare l'indice per ogni singola eliminazione.

**vacuum_min_vector_number**: Un segmento non viene vacuum'd (ripulito dai vettori deleted) se ha meno di questo numero di vettori totali. Prevenire il vacuum di segmenti molto piccoli è più efficiente.

**max_segment_size**: Dimensione massima di un segmento in KB. Quando un segmento cresce oltre questa dimensione, viene diviso in segmenti più piccoli. Segmenti più piccoli sono più facili da gestire ma aumentano l'overhead. `null` significa nessun limite esplicito.

**memmap_threshold**: Soglia sopra la quale i segmenti vengono mappati in memoria usando memory-mapped files invece di essere caricati completamente in RAM. Utile per dataset enormi.

**max_optimization_threads**: Numero massimo di thread da usare per ottimizzazioni come costruzione indici e vacuum. `null` o `0` significa "usa tutti i core disponibili".

### Il Flush Interval: Consistenza vs Performance

```json
{
  "optimizer_config": {
    "flush_interval_sec": 5
  }
}
```

Qdrant non scrive immediatamente ogni insert su disco. Mantiene un Write-Ahead Log (WAL) in memoria e fa flush su disco periodicamente. `flush_interval_sec=5` significa che i dati vengono persistiti su disco almeno ogni 5 secondi.

Questo è un trade-off classico: flush più frequenti significano maggiore durabilità (se il server crasha, perdi al massimo 5 secondi di dati), ma più overhead I/O. Flush meno frequenti riducono l'overhead ma aumentano il rischio di perdita dati in caso di crash.

Per il nostro uso caso, 5 secondi è ragionevole. Non inseriamo dati a tassi estremamente elevati, e possiamo tollerare la perdita di pochi secondi di dati in scenari di crash catastrofico.

---

## Il Processo di Ricerca Semantica

### Query Embedding Generation

Quando un utente fa una domanda, il primo step è generare l'embedding della query:

```python
query = "come funziona il prodotto X?"
query_embedding = model.encode(query)
# query_embedding = [0.145, -0.023, ..., 0.567]  # 384 dimensioni
```

Questo embedding cattura il significato semantico della domanda. Nota che non facciamo preprocessing pesante della query - non rimuoviamo stopwords, non facciamo stemming. Gli embedding moderni sono abbastanza robusti da gestire il linguaggio naturale direttamente.

### Vector Similarity Search con QdrantVectorStore

Con il query text, interroghiamo Qdrant tramite **QdrantVectorStore.similarity_search()** di LangChain:

```python
# LangChain API (embedding automatico + search)
results = vectorstore.similarity_search(
    query="user query text",
    k=5,                        # Top 5 risultati
    score_threshold=0.5,        # Minimo 50% di similarità
    filter={"document_type": "manual"}  # Filtri opzionali su metadata
)
# Restituisce List[Document] con page_content e metadata

# Oppure con scores inclusi
results_with_scores = vectorstore.similarity_search_with_score(
    query="user query text",
    k=5
)
# Restituisce List[Tuple[Document, float]] con score di similarità
```

**QdrantVectorStore gestisce automaticamente**:
1. Embedding della query tramite `embeddings.embed_query()`
2. Chiamata alle API Qdrant con il vettore
3. Conversione dei risultati in Document objects di LangChain
4. Gestione retry su errori temporanei

**API Raw Qdrant (per confronto)**:
```python
# Equivalente con API dirette Qdrant
query_embedding = embeddings.embed_query("user query text")
results = qdrant_client.search(
    collection_name="chatbot_knowledge",
    query_vector=query_embedding,
    limit=5,
    score_threshold=0.5,
    query_filter=Filter(...)
)
```

Qdrant usa l'indice HNSW per trovare rapidamente i vettori più simili. Inizia dai livelli alti del grafo, naviga verso la regione rilevante, poi scende di livello raffinando progressivamente la ricerca.

### Score Threshold: Il Bilancio tra Richiamo e Precisione

Lo `score_threshold` è un parametro cruciale. Rappresenta la similarità minima (da 0 a 1) che un risultato deve avere per essere restituito.

**Threshold basso (es. 0.3)**: Ottieni più risultati, ma alcuni potrebbero essere marginalmente rilevanti. Questo massimizza il "richiamo" (recall) - la probabilità di trovare tutti i documenti rilevanti.

**Threshold alto (es. 0.8)**: Ottieni solo risultati molto rilevanti, ma potresti perderti documenti che sono rilevanti ma non perfettamente matching. Questo massimizza la "precisione" (precision) - la probabilità che i risultati restituiti siano veramente rilevanti.

Nella nostra implementazione, abbiamo scelto un default di 0.7 come compromesso ragionevole. **L'API supporta backward compatibility con il sistema OLD**, accettando sia i nomi dei parametri OLD che quelli LangChain:

```json
// Formato OLD (backward compatible)
{
  "query": "come funziona il prodotto X?",
  "min_score": 0.7,  // OLD parameter name
  "limit": 10        // OLD parameter name
}

// Formato LANGCHAIN (preferito)
{
  "query": "come funziona il prodotto X?",
  "score_threshold": 0.7,  // LangChain parameter name
  "k": 10                  // LangChain parameter name
}
```

**Parameter Mapping** (gestito automaticamente da Pydantic `model_validate()`):
- `limit` (OLD) → `k` (LANGCHAIN)
- `min_score` (OLD) → `score_threshold` (LANGCHAIN)
- `total_results` (OLD response) → `total` (LANGCHAIN response)

Questo permette ai client esistenti di funzionare senza modifiche mentre i nuovi client possono usare i nomi standard di LangChain.

### Filtering sui Metadata

Una delle potenze di Qdrant è la capacità di combinare ricerca vettoriale con filtri tradizionali:

```python
query_filter = Filter(
    must=[
        FieldCondition(
            key="document_type",
            match=MatchValue(value="manual")
        ),
        FieldCondition(
            key="tags",
            match=MatchAny(any=["prodotti", "software"])
        )
    ]
)
```

Questo ci permette di fare query complesse: "trova i chunk più simili a questa query, ma solo tra manuali con tag 'prodotti' o 'software'". Qdrant applica prima i filtri per ridurre lo spazio di ricerca, poi esegue la ricerca vettoriale solo sui vettori che passano i filtri.

I filtri supportano vari operatori:

- **MatchValue**: Esatta corrispondenza
- **MatchAny**: Almeno un valore deve matchare
- **Range**: Per valori numerici o date
- **GeoBoundingBox**: Per coordinate geografiche (se applicabile)

### Post-Processing dei Risultati

I risultati di Qdrant sono nell'ordine di similarità, ma dobbiamo trasformarli in un formato utilizzabile dal resto del sistema:

```python
for result in qdrant_results:
    search_result = SearchResult(
        chunk_id=str(result.id),
        document_id=result.payload["document_id"],
        document_title=result.payload["document_title"],
        content=result.payload["text"],
        score=result.score,
        chunk_index=result.payload["chunk_index"],
        metadata=result.payload,
        tags=result.payload.get("tags", [])
    )
```

Il score viene incluso nella risposta. Questo è utile per il debugging e per permettere al frontend di mostrare quanto "certa" è l'informazione. Un score di 0.95 indica un match quasi perfetto, mentre 0.51 indica un match marginale.

---

## Gestione degli ID: UUID vs Stringhe

### Il Problema Iniziale

Quando abbiamo inizialmente implementato il sistema, generavamo gli ID dei chunk come stringhe:

```python
chunk_ids = [f"{document_id}_chunk_{i}" for i in range(len(chunks))]
# Esempio: "doc_1250b1ba228a_chunk_0"
```

Questo sembrava logico: gli ID erano leggibili e contenevano informazioni utili (document_id e indice del chunk). Ma quando abbiamo tentato di inserire questi ID in Qdrant, abbiamo ricevuto un errore:

```
Bad Request: value doc_1250b1ba228a_chunk_0 is not a valid point ID, 
valid values are either an unsigned integer or a UUID
```

Qdrant accetta solo due tipi di ID:
1. **Unsigned integers**: Numeri interi positivi
2. **UUID**: Universally Unique Identifiers nel formato standard

### Perché questa Restrizione?

La restrizione di Qdrant sugli ID non è arbitraria. Ha ragioni tecniche solide:

**Performance**: Internamente, Qdrant deve fare lookup veloci sui point ID. Con integers, può usare array diretti indicizzati. Con UUID, può usare strutture hash efficienti. Stringhe arbitrarie richiederebbero strutture dati più complesse e lente.

**Compressione**: UUID, nonostante sembrino lunghi in formato stringa (36 caratteri), sono in realtà 128 bit (16 bytes) binari. Gli integer sono ancora più compatti. Stringhe arbitrarie possono essere di lunghezza qualsiasi e sono meno efficienti da comprimere e memorizzare.

**Unicità garantita**: UUID hanno garanzie matematiche di unicità. Con 2^128 possibili valori, la probabilità di collisione è astronomicamente bassa. Integers sequenziali sono ovviamente unici. Stringhe arbitrarie richiedono validazione manuale.

### La Nostra Soluzione: UUID con Metadata

Abbiamo modificato il sistema per generare UUID come ID:

```python
import uuid

chunk_ids = [str(uuid.uuid4()) for _ in range(len(chunks))]
# Esempio: "7b8e9f2a-3c4d-5e6f-7a8b-9c0d1e2f3a4b"
```

Ma questo ci fa perdere l'informazione su document_id e chunk_index! La soluzione è memorizzare queste informazioni nel payload:

```python
payloads = []
for i, chunk_meta in enumerate(metadata):
    chunk_meta["chunk_id"] = chunk_ids[i]      # UUID per reference
    chunk_meta["chunk_index"] = i               # Posizione nel documento
    chunk_meta["document_id"] = document_id     # ID del documento originale
    payloads.append(chunk_meta)
```

Ora ogni punto in Qdrant ha:
- Un UUID come ID (richiesto da Qdrant)
- Metadata che includono l'ID del documento originale e l'indice del chunk

Quando recuperiamo i risultati, abbiamo accesso a tutte queste informazioni tramite il payload, mantenendo la tracciabilità completa pur rispettando i requirement di Qdrant.

### UUID Version 4: Random vs Sequential

Usiamo `uuid.uuid4()` che genera UUID completamente random. Esiste anche `uuid.uuid1()` che include timestamp e MAC address, producendo UUID sequenziali. Perché preferiamo random?

**Privacy**: uuid1 include il MAC address della macchina, potenzialmente rivelando informazioni hardware.

**Distribuzione**: UUID random si distribuiscono uniformemente nello spazio UUID. UUID sequenziali tendono a raggrupparsi, il che può causare hot spots in database distribuiti.

**Semplicità**: Non dobbiamo preoccuparci di clock skew o sincronizzazione tra server.

L'unico svantaggio degli UUID random è che non sono ordinabili temporalmente. Se avessimo bisogno di query che ordinano per "ordine di inserimento", dovremmo usare un campo timestamp separato nel metadata - il che facciamo comunque con `created_at`.

---

## Persistenza e Durabilità

### Write-Ahead Log (WAL)

Qdrant implementa un Write-Ahead Log per garantire durabilità:

```json
{
  "wal_config": {
    "wal_capacity_mb": 32,
    "wal_segments_ahead": 0,
    "wal_retain_closed": 1
  }
}
```

Quando inserisci un vettore, l'operazione viene prima scritta nel WAL, poi applicata alla struttura dati in memoria. Se il server crasha prima di fare flush su disco, al riavvio Qdrant può replayare il WAL e recuperare tutte le operazioni.

**wal_capacity_mb**: Dimensione massima del WAL in memoria prima di fare flush. 32MB è sufficiente per migliaia di operazioni.

**wal_segments_ahead**: Quanti segmenti WAL pre-allocare. Pre-allocazione riduce latency durante picchi di scrittura, ma usa più spazio disco.

**wal_retain_closed**: Quanti segmenti WAL chiusi mantenere. Segmenti più vecchi possono essere eliminati dopo il flush su disco.

### Snapshot e Backup

Qdrant supporta snapshot atomici della collection:

```python
# Crea uno snapshot
client.create_snapshot(collection_name="chatbot_knowledge")
# Restituisce: {"snapshot_path": "/snapshots/chatbot_knowledge-2026-01-22.snapshot"}
```

Uno snapshot è un punto-nel-tempo consistente di tutta la collection. Può essere usato per:
- Backup prima di operazioni rischiose
- Replica su altre istanze Qdrant
- Disaster recovery

Gli snapshot includono tutti i vettori, metadata, e la struttura dell'indice HNSW. Ripristinare da uno snapshot è molto più veloce che reinserire tutti i vettori perché l'indice è già costruito.

### Replication (Enterprise)

Qdrant supporta replicazione per alta disponibilità. Possiamo configurare più repliche della stessa collection:

```python
client.update_collection(
    collection_name="chatbot_knowledge",
    replication_factor=3  # Mantieni 3 copie
)
```

Le scritture vengono replicate sincronamente o asincronamente a tutte le repliche. Le letture possono essere servite da qualsiasi replica, distribuendo il carico.

Se una replica fallisce, le altre continuano a servire richieste. Quando la replica fallita torna online, Qdrant sincronizza automaticamente i dati mancanti.

---

## Ottimizzazioni e Performance Tuning

### Batch Operations

Inserire vettori uno alla volta è inefficiente. Qdrant deve processare ogni richiesta HTTP separatamente, acquistare lock, validare, inserire, rilasciare lock. Il batch inserting ammortizza questi costi:

```python
# Inefficiente
for vector, id, payload in zip(vectors, ids, payloads):
    client.upsert(collection_name, points=[PointStruct(...)])

# Efficiente
points = [
    PointStruct(id=id, vector=vec, payload=pay)
    for id, vec, pay in zip(ids, vectors, payloads)
]
client.upsert(collection_name, points=points)
```

La versione batch fa una singola richiesta HTTP, una singola transazione, e Qdrant può ottimizzare internamente l'inserimento di molteplici punti.

### Payload on Disk

Per dataset enormi dove i payload sono molto grandi (es. includono il testo completo di documenti), possiamo configurare:

```json
{
  "params": {
    "on_disk_payload": true
  }
}
```

Questo mantiene i vettori in memoria per ricerca veloce, ma i payload su disco. Quando facciamo una ricerca, Qdrant trova velocemente i vettori rilevanti in memoria, poi carica i payload da disco solo per quei vettori specifici.

È un trade-off: riduciamo drasticamente l'uso di RAM, ma le query diventano leggermente più lente perché devono fare I/O su disco per i payload.

### Quantization

Qdrant supporta quantization per ridurre l'uso di memoria:

```python
from qdrant_client.models import QuantizationConfig, ScalarQuantization

client.update_collection(
    collection_name="chatbot_knowledge",
    quantization_config=QuantizationConfig(
        scalar=ScalarQuantization(
            type="int8",
            quantile=0.99
        )
    )
)
```

Quantization converte i float32 degli embedding (4 bytes per dimensione) in int8 (1 byte per dimensione), riducendo l'uso di memoria del 75%. Per embedding a 384 dimensioni, significa passare da 1.5KB a 384 bytes per vettore.

Il trade-off è una piccola perdita di accuratezza. Ma per la maggior parte delle applicazioni, la differenza è impercettibile mentre i benefici in termini di memoria e velocità sono significativi.

### Parallel Search

Quando facciamo ricerche batch (multiple query contemporaneamente), Qdrant può parallelizzarle:

```python
queries = [query_vec1, query_vec2, query_vec3]
results = client.search_batch(
    collection_name="chatbot_knowledge",
    requests=[
        SearchRequest(vector=q, limit=5)
        for q in queries
    ]
)
```

Invece di eseguire 3 ricerche sequenziali, Qdrant le esegue in parallelo sfruttando multiple CPU cores. Questo è utile quando il Chatbot Core deve fare ricerche multiple in parallelo per diversi aspetti di una query complessa.

---

## Monitoring e Debugging

### Collection Info

L'endpoint `/collections/{name}` fornisce statistiche dettagliate:

```json
{
  "status": "green",
  "points_count": 15234,
  "indexed_vectors_count": 15234,
  "segments_count": 4,
  "disk_data_size": 45123456,
  "ram_data_size": 23456789,
  "config": {...}
}
```

**status**: `green` (tutto ok), `yellow` (ottimizzazioni in corso), `red` (errori)

**points vs indexed**: Se questi numeri divergono significativamente, significa che ci sono molti vettori non ancora indicizzati. Potrebbe essere necessario triggerare manualmente l'indicizzazione o abbassare l'indexing_threshold.

**segments_count**: Numero di segmenti. Troppi segmenti piccoli aumentano l'overhead. Il vacuum dovrebbe eventualmente consolidarli.

**disk vs ram**: Quanta memoria è usata per i dati. Se disk_data_size è molto più grande di ram, significa che molti dati sono su disco (payload o quantizzati).

### Search Performance Metrics

Nel nostro servizio, logghiamo metriche dettagliate per ogni ricerca:

```python
logger.info(
    "vector_search_completed",
    collection=collection_name,
    results_count=len(results),
    limit=limit,
    scores=[r.score for r in results[:3]],
    duration_ms=duration
)
```

Questi log ci permettono di analizzare:
- **Distribuzione degli score**: Se tutti gli score sono bassi (<0.5), potrebbe indicare che la knowledge base non contiene informazioni rilevanti per le query degli utenti
- **Results count**: Se spesso otteniamo 0 risultati, la threshold potrebbe essere troppo alta
- **Duration**: Performance degradation potrebbe indicare necessità di ottimizzazione o scaling

### Profiling Embedding Generation

La generazione degli embedding è spesso il bottleneck:

```python
start = time.time()
embeddings = model.encode(texts, batch_size=32, show_progress_bar=False)
duration = time.time() - start

logger.info(
    "embeddings_generated",
    count=len(texts),
    batch_size=32,
    duration_ms=duration * 1000,
    vectors_per_second=len(texts) / duration
)
```

Se la velocità scende sotto 50 vettori/secondo su CPU, potrebbe valere la pena considerare:
- GPU acceleration
- Un modello più piccolo/veloce
- Caching degli embedding per testi ripetuti

---

## Casi d'Uso Avanzati

### Multilingual Search

Il modello `all-MiniLM-L6-v2` supporta 50+ lingue. Possiamo fare ricerche cross-linguali:

```python
# Documento in italiano
doc = "Il prodotto X costa 99 euro"

# Query in inglese
query = "How much does product X cost?"

# Trova comunque il documento italiano!
```

Gli embedding catturano significato semantico indipendentemente dalla lingua. "costa" in italiano e "cost" in inglese hanno embedding simili perché hanno lo stesso significato.

### Hybrid Search: Keyword + Semantic

Possiamo combinare ricerca semantica con keyword search:

1. Usa un database tradizionale (PostgreSQL con full-text search) per trovare documenti con keyword specifiche
2. Usa Qdrant per trovare documenti semanticamente simili
3. Combina i risultati con un algoritmo di ranking che bilancia keyword match e similarità semantica

Questo approccio hybrid è particolarmente utile quando gli utenti cercano nomi propri, codici prodotto, o altri termini dove la corrispondenza esatta è importante.

### Question Answering vs Document Retrieval

Il nostro sistema attualmente fa document retrieval: trova documenti rilevanti e li passa al modello linguistico. Un approccio alternativo è question answering: addestra un modello specificamente per estrarre risposte esatte da documenti.

Il trade-off è flessibilità vs precisione. Document retrieval è più flessibile (il modello può sintetizzare informazioni da multipli chunk), ma meno preciso (potrebbe interpretare male). Question answering è più preciso (restituisce risposte esatte), ma meno flessibile (non può sintetizzare attraverso documenti).

Per molti casi d'uso, l'approccio hybrid è ottimale: usa document retrieval per trovare i documenti rilevanti, poi usa un modello di question answering per estrarre risposte specifiche da quei documenti.

---

## Best Practices e Lessons Learned

### Chunk Size Optimization

La dimensione ottimale dei chunk dipende dal tipo di contenuto:

- **Documenti tecnici**: 300-500 caratteri. Informazioni dense, frasi complesse.
- **FAQ**: 100-200 caratteri. Domanda + risposta breve.
- **Articoli**: 500-800 caratteri. Narrativa più lunga, necessità di più contesto.

Nel nostro sistema usiamo 500 caratteri come default, che è un buon compromesso. Ma per casi d'uso specializzati, vale la pena sperimentare.

### Overlap Tuning

L'overlap tra chunk è critico per mantenere contesto. Troppo poco overlap e perdiamo informazioni ai confini. Troppo overlap e sprechiamo spazio e aumentiamo ridondanza.

50-100 parole di overlap (circa 10-20% della chunk size) è generalmente ottimale. Per documenti altamente strutturati dove i confini semantici sono chiari, possiamo ridurre. Per testo narrativo dove il contesto fluisce continuamente, potremmo aumentare.

### Threshold Selection Strategy

Invece di un threshold fisso, considera threshold dinamici basati sul contesto:

- **Query corte (<5 parole)**: Threshold più alto (0.7) - query corte sono meno specifiche, vogliamo solo match molto rilevanti
- **Query lunghe (>20 parole)**: Threshold più basso (0.4) - query lunghe forniscono più contesto, possiamo tollerare match meno perfetti
- **Query con filtri**: Threshold più basso - i filtri hanno già ridotto lo spazio, possiamo essere meno stringenti sulla similarità

### Metadata Design

Progettare bene i metadata fin dall'inizio è fondamentale:

```python
{
  "document_id": "...",           # Per tracciabilità
  "document_title": "...",        # Per contesto al modello
  "document_type": "manual",      # Per filtering
  "category": "prodotti",         # Per organizing
  "tags": ["software", "cloud"],  # Per multi-dimensional filtering
  "version": "2.1",               # Per versioning
  "language": "it",               # Per multilingual
  "created_at": "...",            # Per temporal filtering
  "author": "...",                # Per attribution
  "security_level": "public"      # Per access control
}
```

Metadata ricchi permettono filtering sofisticato senza dover fare ricerche multiple.

### Cold Start Problem

Un nuovo sistema senza documenti non può fare RAG efficacemente. Strategie per il cold start:

1. **Seeding iniziale**: Prima del lancio, carica un set di documenti fondamentali
2. **Graceful degradation**: Se la ricerca non trova risultati, il modello dovrebbe fallback alla sua conoscenza interna con un disclaimer
3. **User feedback**: Permetti agli utenti di segnalare quando una risposta è inaccurata, e usa questo feedback per identificare gap nella knowledge base

---

## Conclusioni e Future Directions

Il Knowledge Base Service che abbiamo costruito rappresenta lo stato dell'arte in Retrieval Augmented Generation. Attraverso la combinazione di embedding semantici, database vettoriale ottimizzato, e integrazione stretta con il modello linguistico, abbiamo creato un sistema che minimizza le allucinazioni pur mantenendo la flessibilità e la naturalezza della conversazione.

Ma c'è sempre spazio per miglioramento. Alcune direzioni future:

**Fine-tuning degli embedding**: Addestrare ulteriormente il modello di embedding su dati specifici del dominio per migliorare la qualità della ricerca.

**Active learning**: Usare il feedback implicito (es. quali documenti vengono effettivamente citati dal modello) per migliorare continuamente il ranking.

**Multi-vector representations**: Invece di un singolo embedding per chunk, generare multiple rappresentazioni catturando diversi aspetti semantici.

**Graph-augmented retrieval**: Costruire un grafo di relazioni tra documenti e usarlo per trovare documenti correlati oltre alla pura similarità vettoriale.

**Real-time updates**: Permettere aggiornamenti incrementali alla knowledge base mentre è in uso, con invalidazione intelligente della cache.

L'infrastruttura che abbiamo costruito è sufficientemente flessibile da supportare tutte queste evoluzioni future. E grazie alla nostra comprensione profonda di ogni componente - da HNSW a WAL a indexing thresholds - siamo equipaggiati per ottimizzare e scalare il sistema man mano che le esigenze crescono.

---

**Made with 🧠 for understanding the depths of semantic search**
