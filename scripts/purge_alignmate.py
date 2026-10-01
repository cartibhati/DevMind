import os
import chromadb

def main():
    client = chromadb.PersistentClient("vectordb")
    col = client.get_collection("devmind_knowledge")

    # Delete any chunks matching exact repo name 'AlignMate'
    try:
        col.delete(where={"repo": "AlignMate"})
    except Exception as e:
        print(f"Error during delete: {e}")

    # Remove processed file if present
    processed_md = os.path.join("data", "processed", "repos", "AlignMate.md")
    if os.path.exists(processed_md):
        os.remove(processed_md)
        print(f"Removed processed file: {processed_md}")

    # Verify
    res_alignmate = col.get(where={"repo": "AlignMate"})
    res_fullstack = col.get(where={"repo": "AlignMate-Fullstack"})

    print(f"AlignMate chunks count: {len(res_alignmate['ids'])}")
    print(f"AlignMate-Fullstack chunks count: {len(res_fullstack['ids'])}")

if __name__ == "__main__":
    main()
