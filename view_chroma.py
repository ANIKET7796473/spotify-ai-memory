
from app.rag_engine import collection


def view_chroma_data():

    print("\n========== MELODYMIND CHROMADB VIEWER ==========\n")

    # Collection information
    print("Collection Name:", collection.name)
    print("Total Records:", collection.count())

    # Get all stored records
    data = collection.get(
        include=["documents", "metadatas", "embeddings"]
    )

    if not data["ids"]:
        print("\nNo records found in ChromaDB.")
        return

    print("\n========== STORED MEMORY DATA ==========\n")

    for i, record_id in enumerate(data["ids"]):

        print("--------------------------------------")

        print("Record ID:", record_id)

        print("\nDocument:")
        print(data["documents"][i])

        print("\nMetadata:")
        print(data["metadatas"][i])

        print("\nEmbedding Preview:")

        embedding = data["embeddings"][i]

        print(embedding[:10], "...")

        print("--------------------------------------")

    print("\n========== VIEW COMPLETED ==========\n")


if __name__ == "__main__":
    view_chroma_data()
