import sys
import chromadb
from sentence_transformers import SentenceTransformer

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

def compare(query_text: str = "AlignMate"):
    embedder = SentenceTransformer("all-MiniLM-L6-v2")
    client = chromadb.PersistentClient("vectordb")
    emb = embedder.encode([query_text], normalize_embeddings=True).tolist()

    repos_col = client.get_collection("devmind_repos")
    know_col = client.get_collection("devmind_knowledge")

    res_repos = repos_col.query(query_embeddings=emb, n_results=5, include=["documents", "metadatas", "distances"])
    res_know = know_col.query(query_embeddings=emb, n_results=5, include=["documents", "metadatas", "distances"])

    print(f"Query: '{query_text}'\n")

    print("=" * 60)
    print(" COLLECTION: devmind_repos")
    print("=" * 60)
    for doc, meta, dist in zip(res_repos["documents"][0], res_repos["metadatas"][0], res_repos["distances"][0]):
        score = round(1 - dist, 4)
        repo = meta.get("repo", "N/A")
        section = meta.get("section", "N/A")
        clean_text = " ".join(doc.split())[:200]
        print(f"[{score:.4f}] {repo} ({section})\n  {clean_text}\n")

    print("=" * 60)
    print(" COLLECTION: devmind_knowledge")
    print("=" * 60)
    for doc, meta, dist in zip(res_know["documents"][0], res_know["metadatas"][0], res_know["distances"][0]):
        score = round(1 - dist, 4)
        repo = meta.get("repo", "N/A")
        section = meta.get("section", "N/A")
        source = meta.get("source", "N/A")
        clean_text = " ".join(doc.split())[:200]
        print(f"[{score:.4f}] {repo} ({section}) [source: {source}]\n  {clean_text}\n")

if __name__ == "__main__":
    compare()
