
from app.database import SessionLocal
from app.rag_engine import (
    index_all_memories,
    retrieve_relevant_memories
)


def test_rag():

    print("\n========== MELODYMIND RAG TEST ==========\n")

    # Step 1: Connect to PostgreSQL
    db = SessionLocal()

    try:
        # Step 2: Read memories from PostgreSQL
        print("Indexing PostgreSQL memories into ChromaDB...")

        total = index_all_memories(db)

        print(f"Successfully indexed {total} memories!")

        # Step 3: Ask a question
        question = "Which singer do I like?"

        print("\nUser Question:", question)

        # Step 4: Search relevant memories in ChromaDB
        results = retrieve_relevant_memories(
            question,
            limit=3
        )

        # Step 5: Display results
        print("\nRelevant memories retrieved:")

        if results:
            for index, memory in enumerate(results, start=1):
                print(f"\nMemory {index}:")
                print(memory)
        else:
            print("No relevant memories found.")

    finally:
        db.close()

    print("\n========== RAG TEST COMPLETED ==========\n")


if __name__ == "__main__":
    test_rag()
