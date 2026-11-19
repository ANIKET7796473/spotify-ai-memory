
from app.database import SessionLocal
from app.rag_engine import rebuild_chroma_index

db = SessionLocal()

try:
    result = rebuild_chroma_index(db)
    print("Rebuild result:")
    print(result)

finally:
    db.close()
